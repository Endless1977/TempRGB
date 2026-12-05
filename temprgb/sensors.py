"""Sensoren uitlezen via de webserver van LibreHardwareMonitor (data.json).

LibreHardwareMonitor (LHM) draait als administrator en leest alle sensoren:
CPU (temp per core/package, kloks, load, power), moederbord (Super-IO: VRM,
chipset, fans), NVIDIA (GPU core, Hot Spot, Memory Junction, kloks, load,
power, VRAM) en RAM-modules met temp-sensor (SPD-hub/TS).
"""
import json
import re
import threading
import time
import urllib.request

_num = re.compile(r"[-+]?\d+(?:[.,]\d+)?")


class Sensor:
    __slots__ = ("id", "hardware", "hw_type", "group", "name", "value", "text", "unit")

    def __init__(self, sid, hardware, hw_type, group, name, text):
        self.id = sid
        self.hardware = hardware
        self.hw_type = hw_type
        self.group = group
        self.name = name
        self.text = text.strip()
        m = _num.search(self.text)
        self.value = float(m.group(0).replace(",", ".")) if m else None
        self.unit = self.text[m.end():].strip() if m else ""

    @property
    def label(self):
        return f"{short_hw(self.hardware)} {self.name}"


def short_hw(name):
    """'NVIDIA GeForce RTX 3070 Ti' -> 'RTX 3070 Ti', 'AMD Ryzen 7 5800X' -> 'Ryzen 7 5800X'."""
    n = name
    for pre in ("NVIDIA GeForce ", "NVIDIA ", "Intel Core ", "AMD ", "Intel ", "ASUS "):
        if n.startswith(pre):
            n = n[len(pre):]
            break
    return n if len(n) <= 22 else n[:21] + "…"


def _hw_type_from(node, sid):
    if sid:
        seg = sid.strip("/").split("/")[0]  # gpu-nvidia, intelcpu, amdcpu, lpc, ram, nvme, memory ...
        return seg
    img = (node.get("ImageURL") or "").lower()
    for key in ("nvidia", "ati", "intel", "amd", "cpu", "mainboard", "chip", "ram", "hdd", "nic"):
        if key in img:
            return key
    return ""


def parse_tree(data):
    """Loop de LHM-boom af en geef {sensor_id: Sensor}."""
    out = {}

    def walk(node, path, hw_name, hw_type):
        children = node.get("Children") or []
        text = node.get("Text", "")
        depth = len(path)
        # diepte: 0 = 'Sensor', 1 = computernaam, 2 = hardware, (3 = sub-hardware) ..., groep, sensor
        if node.get("HardwareId") or (depth == 2 and children):
            hw_name, hw_type = text, _hw_type_from(node, node.get("HardwareId") or "")
            if not hw_type:
                hw_type = _hw_type_from(node, "")
        if not children:
            val = node.get("Value", "")
            if val not in ("", None) and depth >= 3:
                sid = node.get("SensorId") or "/".join(path + [text])
                group = path[-1] if path else ""
                s = Sensor(sid, hw_name, hw_type or _hw_type_from(node, node.get("SensorId", "")),
                           group, text, str(val))
                if node.get("SensorId") and not s.hw_type:
                    s.hw_type = _hw_type_from(node, node["SensorId"])
                out[sid] = s
            return
        for c in children:
            walk(c, path + [text], hw_name, hw_type)

    walk(data, [], "", "")
    # SensorId geeft het meest betrouwbare hardwaretype
    for s in out.values():
        if s.id.startswith("/"):
            s.hw_type = s.id.strip("/").split("/")[0]
    return out


class SensorReader(threading.Thread):
    """Haalt elke `interval` seconden data.json op in een achtergrondthread."""

    def __init__(self, url, interval=0.5):
        super().__init__(daemon=True)
        self.url = url
        self.interval = interval
        self.sensors = {}
        self.ok = False
        self.error = "nog niet verbonden"
        self.last_ok = 0.0
        self._stop = threading.Event()

    def run(self):
        while not self._stop.is_set():
            t0 = time.time()
            try:
                with urllib.request.urlopen(self.url, timeout=2) as r:
                    data = json.loads(r.read().decode("utf-8", "replace"))
                self.sensors = parse_tree(data)
                self.ok = True
                self.error = ""
                self.last_ok = time.time()
            except Exception as e:
                self.ok = False
                self.error = str(e)
            self._stop.wait(max(0.1, self.interval - (time.time() - t0)))

    def stop(self):
        self._stop.set()

    def get(self, sid):
        return self.sensors.get(sid)


# ---------- automatisch koppelen: welke sensoren standaard in de overlay ----------

