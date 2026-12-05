"""RGB-besturing via de OpenRGB SDK-server.

OpenRGB spreekt rechtstreeks met de hardware:
  * ASUS ROG moederbord  -> ASUS Aura (USB-controller of SMBus), inclusief de
    ARGB/RGB-headers waar je fans aan hangen (elke header = een zone)
  * Corsair Vengeance RGB (Pro/RT/RS) -> SMBus op de geheugenbus
  * NVIDIA-kaart -> afhankelijk van merk (ASUS ROG Strix/TUF, EVGA, MSI, Gigabyte,
    Founders Edition-logo)
TempRGB praat met OpenRGB over TCP-poort 6742 en rekent de effecten zelf uit.

Instellingen kunnen per apparaat én per zone (bv. elke fan-header apart).
Sleutel in de config: "<apparaat>" of "<apparaat>::<zone>".
"""
import colorsys
import math
import random
import threading
import time

try:
    from openrgb import OpenRGBClient
    from openrgb.orgb import Zone
    from openrgb.utils import RGBColor
    HAVE_OPENRGB = True

    # leds_min/leds_max bewaren zodat we ARGB-headers (fans) kunnen 'resizen'
    _orig_zone_update = Zone._update

    def _zone_update(self, data):
        _orig_zone_update(self, data)
        self.leds_min = data.leds_min
        self.leds_max = data.leds_max
    Zone._update = _zone_update
except Exception:  # pragma: no cover
    HAVE_OPENRGB = False

FOLLOW = "Zoals apparaat"
EFFECTS = ["Niet aansturen", "Uit", "Statisch", "Ademen", "Puls (2 kleuren)", "Kleurwissel",
           "Regenboog", "Regenboog-golf", "Komeet", "Fonkelen", "Vuur", "Temperatuur",
           "Hardware-modus"]
ZONE_EFFECTS = [FOLLOW] + [e for e in EFFECTS if e not in ("Niet aansturen", "Hardware-modus")]

CATEGORY = {"MOTHERBOARD": "Moederbord", "GPU": "Videokaart", "DRAM": "Geheugen",
            "LEDSTRIP": "Ledstrip", "COOLER": "Koeler", "FAN": "Ventilator",
            "KEYBOARD": "Toetsenbord", "MOUSE": "Muis", "HEADSET": "Headset"}

# koud -> normaal -> warm -> heet
DEFAULT_STOPS = [[35, "#0050FF"], [50, "#00FF40"], [65, "#FFD000"], [80, "#FF0000"]]
STOP_NAMES = ["Koud", "Normaal", "Warm", "Heet"]


def hex_to_rgb(h):
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def default_cfg(zone=False):
    return {"effect": FOLLOW if zone else "Niet aansturen", "color": "#00A0FF",
            "color2": "#FF0040", "speed": 50, "brightness": 100, "hw_mode": "", "sensor": "",
            "stops": [list(s) for s in DEFAULT_STOPS], "smooth": 3.0}


def temp_color(temp, stops):
    """Vloeiende kleur tussen de ingestelde temperatuur-punten."""
    st = sorted(((float(t), hex_to_rgb(c)) for t, c in stops), key=lambda x: x[0])
    if not st:
        return (255, 255, 255)
    if temp <= st[0][0]:
        return st[0][1]
    if temp >= st[-1][0]:
        return st[-1][1]
    for (t0, c0), (t1, c1) in zip(st, st[1:]):
        if t0 <= temp <= t1:
            f = 0.0 if t1 == t0 else (temp - t0) / (t1 - t0)
            f = f * f * (3 - 2 * f)  # smoothstep: zachte overgang rond elk punt
            return tuple(int(a + (b - a) * f) for a, b in zip(c0, c1))
    return st[-1][1]


def _hsv(h, s=1.0, v=1.0):
    return tuple(int(x * 255) for x in colorsys.hsv_to_rgb(h % 1.0, s, v))


def _scale(rgb, b):
    return tuple(max(0, min(255, int(c * b))) for c in rgb)


def _mix(a, b, f):
    return tuple(int(x + (y - x) * f) for x, y in zip(a, b))


