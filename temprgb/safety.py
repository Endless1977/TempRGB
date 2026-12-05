"""Noodstop en 'terug naar standaard' voor overklokken.

Noodstop:
  1. alle overklok-instellingen terug naar standaard (GPU: vermogen, offsets,
     vaste klokken; CPU: de oorspronkelijke Windows-energie-instellingen);
  2. alle regelbare fans op 100 % — minstens 10 seconden, en daarna zolang
     een temperatuur nog boven de tolerantiegrens zit;
  3. daarna nemen de gewone fan-instellingen het weer over.

Tijdens een curve-test bewaakt TempRGB de temperaturen en de driver; gaat er
iets mis, dan gaat de noodstop vanzelf af. Sneltoets: Ctrl+Shift+F12.
"""
import time

from PySide6.QtCore import QObject, QTimer, Signal

from . import tuning

MIN_COOL_SECONDS = 10
MAX_COOL_SECONDS = 300          # veiligheidsplafond; daarna terug naar de normale fanregeling

# (zoekwoord in sensornaam, hardwaretype-fragment, tolerantie, kritiek) in °C
LIMITS = [
    ("GPU Core", "gpu", 75, 88),
    ("GPU Hot Spot", "gpu", 85, 100),
    ("GPU Memory Junction", "gpu", 90, 104),
    ("Core (Tctl/Tdie)", "cpu", 80, 95),
    ("CPU Package", "cpu", 80, 95),
]

DEFAULT_CPU = {"boost": 2, "max": 100, "min": 5}


class Safety(QObject):
    state_changed = Signal(str)     # tekst voor de UI

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.active = False         # noodkoeling bezig
        self.reason = ""
        self.started = 0.0
        self.test_until = 0.0       # curve-test loopt tot dit tijdstip
        self.test_cb = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(500)

    # ---------- temperaturen ----------
    def temps(self):
        """[(naam, waarde, tolerantie, kritiek)] voor de bewaakte sensoren."""
        out = []
        for s in list(self.app.hw.sensors.values()):
            if s.type != "Temperature" or s.value is None:
                continue
            for name, hw, tol, crit in LIMITS:
                if s.name == name and hw in s.hw_type.lower():
                    out.append((f"{s.hardware}: {s.name}", s.value, tol, crit))
        return out

    def within_tolerance(self):
        return all(v < tol for _n, v, tol, _c in self.temps())

    # ---------- standaardwaarden ----------
    def cpu_original(self):
        t = self.app.cfg.setdefault("tuning", {})
        if "cpu_original" not in t:
            cur = tuning.cpu_power_get()
            if cur:
                t["cpu_original"] = {k: cur[k] for k in ("boost", "max", "min") if k in cur}
                self.app.save_later()
        return t.get("cpu_original") or DEFAULT_CPU

    def reset_all(self):
        msgs = []
        g = self.app.gpu
        if g.ok:
            for i in range(len(g.handles)):
                msgs.append("GPU: " + g.reset(i))
        cp = self.cpu_original()
        msgs.append("CPU: " + tuning.cpu_power_set(cp.get("boost"), cp.get("max"), cp.get("min")))
        self.app.oc_applied = False
        print("[oc] terug naar standaard: " + " | ".join(msgs))
        return msgs

    # ---------- noodstop ----------
    def emergency(self, reason="handmatig"):
        self.reason = reason
        self.test_until = 0.0
        cb, self.test_cb = self.test_cb, None
        print(f"[NOODSTOP] {reason}")
        try:
            self.reset_all()
        except Exception as e:
            print(f"[NOODSTOP] reset-fout: {e}")
        self.active = True
        self.started = time.monotonic()
        self.app.fans.emergency = True
        for cid in list(self.app.hw.controls):
            self.app.hw.set_control(cid, 100)
        self.state_changed.emit(f"NOODSTOP: {reason} — alles op standaard, fans 100 %")
        if cb:
            cb(False, reason)

    # ---------- curve-test ----------
    def start_test(self, seconds, done_cb):
        self.test_until = time.monotonic() + seconds
        self.test_cb = done_cb
        self.state_changed.emit(f"Test loopt ({seconds} s). Noodstop: knop of Ctrl+Shift+F12")

    def _check_test(self):
        for name, v, _tol, crit in self.temps():
            if v >= crit:
                return f"{name} {v:.0f} °C (grens {crit} °C)"
        g = self.app.gpu
        if g.ok:
            try:
                g.nv.nvmlDeviceGetTemperature(g.handles[0], 0)
            except Exception as e:      # driver weggevallen / herstart (TDR)
                return f"videokaartdriver reageert niet ({e})"
        return ""

    def _tick(self):
        now = time.monotonic()
        if self.test_until:
            problem = self._check_test()
            if problem:
                self.emergency(problem)
                return
            left = self.test_until - now
            if left <= 0:
                cb, self.test_cb, self.test_until = self.test_cb, None, 0.0
                self.state_changed.emit("Test voltooid zonder problemen.")
                if cb:
                    cb(True, "")
            else:
                hot = max((v - tol for _n, v, tol, _c in self.temps()), default=-99)
                self.state_changed.emit(f"Test loopt nog {left:.0f} s · warmste onderdeel "
                                        f"{'boven' if hot > 0 else 'onder'} tolerantie "
                                        f"({hot:+.0f} °C) · noodstop: Ctrl+Shift+F12")
        if self.active:
            el = now - self.started
            for cid in list(self.app.hw.controls):     # blijf 100 % afdwingen
                self.app.hw.set_control(cid, 100)
            ok = self.within_tolerance()
            if (el >= MIN_COOL_SECONDS and ok) or el >= MAX_COOL_SECONDS:
                self.active = False
                self.app.fans.emergency = False
                self.app.fans.state.clear()             # curves pakken het opnieuw op
                for cid in list(self.app.hw.controls):
                    if self.app.fans.chan_cfg(cid)["mode"] == "BIOS":
                        self.app.hw.set_default(cid)
                self.state_changed.emit(f"Noodkoeling klaar na {el:.0f} s — temperaturen binnen de grens. "
                                        "Fans weer op hun eigen instelling.")
            else:
                warm = [f"{n.split(': ')[-1]} {v:.0f}°" for n, v, tol, _c in self.temps() if v >= tol]
                self.state_changed.emit(f"NOODKOELING {el:.0f} s — {self.reason}"
                                        + (f" · nog te warm: {', '.join(warm)}" if warm else ""))