# (regex op hw_type, regex op groep, regex op naam, label)
_DEFAULT_RULES = [
    (r"gpu|nvidia|ati", r"Temperature", r"^GPU Core$", "GPU temp"),
    (r"gpu|nvidia|ati", r"Temperature", r"Hot ?Spot", "GPU hotspot"),
    (r"gpu|nvidia|ati", r"Temperature", r"Memory Junction", "VRAM temp"),
    (r"gpu|nvidia|ati", r"Clock", r"^GPU Core$", "GPU klok"),
    (r"gpu|nvidia|ati", r"Clock", r"^GPU Memory$", "VRAM klok"),
    (r"gpu|nvidia|ati", r"Load", r"^GPU Core$", "GPU load"),
    (r"gpu|nvidia|ati", r"Power", r"^GPU (Package|Power)$", "GPU power"),
    (r"gpu|nvidia|ati", r"Data|SmallData", r"^GPU Memory Used$", "VRAM gebruikt"),
    (r"cpu", r"Temperature", r"^(CPU Package|Core \(Tctl/Tdie\)|Core Average|CPU Total)$", "CPU temp"),
    (r"cpu", r"Clock", r"^(Cores \(Average\)|Core Average|CPU Core #1|Core #1)$", "CPU klok"),
    (r"cpu", r"Load", r"^CPU Total$", "CPU load"),
    (r"cpu", r"Power", r"^(CPU Package|Package)$", "CPU power"),
    (r"memory|ram|dimm", r"Temperature", r"^(?!.*(Limit|Critical|Warning|Threshold|Resolution|Low|High)).*$", "RAM temp"),
    (r"^(ram|memory)$", r"Load", r"^Memory$", "RAM gebruik"),
    (r"lpc|mainboard|chip|superio|motherboard", r"Temperature", r"(VRM|Motherboard|System)", "Moederbord"),
]


def auto_select(sensors):
    """Kies een logische standaardset sensoren uit wat LHM vindt."""
    chosen, used_labels, ram_hw = [], set(), set()
    items = sorted(sensors.values(), key=lambda s: s.id)
    for hw_re, grp_re, name_re, label in _DEFAULT_RULES:
        for s in items:
            if (re.search(hw_re, s.hw_type, re.I) and re.search(grp_re, s.group, re.I)
                    and re.search(name_re, s.name, re.I)):
                if label.startswith("RAM temp"):
                    if s.hardware in ram_hw:
                        continue  # één temperatuur per geheugenmodule
                    ram_hw.add(s.hardware)
                lab = label
                if lab in used_labels:
                    # bv. tweede RAM-stick: 'RAM temp 2'
                    if not label.startswith("RAM temp"):
                        break
                    i = 2
                    while f"{label} {i}" in used_labels:
                        i += 1
                    lab = f"{label} {i}"
                used_labels.add(lab)
                chosen.append({"id": s.id, "label": lab})
                if not label.startswith("RAM temp"):
                    break
    return chosen


# ---------- ingebouwde bron: LibreHardwareMonitorLib in TempRGB zelf ----------

UNITS = {"Temperature": "°C", "Clock": "MHz", "Load": "%", "Control": "%", "Level": "%", "Fan": "RPM",
         "Power": "W", "Voltage": "V", "Current": "A", "Data": "GB", "SmallData": "MB", "Frequency": "Hz",
         "Throughput": "B/s", "Flow": "L/h", "Energy": "mWh", "Noise": "dBA", "TimeSpan": "s",
         "Factor": "", "Humidity": "%", "Conductivity": "µS/cm"}


class LibSensorReader:
    """Zelfde interface als SensorReader, maar leest uit de ingebouwde LhmBackend
    (geen LibreHardwareMonitor-programma of webserver nodig)."""

    def __init__(self, backend):
        self.backend = backend
        self._cache_src = None
        self._cache = {}

    @property
    def ok(self):
        return self.backend.ok and bool(self.backend.sensors)

    @property
    def error(self):
        return "" if self.ok else self.backend.status

    @property
    def sensors(self):
        src = self.backend.sensors
        if src is not self._cache_src:      # backend vervangt de dict elke seconde
            out = {}
            for hs in src.values():
                if hs.value is None:
                    continue
                unit = UNITS.get(hs.type, "")
                v = hs.value
                txt = f"{v:.1f} {unit}".strip() if unit != "RPM" else f"{v:.0f} RPM"
                s = Sensor(hs.id, hs.hardware, hs.hw_type, hs.type, hs.name, txt)
                s.value, s.unit = v, unit
                out[hs.id] = s
            self._cache, self._cache_src = out, src
        return self._cache

    def get(self, sid):
        return self.sensors.get(sid)

    def start(self):
        pass

    def stop(self):
        pass
