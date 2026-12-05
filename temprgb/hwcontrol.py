"""Hardware-besturing via LibreHardwareMonitorLib (in-process, via pythonnet).

* Leest ALLE hardware en sensoren (voor het geavanceerde tabblad).
* Geeft toegang tot 'Control'-sensoren: fan-PWM van het moederbord (Super-I/O)
  en de fans van de videokaart (NvAPI).
* FanEngine past fancurves toe met veiligheidsregels.

Alle aanroepen naar de .NET-bibliotheek lopen via één thread (een wachtrij),
zodat er nooit twee threads tegelijk aan de hardware zitten.
"""
import atexit
import glob
import os
import queue
import threading
import time

from . import config

SAFE_MIN_DUTY = 25        # % — normale modus: fans nooit lager
EMERGENCY_TEMP = 90       # °C — normale modus: daarboven altijd 100 %
SENSOR_TIMEOUT = 4.0      # s — geen sensorwaarde → fan naar 100 %


def lhm_dir():
    hits = glob.glob(os.path.join(config.TOOLS_DIR, "LibreHardwareMonitor", "**", "LibreHardwareMonitorLib.dll"),
                     recursive=True)
    return os.path.dirname(hits[0]) if hits else ""


class HwSensor:
    __slots__ = ("id", "name", "type", "value", "min", "max", "hardware", "hw_type", "index", "control")

    def __init__(self, **kw):
        for k in self.__slots__:
            setattr(self, k, kw.get(k))


class HwControl:
    """Eén regelbaar kanaal (bv. 'CPU Fan' of 'GPU Fan 1')."""

    def __init__(self, cid, name, hardware, hw_type, lo, hi):
        self.id = cid
        self.name = name
        self.hardware = hardware
        self.hw_type = hw_type
        self.min = lo
        self.max = hi
        self.value = None       # huidige software-waarde (%)
        self.mode = "Default"
        self.rpm_id = ""        # bijbehorende toerentalsensor
        self.rpm = None

    @property
    def label(self):
        return f"{self.name} ({self.hardware})"


def _unblock_runtime(lhm):
    """.NET Framework weigert DLL's met de 'van internet'-markering (Zone.Identifier) uit een
    gedownloade zip. Vóór elke keer laden de markering weghalen bij pythonnet, clr_loader en
    LibreHardwareMonitor (zelfde als 'Blokkering opheffen' in Eigenschappen)."""
    if os.name != "nt":
        return
    dirs = [lhm]
    for mod in ("pythonnet", "clr_loader"):
        try:
            m = __import__(mod)
            dirs.append(os.path.dirname(m.__file__))
        except Exception:
            pass
    n = 0
    for base in dirs:
        for root, _d, files in os.walk(base):
            for f in files:
                try:
                    os.remove(os.path.join(root, f) + ":Zone.Identifier")
                    n += 1
                except OSError:
                    pass
    if n:
        print(f"[hw] blokkering opgeheven voor {n} bestanden in {', '.join(dirs)}")