class RgbDevice:
    def __init__(self, dev):
        self.dev = dev
        self.name = dev.name
        self.type = dev.type.name if hasattr(dev.type, "name") else str(dev.type)
        self.category = CATEGORY.get(self.type, self.type.title())
        self.mode_names = [m.name for m in dev.modes]
        self.has_direct = any(m.lower() == "direct" for m in self.mode_names)
        self.has_static = any(m.lower() == "static" for m in self.mode_names)
        self._mode = None
        self._last = None
        self.refresh_layout()

    def refresh_layout(self):
        self.n_leds = len(self.dev.leds)
        self.zones = []  # (naam, start, aantal, resizable, min, max, zone-object)
        for z in self.dev.zones:
            start = z.leds[0].id if z.leds else 0
            lo, hi = getattr(z, "leds_min", len(z.leds)), getattr(z, "leds_max", len(z.leds))
            self.zones.append((z.name, start, len(z.leds), hi > lo, lo, hi, z))

    def ensure_mode(self, name):
        if self._mode == name.lower():
            return True
        for m in self.mode_names:
            if m.lower() == name.lower():
                self.dev.set_mode(m)
                self._mode = name.lower()
                self._last = None
                return True
        return False

    def ensure_software_mode(self):
        if self.has_direct:
            return self.ensure_mode("direct")
        if self.has_static:
            return self.ensure_mode("static")
        return False

    def push(self, colors):
        key = tuple(colors)
        if key == self._last or not colors:
            return
        if self.has_direct:
            self.dev.set_colors([RGBColor(*c) for c in colors], fast=True)
        else:  # zonder Direct kan alleen één kleur (gemiddelde)
            n = len(colors)
            avg = tuple(sum(c[i] for c in colors) // n for i in range(3))
            self.dev.set_color(RGBColor(*avg), fast=True)
        self._last = key


class Renderer:
    """Rekent één effect uit voor een reeks leds. Houdt per doel eigen status bij."""

    def __init__(self):
        self.state = {}   # sleutel -> dict

    def render(self, key, c, n, pos0, total, t, dt, sensor_lookup):
        """n leds vanaf positie pos0 binnen een strook van `total` leds."""
        st = self.state.setdefault(key, {})
        eff = c.get("effect", "Statisch")
        bri = c.get("brightness", 100) / 100.0
        spd = max(1, c.get("speed", 50)) / 50.0
        c1 = hex_to_rgb(c.get("color", "#00A0FF"))
        c2 = hex_to_rgb(c.get("color2", "#FF0040"))
        total = max(1, total)

        if eff == "Uit":
            return [(0, 0, 0)] * n
        if eff == "Statisch":
            return [_scale(c1, bri)] * n
        if eff == "Ademen":
            k = 0.06 + 0.94 * (0.5 - 0.5 * math.cos(t * 1.6 * spd))
            return [_scale(c1, bri * k)] * n
        if eff == "Puls (2 kleuren)":
            f = 0.5 - 0.5 * math.cos(t * 1.6 * spd)
            return [_scale(_mix(c1, c2, f), bri)] * n
        if eff == "Kleurwissel":
            return [_scale(_hsv(t * 0.06 * spd), bri)] * n
        if eff == "Regenboog":
            return [_scale(_hsv(t * 0.08 * spd + (pos0 + i) / total), bri) for i in range(n)]
        if eff == "Regenboog-golf":
            return [_scale(_hsv(t * 0.05 * spd + 0.35 * math.sin((pos0 + i) / total * 2 * math.pi
                                                                  + t * spd)), bri) for i in range(n)]
        if eff == "Komeet":
            head = (t * spd * total * 0.6) % total
            tail = max(2.0, total * 0.35)
            out = []
            for i in range(n):
                d = (head - (pos0 + i)) % total
                f = max(0.0, 1 - d / tail) ** 2 if d >= 0 else 0
                out.append(_scale(_mix(_scale(c2, 0.08), c1, f), bri))
            return out
        if eff == "Fonkelen":
            lv = st.get("lv")
            if lv is None or len(lv) != n:
                lv = st["lv"] = [0.0] * n
            decay = math.exp(-dt * 3.0 * spd)
            for i in range(n):
                lv[i] *= decay
                if random.random() < dt * 0.8 * spd:
                    lv[i] = 1.0
            return [_scale(_mix(_scale(c2, 0.15), c1, x), bri) for x in lv]
        if eff == "Vuur":
            lv = st.get("fire")
            if lv is None or len(lv) != n:
                lv = st["fire"] = [random.random() for _ in range(n)]
            for i in range(n):
                target = random.random() ** 1.5
                lv[i] += (target - lv[i]) * min(1.0, dt * 6 * spd)
            return [_scale((255, int(40 + 150 * x), int(20 * x * x)), bri * (0.35 + 0.65 * x)) for x in lv]
        if eff == "Temperatuur":
            s = sensor_lookup(c.get("sensor", ""))
            if s is None or s.value is None:
                return [_scale(c1, bri * 0.4)] * n
            # temperatuur rustig laten volgen (subtiele overgang, geen flikkeren)
            tau = max(0.05, float(c.get("smooth", 3.0)))
            cur = st.get("temp", s.value)
            cur += (s.value - cur) * (1 - math.exp(-dt / tau))
            st["temp"] = cur
            return [_scale(temp_color(cur, c.get("stops") or DEFAULT_STOPS), bri)] * n
        return [_scale(c1, bri)] * n


def dump_devices(devs):
    """Schrijf alle apparaten/zones/modi naar het log (diagnose)."""
    print(f"[rgb] {len(devs)} apparaten van OpenRGB:")
    for d in devs:
        print(f"[rgb]  - {d.name} | type {d.type} | leds {d.n_leds} | direct={d.has_direct} | modi: {', '.join(d.mode_names)}")
        for name, start, cnt, resizable, lo, hi, _z in d.zones:
            print(f"[rgb]      zone '{name}': start {start}, leds {cnt}"
                  + (f", instelbaar {lo}-{hi}" if resizable else ""))


def _make_devices(raw):
    """RgbDevice-lijst met unieke namen (twee RAM-sticks heten in OpenRGB vaak hetzelfde)."""
    out, seen = [], {}
    for d in raw:
        rd = RgbDevice(d)
        seen[rd.name] = seen.get(rd.name, 0) + 1
        if seen[rd.name] > 1:
            rd.name = f"{rd.name} #{seen[rd.name]}"
        out.append(rd)
    try:
        dump_devices(out)
    except Exception as e:
        print(f"[rgb] dump mislukt: {e}")
    return out


class RgbEngine(threading.Thread):
    def __init__(self, cfg, sensor_lookup):
        super().__init__(daemon=True)
        self.cfg = cfg                      # cfg["rgb"]
        self.sensor_lookup = sensor_lookup
        self.client = None
        self._orgb = []          # apparaten van OpenRGB
        self.extra = []          # eigen besturingen (bv. MSI-GPU zonder OpenRGB)
        self.hidden_gpu = False  # OpenRGB-GPU verbergen als de eigen MSI-besturing actief is
        self._connected_at = 0.0
        self._next_check = 0.0
        self.status = "niet verbonden"
        self.connected = False
        self.renderer = Renderer()
        self._lock = threading.RLock()
        self._halt = threading.Event()
        self._dirty = threading.Event()
        self._want_connect = threading.Event()
        # zonetester: {"dev": naam, "zone": naam|None, "color": (r,g,b), "count": int|None}
        self.test = None
        if cfg.get("auto_connect", True):
            self._want_connect.set()

    @property
    def devices(self):
        orgb = [d for d in self._orgb if not (self.hidden_gpu and d.type == "GPU")]
        return orgb + list(self.extra)

    @devices.setter
    def devices(self, value):
        self._orgb = list(value)

    # ---------- verbinding ----------
    def request_connect(self):
        self._want_connect.set()

    def _connect(self):
        if not HAVE_OPENRGB:
            self.status = "openrgb-python niet geïnstalleerd"
            return False
        try:
            self.client = OpenRGBClient(self.cfg.get("host", "127.0.0.1"),
                                        int(self.cfg.get("port", 6742)), "TempRGB")
            with self._lock:
                self.devices = _make_devices(self.client.devices)
            self.connected = True
            self._connected_at = time.monotonic()
            self._next_check = self._connected_at + 5
            self.status = f"verbonden, {len(self.devices)} apparaten"
            self._dirty.set()
            return True
        except Exception as e:
            self.connected = False
            self.client = None
            self.status = f"OpenRGB niet bereikbaar ({e.__class__.__name__})"
            return False

    def rescan(self):
        with self._lock:
            if self.client:
                try:
                    self.client.update()
                    self.devices = _make_devices(self.client.devices)
                    self.status = f"verbonden, {len(self.devices)} apparaten"
                except Exception as e:
                    self.status = f"fout bij verversen: {e}"
                    self.connected = False

    def resize_zone(self, dev_name, zone_name, size):
        """ARGB-header instellen op het aantal leds van de fan(s) die eraan hangen."""
        with self._lock:
            d = next((d for d in self.devices if d.name == dev_name), None)
            if not d:
                return False
            for name, _s, _n, resizable, lo, hi, z in d.zones:
                if name == zone_name and resizable:
                    z.resize(max(lo, min(hi, int(size))))
                    d.dev.update()
                    d.refresh_layout()
                    d._last = None
                    return True
        return False

    def apply_now(self):
        with self._lock:
            for d in self.devices:
                d._mode = None
                d._last = None
        self._dirty.set()

    # ---------- configuratie ----------
    def dev_cfg(self, key):
        devs = self.cfg.setdefault("devices", {})
        zone = "::" in key
        base = default_cfg(zone)
        c = devs.setdefault(key, base)
        for k, v in base.items():
            c.setdefault(k, v)
        return c

    # ---------- tekenen ----------
    def _render_test(self, d):
        tz = self.test
        if tz.get("hw"):
            sent = tz.setdefault("sent", set())
            if d.name in sent:
                return
            sent.add(d.name)
            try:
                if tz["dev"] == d.name:
                    if d.ensure_mode("static") or d.ensure_mode("direct"):
                        d.dev.set_color(RGBColor(*tz["color"]))
                elif d.ensure_software_mode():
                    d._last = None
                    d.push([(0, 0, 0)] * d.n_leds)
            except Exception as e:
                print(f"[rgb] hardware-test {d.name}: {e}")
            return
        if not d.ensure_software_mode() or d.n_leds == 0:
            return
        colors = [(0, 0, 0)] * d.n_leds
        if tz.get("dev") == d.name:
            for zname, start, cnt, *_ in d.zones:
                if tz.get("zone") not in (None, zname):
                    continue
                k = tz.get("count")
                for i in range(cnt):
                    if k is None:
                        c = tz["color"]
                    elif i == k - 1:
                        c = (255, 255, 255)        # laatste led van de telling: wit
                    elif i < k:
                        c = (0, 200, 40)
                    else:
                        c = (0, 0, 0)
                    if start + i < len(colors):
                        colors[start + i] = c
        d.push(colors)

    def hidden(self):
        return set(self.cfg.get("hidden_zones", []))

    def _render_device(self, d, t, dt):
        if self.test is not None:
            self._render_test(d)
            return
        sync = self.cfg.get("sync_all")
        dc = self.dev_cfg("__alle__") if sync else self.dev_cfg(d.name)
        hid = self.hidden()
        zone_cfgs = [] if sync else [(z, self.dev_cfg(f"{d.name}::{z[0]}")) for z in d.zones
                                     if f"{d.name}::{z[0]}" not in hid]
        own_zones = [(z, c) for z, c in zone_cfgs if c["effect"] != FOLLOW]

        if hasattr(d, "brightness"):          # eigen besturing met hardware-helderheid/-snelheid
            d.brightness = max(1, min(5, round(dc.get("brightness", 100) / 20)))
            d.speed = 0 if dc.get("speed", 50) < 35 else 2 if dc.get("speed", 50) > 80 else 1
        if dc["effect"] == "Hardware-modus" and not own_zones:
            if dc.get("hw_mode") and d._mode != dc["hw_mode"].lower():
                d.ensure_mode(dc["hw_mode"])
                try:
                    d.dev.set_color(RGBColor(*hex_to_rgb(dc["color"])))
                except Exception:
                    pass
            return
        if dc["effect"] == "Niet aansturen" and not own_zones:
            return
        if not d.ensure_software_mode():
            return
        n = d.n_leds
        if n == 0:
            return
        base_cfg = dc if dc["effect"] not in ("Niet aansturen", "Hardware-modus") else {"effect": "Uit"}
        colors = self.renderer.render(d.name, base_cfg, n, 0, n, t, dt, self.sensor_lookup)
        for (zname, start, cnt, *_), zc in own_zones:
            if cnt == 0:
                continue
            zcol = self.renderer.render(f"{d.name}::{zname}", zc, cnt, 0, cnt, t, dt, self.sensor_lookup)
            colors[start:start + cnt] = zcol
        for zname, start, cnt, *_ in d.zones:          # 'niet gebruikt' gemarkeerde zones: uit
            if f"{d.name}::{zname}" in self.hidden():
                colors[start:start + cnt] = [(0, 0, 0)] * cnt
        d.push(colors)

    def run(self):
        t0 = last = time.monotonic()
        next_retry = 0
        while not self._halt.is_set():
            if not self.connected:
                if self._want_connect.is_set() and time.monotonic() >= next_retry:
                    if not self._connect():
                        next_retry = time.monotonic() + 5
                if self.extra:
                    now = time.monotonic()
                    dt, last = min(0.5, now - last), now
                    try:
                        with self._lock:
                            for d in list(self.extra):
                                self._render_device(d, now - t0, dt)
                    except Exception as e:
                        self.status = f"effectfout: {e}"
                self._halt.wait(0.2)
                continue
            fps = max(2, min(60, int(self.cfg.get("fps", 20))))
            now = time.monotonic()
            # OpenRGB vindt apparaten niet allemaal tegelijk (bv. het moederbord via USB later
            # dan het geheugen): de eerste 2 minuten na verbinden regelmatig opnieuw kijken
            if self._orgb and now - self._connected_at < 120 and now >= self._next_check:
                self._next_check = now + 5
                try:
                    with self._lock:
                        before = len(self._orgb)
                        self.client.update()
                        if len(self.client.devices) != before:
                            self.devices = _make_devices(self.client.devices)
                            self.status = f"verbonden, {len(self._orgb)} apparaten"
                except Exception:
                    pass
            if not self._orgb and now >= next_retry:
                # OpenRGB is nog apparaten aan het zoeken: af en toe opnieuw vragen
                self.rescan()
                self.status = (f"verbonden, {len(self.devices)} apparaten" if self.devices
                               else "verbonden, OpenRGB zoekt nog apparaten…")
                next_retry = now + 4
            dt, last = min(0.5, now - last), now
            try:
                with self._lock:
                    for d in self.devices:
                        self._render_device(d, now - t0, dt)
            except (ConnectionError, OSError, BrokenPipeError) as e:
                self.connected = False
                self.status = f"verbinding met OpenRGB verbroken ({e.__class__.__name__})"
                next_retry = time.monotonic() + 3
            except Exception as e:
                self.status = f"effectfout: {e}"
            self._dirty.wait(1.0 / fps)
            self._dirty.clear()

    def hold_static(self, final=False):
        """Apparaten met een egale kleur (effect 'Statisch') in hun eigen Static-modus zetten en die
        in het apparaat opslaan. Dan blijft de verlichting zo staan als TempRGB afsluit, en ook na
        een herstart (tot iets anders de leds aanstuurt). final=True: render-lus stoppen."""
        done = []
        with self._lock:
            if final:
                self._halt.set()
            sync = self.cfg.get("sync_all")
            hid = self.hidden()
            for d in self.devices:
                dev = getattr(d, "dev", None)
                if dev is None or not hasattr(dev, "save_mode"):
                    continue
                dc = self.dev_cfg("__alle__") if sync else self.dev_cfg(d.name)
                if dc["effect"] != "Statisch":
                    continue

                def col(key, cfg):
                    return self.renderer.render(key, cfg, 1, 0, 1, 0.0, 0.0, self.sensor_lookup)[0]

                base = col(d.name, dc)
                try:
                    if not d.ensure_mode("static"):
                        continue
                    if d.zones and not sync:
                        for zname, _s, cnt, *_rest, zobj in d.zones:
                            if cnt == 0 or zobj is None:
                                continue
                            key = f"{d.name}::{zname}"
                            zc = self.dev_cfg(key)
                            c = (0, 0, 0) if key in hid else \
                                col(key, zc) if zc["effect"] == "Statisch" else base
                            zobj.set_color(RGBColor(*c))
                    else:
                        dev.set_color(RGBColor(*base))
                    dev.save_mode()
                    d._last = None
                    done.append(d.name)
                except Exception as e:
                    print(f"[rgb] vastzetten {d.name}: {e}")
        if done:
            print("[rgb] egale kleur vastgezet in: " + ", ".join(done))
        return done

    def stop(self):
        self._halt.set()
        try:
            if self.client:
                self.client.disconnect()
        except Exception:
            pass
