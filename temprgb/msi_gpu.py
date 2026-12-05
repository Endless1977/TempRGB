"""Eigen besturing voor de RGB van MSI-videokaarten (MSI GPU v2 / ITE9-chip),
bijvoorbeeld de RTX 5070 Ti / 5080 / 5090 VANGUARD — ook als de kaart met de
BIOS van een ander merk is geflasht en zich daardoor niet meer als MSI meldt.

Protocol en registers komen uit OpenRGB (MSIGPUv2Controller, GPL-2.0-or-later,
Wojciech Lazarski). Het transport is de I2C-bus van de NVIDIA-driver (NvAPI),
poort 1, chip-adres 0x68 — precies zoals OpenRGB dat doet.

Veiligheid:
  * alleen actief als de gebruiker het in 'Geavanceerd' expliciet aanzet;
  * vóór elke sessie wordt register 0x22 (modus) gelezen: antwoordt er niets op
    0x68, of geeft hij een onbekende waarde, dan wordt er NIETS geschreven;
  * er wordt nooit naar flash geschreven (register 0x3F), behalve met de knop
    'Opslaan op de kaart';
  * schrijfacties gaan via één thread, met 20 ms rust ertussen en hooguit een
    paar updates per seconde.
"""
import ctypes
import os
import threading
import time

MSI_ADDR = 0x68
PORT_ID = 1

REG_MODE = 0x22
REG_UNKNOWN = 0x2E
REG_R1, REG_G1, REG_B1 = 0x30, 0x31, 0x32
REG_BLOCK1, REG_BLOCK2, REG_BLOCK3 = 0x27, 0x28, 0x29
REG_BRIGHTNESS = 0x36
REG_SPEED = 0x38
REG_CONTROL = 0x46
REG_SAVE = 0x3F

MODE_IDLE = 0x1C
SPEED_VALUES = (0x04, 0x02, 0x01)       # langzaam, normaal, snel

# naam -> (moduswaarde, soort kleurinvoer)
#   "none"   geen kleur, "rgb1" één kleur via 0x30-0x32,
#   "block1" één kleur via blok 0x27, "block2" twee kleuren via blok 0x27/0x28
HW_MODES = {
    "Uit": (0x01, "off"),
    "Statisch": (0x13, "rgb1"),
    "Ademen": (0x04, "block2"),
    "Flitsen": (0x02, "rgb1"),
    "Dubbel flitsen": (0x03, "rgb1"),
    "Regenboog": (0x08, "none"),
    "Magic": (0x07, "none"),
    "Patrouille": (0x05, "rgb1"),
    "Streaming": (0x06, "none"),
    "Bliksem": (0x15, "none"),
    "Meteoor": (0x16, "rgb1"),
    "Infaden": (0x14, "block2"),
}
KNOWN_MODE_VALUES = {v for v, _ in HW_MODES.values()} | {
    MODE_IDLE, 0x1A, 0x1F, 0x0D, 0x0C, 0x09, 0x0A, 0x0F, 0x11, 0x1D, 0x0B, 0x18, 0x21,
    0x00}  # 0x00: sommige kaarten melden dit na een koude start

NVIDIA_DEVS = {0x2C05: "RTX 5070 Ti", 0x2C02: "RTX 5080", 0x2B85: "RTX 5090"}
MSI_VANGUARD_SUBS = {0x2C05: 0x5314, 0x2C02: 0x5314, 0x2B85: 0x5302}
SUB_VENDORS = {0x1462: "MSI", 0x1458: "Gigabyte", 0x1043: "ASUS", 0x10DE: "NVIDIA", 0x17AA: "Lenovo",
               0x3842: "EVGA", 0x19DA: "Zotac", 0x1569: "Palit/Gainward", 0x196E: "PNY", 0x1B4C: "KFA2/Galax"}


class NV_I2C_INFO_V3(ctypes.Structure):
    _fields_ = [
        ("version", ctypes.c_uint32),
        ("display_mask", ctypes.c_uint32),
        ("is_ddc_port", ctypes.c_uint8),
        ("i2c_dev_address", ctypes.c_uint8),
        ("i2c_reg_address", ctypes.POINTER(ctypes.c_uint8)),
        ("reg_addr_size", ctypes.c_uint32),
        ("data", ctypes.POINTER(ctypes.c_uint8)),
        ("size", ctypes.c_uint32),
        ("i2c_speed", ctypes.c_uint32),
        ("i2c_speed_khz", ctypes.c_uint32),
        ("port_id", ctypes.c_uint8),
        ("is_port_id_set", ctypes.c_uint32),
    ]


