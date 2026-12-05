"""FPS meten met Intel PresentMon (console-versie, open source).

PresentMon luistert via ETW naar alle Present()-calls (DX9/11/12, Vulkan,
OpenGL). Wij lezen de CSV-uitvoer van stdout en rekenen de FPS uit voor het
proces dat op de voorgrond staat (het spel dat je speelt).
"""
import csv
import ctypes
import os
import subprocess
import threading
import time
from collections import deque

CREATE_NO_WINDOW = 0x08000000
SESSION = "TempRGB_FPS"


def foreground_pid():
    if os.name != "nt":
        return 0
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(ctypes.c_ulong)]
    hwnd = user32.GetForegroundWindow()
    pid = ctypes.c_ulong(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


class FpsMonitor(threading.Thread):
    WINDOW = 1.0  # seconden voor gemiddelde FPS

    def __init__(self, exe):
        super().__init__(daemon=True)
        self.exe = exe
        self.proc = None
        self.frames = {}        # pid -> deque[(aankomsttijd, frametime_ms)]
        self.names = {}         # pid -> procesnaam
        self.status = "niet gestart"
        self.running = False
        self._lock = threading.Lock()
        self._halt = threading.Event()

    def run(self):
        if not self.exe or not os.path.isfile(self.exe):
            self.status = "PresentMon niet gevonden (doe een HW-scan)"
            return
        args = [self.exe, "--output_stdout", "--stop_existing_session",
                "--session_name", SESSION]
        while not self._halt.is_set():
            try:
                self.proc = subprocess.Popen(
                    args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, encoding="utf-8", errors="replace", bufsize=1,
                    creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0)
            except OSError as e:
                self.status = f"PresentMon start niet: {e}"
                return
            self.running = True
            self.status = "actief"
            self._read(self.proc.stdout)
            self.running = False
            if self._halt.is_set():
                break
            # PresentMon gestopt: meestal geen adminrechten
            self.status = self.status if self.status.startswith("fout") else \
                "PresentMon stopte (start TempRGB als administrator)"
            self._halt.wait(5)

    def _read(self, stream):
        header = None
        i_app = i_pid = i_ft = -1
        last_text = []
        for line in stream:
            if self._halt.is_set():
                break
            if header is None:
                if "ProcessID" in line and "Application" in line:
                    header = next(csv.reader([line]))
                    i_app = header.index("Application")
                    i_pid = header.index("ProcessID")
                    for col in ("MsBetweenPresents", "FrameTime", "msBetweenPresents"):
                        if col in header:
                            i_ft = header.index(col)
                            break
                    if i_ft < 0:
                        self.status = "fout: onbekend PresentMon-formaat"
                        return
                else:
                    last_text.append(line.strip())
                    if any(w in line.lower() for w in ("error", "access", "privilege", "denied")):
                        self.status = "fout: " + line.strip()[:120]
                continue
            row = line.rstrip("\r\n").split(",")
            if len(row) <= max(i_pid, i_ft):
                continue
            try:
                pid = int(row[i_pid])
                ft = float(row[i_ft])
            except ValueError:
                continue
            if ft <= 0 or ft > 5000:
                continue
            now = time.monotonic()
            with self._lock:
                dq = self.frames.get(pid)
                if dq is None:
                    dq = self.frames[pid] = deque(maxlen=2000)
                    self.names[pid] = row[i_app]
                dq.append((now, ft))

    def stats(self, pid=None):
        """Geef (fps, frametime_ms, low1pct_fps, appnaam) voor het voorgrondproces."""
        if pid is None:
            pid = foreground_pid()
        now = time.monotonic()
        with self._lock:
            dq = self.frames.get(pid)
            # opruimen van oude processen
            for p in [p for p, d in self.frames.items() if d and now - d[-1][0] > 10]:
                del self.frames[p]
                self.names.pop(p, None)
            if not dq:
                return None
            recent = [ft for t, ft in dq if now - t <= self.WINDOW + 0.5]
            name = self.names.get(pid, "")
            longer = [ft for t, ft in dq if now - t <= 10]
        if not recent:
            return None
        # laatste ~1 s aan frames, op basis van frametijden zelf
        acc, n = 0.0, 0
        for ft in reversed(recent):
            acc += ft
            n += 1
            if acc >= self.WINDOW * 1000:
                break
        fps = 1000.0 * n / acc if acc > 0 else 0.0
        ft_avg = acc / n if n else 0.0
        low = None
        if len(longer) >= 20:
            worst = sorted(longer, reverse=True)
            k = max(1, len(worst) // 100)
            low = 1000.0 / (sum(worst[:k]) / k)
        return fps, ft_avg, low, name

    def stop(self):
        self._halt.set()
        p = self.proc
        if p and p.poll() is None:
            try:
                p.terminate()
            except Exception:
                pass
        # ETW-sessie netjes opruimen
        if self.exe and os.path.isfile(self.exe):
            try:
                subprocess.run([self.exe, "--terminate_existing_session", "--session_name", SESSION],
                               timeout=5, capture_output=True,
                               creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0)
            except Exception:
                pass