class LhmBackend(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.ok = False
        self.status = "niet gestart"
        self.sensors = {}       # id -> HwSensor
        self.hardware = []      # [(naam, type, id, [sub-namen])]
        self.controls = {}      # id -> HwControl
        self._raw_controls = {}  # id -> .NET IControl
        self._q = queue.Queue()
        self._halt = threading.Event()
        self._touched = set()
        self.ready = threading.Event()

    # ---------- publiek (thread-safe) ----------
    def set_control(self, cid, percent):
        self._q.put(("set", cid, float(percent)))

    def set_default(self, cid):
        self._q.put(("default", cid, None))

    def restore_all(self, wait=True):
        """Alle fans terug naar BIOS/driver-regeling."""
        done = threading.Event()
        self._q.put(("restore", None, done))
        if wait:
            done.wait(3)

    def stop(self):
        self.restore_all(wait=True)
        self._halt.set()
        # wachten tot computer.Close() klaar is, anders crasht .NET bij het afsluiten van Python
        if self.is_alive():
            self.join(timeout=5)

    # ---------- intern ----------
    def _load(self):
        d = lhm_dir()
        if not d:
            raise RuntimeError("LibreHardwareMonitorLib.dll niet gevonden (doe de HW-scan met 'tools installeren')")
        _unblock_runtime(d)
        try:
            from pythonnet import set_runtime
            from clr_loader import get_netfx
            try:
                set_runtime(get_netfx())
            except Exception:
                pass  # runtime al gekozen
        except ImportError as e:
            raise RuntimeError("pythonnet ontbreekt: draai install.bat opnieuw") from e
        import clr
        from System import AppDomain, ResolveEventHandler
        from System.Reflection import Assembly

        def resolve(_sender, args):
            name = str(args.Name).split(",")[0]
            p = os.path.join(d, name + ".dll")
            return Assembly.LoadFrom(p) if os.path.isfile(p) else None

        AppDomain.CurrentDomain.AssemblyResolve += ResolveEventHandler(resolve)
        clr.AddReference(os.path.join(d, "LibreHardwareMonitorLib.dll"))
        from LibreHardwareMonitor.Hardware import Computer
        c = Computer()
        for prop in ("IsCpuEnabled", "IsGpuEnabled", "IsMemoryEnabled", "IsMotherboardEnabled",
                     "IsControllerEnabled", "IsStorageEnabled", "IsPsuEnabled", "IsNetworkEnabled",
                     "IsBatteryEnabled"):
            try:
                setattr(c, prop, True)
            except Exception:
                pass
        c.Open()
        return c

    def _walk(self, computer):
        sensors, hardware, raw = {}, [], {}

        def visit(hw, parent_name=""):
            hw.Update()
            name = str(hw.Name)
            htype = str(hw.HardwareType)
            subs = list(hw.SubHardware)
            hardware.append((name if not parent_name else f"{parent_name} › {name}", htype,
                             str(hw.Identifier), [str(s.Name) for s in subs]))
            for s in hw.Sensors:
                sid = str(s.Identifier)
                ctrl = s.Control
                hs = HwSensor(id=sid, name=str(s.Name), type=str(s.SensorType),
                              value=None if s.Value is None else float(s.Value),
                              min=None if s.Min is None else float(s.Min),
                              max=None if s.Max is None else float(s.Max),
                              hardware=name, hw_type=htype, index=int(s.Index),
                              control=bool(ctrl is not None))
                sensors[sid] = hs
                if ctrl is not None:
                    raw[sid] = ctrl
            for sub in subs:
                visit(sub, name)

        for hw in computer.Hardware:
            visit(hw)
        return sensors, hardware, raw

    def _sync_controls(self, sensors, raw):
        for sid, ctrl in raw.items():
            s = sensors[sid]
            c = self.controls.get(sid)
            if c is None:
                try:
                    lo, hi = float(ctrl.MinSoftwareValue), float(ctrl.MaxSoftwareValue)
                except Exception:
                    lo, hi = 0.0, 100.0
                c = self.controls[sid] = HwControl(sid, s.name, s.hardware, s.hw_type, lo, hi)
                # zoek de toerentalsensor met dezelfde index op dezelfde hardware
                fans = [f for f in sensors.values()
                        if f.hardware == s.hardware and f.type == "Fan" and f.index == s.index]
                if fans:
                    c.rpm_id = fans[0].id
            try:
                c.mode = str(ctrl.ControlMode)
                c.value = float(ctrl.SoftwareValue)
            except Exception:
                pass
            if c.rpm_id in sensors:
                c.rpm = sensors[c.rpm_id].value

    def _do(self, cmd, cid, arg):
        if cmd == "restore":
            for k in list(self._touched):
                try:
                    self._raw_controls[k].SetDefault()
                except Exception:
                    pass
            self._touched.clear()
            if arg is not None:
                arg.set()
            return
        ctrl = self._raw_controls.get(cid)
        if ctrl is None:
            return
        if cmd == "set":
            c = self.controls.get(cid)
            lo, hi = (c.min, c.max) if c else (0.0, 100.0)
            ctrl.SetSoftware(max(lo, min(hi, arg)))
            self._touched.add(cid)
        elif cmd == "default":
            ctrl.SetDefault()
            self._touched.discard(cid)

    def run(self):
        try:
            self.status = "LibreHardwareMonitor-bibliotheek laden…"
            computer = self._load()
        except Exception as e:
            self.status = f"fout: {e}"
            print(f"[hw] {self.status}")
            self.ready.set()
            return
        atexit.register(lambda: self.restore_all(wait=True))
        self.ok = True
        self.status = "actief"
        last = 0.0
        while not self._halt.is_set():
            # eerst opdrachten (snel reageren), dan elke seconde verversen
            try:
                cmd, cid, arg = self._q.get(timeout=0.1)
                try:
                    self._do(cmd, cid, arg)
                except Exception as e:
                    print(f"[hw] {cmd} {cid}: {e}")
                continue
            except queue.Empty:
                pass
            if time.time() - last >= 1.0:
                last = time.time()
                try:
                    sensors, hardware, raw = self._walk(computer)
                    self._raw_controls = raw
                    self._sync_controls(sensors, raw)
                    self.sensors, self.hardware = sensors, hardware
                    self.ready.set()
                except Exception as e:
                    self.status = f"leesfout: {e}"
        try:
            computer.Close()
        except Exception:
            pass


# ------------------------------------------------------------------ fancurves

def default_fan_cfg():
    return {"mode": "BIOS", "fixed": 50, "sensor": "", "points": [[30, 30], [50, 40], [65, 60], [75, 80], [85, 100]],
            "hysteresis": 2, "step": 5}


PRESETS = {
    "Stil": [[30, 25], [55, 30], [70, 50], [80, 75], [88, 100]],
    "Normaal": [[30, 30], [50, 40], [65, 60], [75, 80], [85, 100]],
    "Prestatie": [[30, 45], [45, 55], [60, 75], [70, 90], [80, 100]],
    "Max": [[20, 100], [100, 100]],
}


def curve_value(points, temp):
    pts = sorted(points)
    if not pts:
        return 100.0
    if temp <= pts[0][0]:
        return float(pts[0][1])
    if temp >= pts[-1][0]:
        return float(pts[-1][1])
    for (t0, v0), (t1, v1) in zip(pts, pts[1:]):
        if t0 <= temp <= t1:
            return v0 + (v1 - v0) * (temp - t0) / max(1e-6, t1 - t0)
    return float(pts[-1][1])


class FanEngine(threading.Thread):
    """Past elke seconde de fancurves toe. Veiligheid in normale modus:
    minimum duty, noodtemperatuur → 100 %, geen sensor → 100 %."""

    def __init__(self, backend, cfg, sensor_lookup):
        super().__init__(daemon=True)
        self.backend = backend
        self.cfg = cfg                  # cfg["fans"]
        self.lookup = sensor_lookup     # id -> object met .value (webreader of backend)
        self.state = {}                 # cid -> {"temp":…, "target":…, "last_ok":…}
        self.emergency = False          # noodstop: Safety stuurt de fans zelf (100 %)
        self._halt = threading.Event()

    def chan_cfg(self, cid):
        ch = self.cfg.setdefault("channels", {})
        c = ch.setdefault(cid, default_fan_cfg())
        for k, v in default_fan_cfg().items():
            c.setdefault(k, v)
        return c

    def _temp(self, sid):
        s = self.backend.sensors.get(sid) or self.lookup(sid)
        v = getattr(s, "value", None) if s is not None else None
        return v

    def compute(self, cid, ctrl):
        c = self.chan_cfg(cid)
        adv = self.cfg.get("advanced_unlocked", False) and self.cfg.get("no_safety", False)
        lo_safe = 0 if adv else SAFE_MIN_DUTY
        st = self.state.setdefault(cid, {"target": None, "temp": None, "last_ok": time.time()})
        mode = c["mode"]
        if mode == "BIOS":
            return None
        if mode == "Vast %":
            return max(lo_safe, min(100, c["fixed"]))
        temp = self._temp(c["sensor"])
        if temp is None:
            if time.time() - st["last_ok"] > SENSOR_TIMEOUT and not adv:
                st["reason"] = "geen sensorwaarde → 100 %"
                return 100.0
            return st["target"]
        st["last_ok"] = time.time()
        # hysterese: bij dalende temperatuur pas reageren na x graden
        prev = st["temp"]
        hyst = float(c.get("hysteresis", 2))
        if prev is not None and temp < prev and prev - temp < hyst:
            temp = prev
        st["temp"] = temp
        if temp >= EMERGENCY_TEMP and not adv:
            st["reason"] = f"noodtemperatuur {EMERGENCY_TEMP} °C → 100 %"
            return 100.0
        st["reason"] = ""
        v = curve_value(c["points"], temp)
        v = max(lo_safe, min(100, v))
        # rustig oplopen/afbouwen (max 'step' % per seconde omlaag, omhoog direct)
        if st["target"] is not None and v < st["target"]:
            v = max(v, st["target"] - float(c.get("step", 5)))
        return v

    def run(self):
        self.backend.ready.wait(30)
        while not self._halt.is_set():
            if self.backend.ok and not self.emergency:
                for cid, ctrl in list(self.backend.controls.items()):
                    try:
                        target = self.compute(cid, ctrl)
                        st = self.state.setdefault(cid, {})
                        if target is None:
                            if st.get("target") is not None:
                                self.backend.set_default(cid)
                            st["target"] = None
                            continue
                        if st.get("target") is None or abs(target - st["target"]) >= 0.5:
                            self.backend.set_control(cid, target)
                        st["target"] = target
                    except Exception as e:
                        print(f"[fan] {cid}: {e}")
            self._halt.wait(1.0)

    def stop(self):
        self._halt.set()