class NvApiI2C:
    """Minimale NvAPI-koppeling: GPU's opsommen, PCI-ID's lezen, I2C lezen/schrijven."""

    def __init__(self):
        self.ok = False
        self.error = ""
        self.handles = []
        if os.name != "nt":
            self.error = "alleen op Windows"
            return
        try:
            dll = ctypes.WinDLL("nvapi64.dll")
            qi = dll.nvapi_QueryInterface
            qi.restype = ctypes.c_void_p
            qi.argtypes = [ctypes.c_uint32]

            def fn(iid, *argtypes):
                p = qi(iid)
                if not p:
                    raise OSError(f"NvAPI-functie {iid:#010x} niet beschikbaar")
                return ctypes.CFUNCTYPE(ctypes.c_int32, *argtypes)(p)

            self._init = fn(0x0150E828)
            self._enum = fn(0xE5AC921F, ctypes.POINTER(ctypes.c_void_p * 64), ctypes.POINTER(ctypes.c_int32))
            self._pci = fn(0x2DDFB66E, ctypes.c_void_p, *(ctypes.POINTER(ctypes.c_uint32),) * 4)
            self._write = fn(0x283AC65A, ctypes.c_void_p, ctypes.POINTER(NV_I2C_INFO_V3),
                             ctypes.POINTER(ctypes.c_uint32))
            self._read = fn(0x4D7B0709, ctypes.c_void_p, ctypes.POINTER(NV_I2C_INFO_V3),
                            ctypes.POINTER(ctypes.c_uint32))
            if self._init() != 0:
                raise OSError("NvAPI_Initialize mislukt")
            arr = (ctypes.c_void_p * 64)()
            n = ctypes.c_int32(0)
            if self._enum(ctypes.byref(arr), ctypes.byref(n)) != 0:
                raise OSError("geen NVIDIA-GPU's gevonden")
            self.handles = [arr[i] for i in range(n.value)]
            self.ok = bool(self.handles)
        except Exception as e:
            self.error = str(e)

    def pci_ids(self, idx):
        dev, sub, rev, ext = (ctypes.c_uint32() for _ in range(4))
        if self._pci(self.handles[idx], ctypes.byref(dev), ctypes.byref(sub), ctypes.byref(rev),
                     ctypes.byref(ext)) != 0:
            return None
        return {"vendor": dev.value & 0xFFFF, "device": dev.value >> 16,
                "sub_vendor": sub.value & 0xFFFF, "sub_device": sub.value >> 16}

    def _info(self, addr, reg, buf, size):
        info = NV_I2C_INFO_V3()
        info.version = (3 << 16) | ctypes.sizeof(NV_I2C_INFO_V3)
        info.is_ddc_port = 0
        info.i2c_dev_address = (addr << 1) & 0xFF
        reg_buf = (ctypes.c_uint8 * 1)(reg)
        info._keep = (reg_buf, buf)     # buffers in leven houden tijdens de aanroep
        info.i2c_reg_address = ctypes.cast(reg_buf, ctypes.POINTER(ctypes.c_uint8))
        info.reg_addr_size = 1
        info.data = ctypes.cast(buf, ctypes.POINTER(ctypes.c_uint8))
        info.size = size
        info.i2c_speed = 0xFFFF
        info.i2c_speed_khz = 0          # standaardsnelheid
        info.port_id = PORT_ID
        info.is_port_id_set = 1
        return info

    def write(self, idx, addr, reg, data):
        buf = (ctypes.c_uint8 * max(1, len(data)))(*data)
        info = self._info(addr, reg, buf, len(data))
        unk = ctypes.c_uint32(0)
        return self._write(self.handles[idx], ctypes.byref(info), ctypes.byref(unk))

    def read_byte(self, idx, addr, reg):
        buf = (ctypes.c_uint8 * 1)()
        info = self._info(addr, reg, buf, 1)
        unk = ctypes.c_uint32(0)
        st = self._read(self.handles[idx], ctypes.byref(info), ctypes.byref(unk))
        return None if st != 0 else buf[0]


def list_gpus():
    """[(index, naam, pci-dict, opmerking)] voor de UI."""
    nv = NvApiI2C()
    out = []
    if not nv.ok:
        return out, nv.error
    for i in range(len(nv.handles)):
        ids = nv.pci_ids(i) or {}
        dev = ids.get("device", 0)
        sv = ids.get("sub_vendor", 0)
        name = f"GPU {i}: {NVIDIA_DEVS.get(dev, f'NVIDIA {dev:#06x}')} — merk-ID {SUB_VENDORS.get(sv, f'{sv:#06x}')}"
        note = ""
        if dev in MSI_VANGUARD_SUBS and sv != 0x1462:
            note = (f"Meldt zich als {SUB_VENDORS.get(sv, hex(sv))} ({sv:04X}:{ids.get('sub_device', 0):04X}); "
                    f"een echte MSI Vanguard is 1462:{MSI_VANGUARD_SUBS[dev]:04X}")
        out.append((i, name, ids, note))
    return out, ""


class MsiGpuDevice:
    """Gedraagt zich als een RgbDevice uit rgb.py, zodat alle effecten werken."""

    def __init__(self, gpu_index, label):
        self.gpu = gpu_index
        self.name = label
        self.type = "GPU"
        self.category = "Videokaart"
        self.n_leds = 1
        self.zones = [("Kaart (MSI-chip)", 0, 1, False, 1, 1, None)]
        self.mode_names = list(HW_MODES)
        self.has_direct = False
        self.has_static = True
        self._mode = None
        self._last = None
        self.status = "niet gecontroleerd"
        self.ready = False
        self.brightness = 5            # 1..5
        self.speed = 1                 # 0..2
        self._want = None              # (modusnaam, kleur1, kleur2)
        self._applied = None
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._halt = threading.Event()
        self.nv = None
        self.dev = self                # RgbEngine roept d.dev.set_color(...) aan
        threading.Thread(target=self._worker, daemon=True).start()

    # ---------- veiligheid: is er echt een MSI-chip? ----------
    def probe(self):
        self.nv = NvApiI2C()
        if not self.nv.ok:
            self.status = f"NvAPI niet beschikbaar: {self.nv.error}"
            return False
        if self.gpu >= len(self.nv.handles):
            self.status = "GPU niet gevonden"
            return False
        v = self.nv.read_byte(self.gpu, MSI_ADDR, REG_MODE)
        if v is None:
            self.status = "geen antwoord op adres 0x68: geen MSI-ledchip gevonden, er wordt niets geschreven"
            return False
        if v not in KNOWN_MODE_VALUES:
            self.status = (f"onbekende waarde {v:#04x} op 0x68/0x22: niet zeker dat dit een MSI-ledchip is, "
                           "er wordt niets geschreven")
            return False
        self.status = f"MSI-ledchip gevonden (huidige modus {v:#04x})"
        self.ready = True
        return True

    # ---------- RgbDevice-interface ----------
    def ensure_mode(self, name):
        if name in HW_MODES:
            self._mode = name.lower()
            self._set_want(name, None, None)
            return True
        return False

    def ensure_software_mode(self):
        self._mode = "statisch"
        return self.ready

    def set_color(self, c, fast=True):     # aangeroepen voor hardware-modi
        rgb = tuple(c) if isinstance(c, tuple) else (getattr(c, "red", 0), getattr(c, "green", 0),
                                                       getattr(c, "blue", 0))
        with self._lock:
            name = self._want[0] if self._want else "Statisch"
        self._set_want(name, rgb, rgb)

    def fill(self, rgb, fast=True):
        self._set_want("Statisch", tuple(rgb), None)

    def push(self, colors):
        if colors:
            n = len(colors)
            avg = tuple(sum(c[i] for c in colors) // n for i in range(3))
            self.fill(avg)

    def _set_want(self, mode, c1, c2):
        with self._lock:
            if self._want and c1 is None:
                c1, c2 = self._want[1], self._want[2]
            self._want = (mode, c1 or (255, 255, 255), c2 or c1 or (255, 255, 255))
        self._wake.set()

    def save_to_card(self):
        """Huidige instelling in het flashgeheugen van de kaart zetten (spaarzaam gebruiken)."""
        if self.ready:
            self._w(REG_SAVE, 0x00)

    # ---------- schrijven ----------
    def _w(self, reg, val):
        self.nv.write(self.gpu, MSI_ADDR, reg, [val & 0xFF])
        time.sleep(0.02)

    def _block(self, reg, rgb):
        r, g, b = rgb
        self.nv.write(self.gpu, MSI_ADDR, reg, [b, g, r])   # volgorde B, G, R zoals OpenRGB
        time.sleep(0.02)

    def _apply(self, mode, c1, c2):
        value, kind = HW_MODES[mode]
        self._w(REG_UNKNOWN, 0x00)
        self._w(REG_MODE, MODE_IDLE)
        if kind == "rgb1":
            self._w(REG_R1, c1[0])
            self._w(REG_G1, c1[1])
            self._w(REG_B1, c1[2])
        elif kind == "block2":
            self._block(REG_BLOCK1, c1)
            self._block(REG_BLOCK2, c2)
        elif kind == "none" and mode == "Regenboog":
            self._w(REG_CONTROL, 0x00)
        if kind != "off":
            self._w(REG_BRIGHTNESS, 20 * max(1, min(5, self.brightness)))
            if mode != "Statisch":
                self._w(REG_SPEED, SPEED_VALUES[max(0, min(2, self.speed))])
        self._w(REG_MODE, value)

    def _worker(self):
        last_write = 0.0
        while not self._halt.is_set():
            self._wake.wait(1.0)
            self._wake.clear()
            if not self.ready:
                continue
            with self._lock:
                want = self._want
            if not want or want == self._applied:
                continue
            # kleine kleurverschillen samenvoegen; hooguit ~3 updates per seconde
            if self._applied and want[0] == self._applied[0] == "Statisch":
                d = sum(abs(a - b) for a, b in zip(want[1], self._applied[1]))
                if d < 6:
                    continue
            wait = 0.33 - (time.time() - last_write)
            if wait > 0:
                time.sleep(wait)
                with self._lock:
                    want = self._want
            try:
                self._apply(*want)
                self._applied = want
                last_write = time.time()
            except Exception as e:
                self.status = f"schrijffout: {e}"
                print(f"[msi-gpu] {self.status}")
                self.ready = False

    def stop(self):
        self._halt.set()
        self._wake.set()
