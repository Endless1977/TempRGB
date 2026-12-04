"""Overklokken / afstemmen.

GPU  : NVIDIA NVML (officiële driver-bibliotheek): vermogenslimiet, klok-offsets,
       vaste klokken. Grenzen komen van de driver zelf.
CPU  : Windows-energiebeheer (boost-modus, max/min processorstatus) — veilig.
       Echte CPU-overklok (PBO / Curve Optimizer) en RAM (EXPO, timings) gaan
       via de BIOS; die tonen we alleen.
"""
import os
import re
import subprocess

NOWIN = 0x08000000 if os.name == "nt" else 0

# veilige grenzen voor de normale modus
SAFE_CORE = (-200, 100)     # MHz
SAFE_MEM = (-500, 500)      # MHz
SAFE_POWER_MIN_FRAC = 0.7   # niet lager dan 70 % van standaard


class GpuTuner:
    def __init__(self):
        self.ok = False
        self.status = "niet geladen"
        self.nv = None
        self.handles = []
        self.applied = {}       # idx -> dict met wat we hebben gezet (om terug te zetten)
        try:
            import pynvml as nv
            nv.nvmlInit()
            self.nv = nv
            for i in range(nv.nvmlDeviceGetCount()):
                self.handles.append(nv.nvmlDeviceGetHandleByIndex(i))
            self.ok = bool(self.handles)
            self.status = f"{len(self.handles)} NVIDIA-GPU" if self.ok else "geen NVIDIA-GPU"
        except ImportError:
            self.status = "nvidia-ml-py ontbreekt (draai install.bat)"
        except Exception as e:
            self.status = f"NVML niet beschikbaar: {e}"

    def _try(self, fn, *a, default=None):
        try:
            return fn(*a)
        except Exception:
            return default

    def info(self, idx=0):
        nv, h = self.nv, self.handles[idx]
        d = {"name": self._try(nv.nvmlDeviceGetName, h, default="?")}
        if isinstance(d["name"], bytes):
            d["name"] = d["name"].decode()
        d["driver"] = self._try(nv.nvmlSystemGetDriverVersion, default="?")
        if isinstance(d["driver"], bytes):
            d["driver"] = d["driver"].decode()
        c = self._try(nv.nvmlDeviceGetPowerManagementLimitConstraints, h)
        d["power_min"], d["power_max"] = (c[0] / 1000, c[1] / 1000) if c else (None, None)
        d["power_default"] = (self._try(nv.nvmlDeviceGetPowerManagementDefaultLimit, h) or 0) / 1000 or None
        d["power_now"] = (self._try(nv.nvmlDeviceGetPowerManagementLimit, h) or 0) / 1000 or None
        d["power_draw"] = (self._try(nv.nvmlDeviceGetPowerUsage, h) or 0) / 1000
        d["temp"] = self._try(nv.nvmlDeviceGetTemperature, h, 0)
        d["core_clock"] = self._try(nv.nvmlDeviceGetClockInfo, h, nv.NVML_CLOCK_GRAPHICS)
        d["mem_clock"] = self._try(nv.nvmlDeviceGetClockInfo, h, nv.NVML_CLOCK_MEM)
        d["core_max"] = self._try(nv.nvmlDeviceGetMaxClockInfo, h, nv.NVML_CLOCK_GRAPHICS)
        d["core_offset"] = self._try(nv.nvmlDeviceGetGpcClkVfOffset, h)
        d["mem_offset"] = self._try(nv.nvmlDeviceGetMemClkVfOffset, h)
        r = self._try(nv.nvmlDeviceGetGpcClkMinMaxVfOffset, h)
        d["core_range"] = tuple(r) if r else None
        r = self._try(nv.nvmlDeviceGetMemClkMinMaxVfOffset, h)
        d["mem_range"] = tuple(r) if r else None
        d["fans"] = self._try(nv.nvmlDeviceGetNumFans, h, default=0)
        d["fan_speed"] = self._try(nv.nvmlDeviceGetFanSpeed, h)
        return d

    # ----- zetten (geeft (ok, melding)) -----
    def _set(self, label, fn, *a):
        try:
            fn(*a)
            return True, f"{label} toegepast"
        except Exception as e:
            name = type(e).__name__
            msg = str(e)
            if "Not Supported" in msg or "NOT_SUPPORTED" in name:
                return False, f"{label}: niet ondersteund door deze kaart/driver"
            if "Permission" in msg:
                return False, f"{label}: geen rechten (start als administrator)"
            return False, f"{label}: {msg}"

    def set_power(self, idx, watts):
        return self._set(f"Vermogenslimiet {watts:.0f} W", self.nv.nvmlDeviceSetPowerManagementLimit,
                         self.handles[idx], int(watts * 1000))

    def set_core_offset(self, idx, mhz):
        return self._set(f"Core-offset {mhz:+d} MHz", self.nv.nvmlDeviceSetGpcClkVfOffset, self.handles[idx], int(mhz))

    def set_mem_offset(self, idx, mhz):
        return self._set(f"Geheugen-offset {mhz:+d} MHz", self.nv.nvmlDeviceSetMemClkVfOffset,
                         self.handles[idx], int(mhz))

    def lock_clocks(self, idx, lo, hi):
        return self._set(f"Vaste GPU-klok {lo}-{hi} MHz", self.nv.nvmlDeviceSetGpuLockedClocks,
                         self.handles[idx], int(lo), int(hi))

    def reset(self, idx):
        msgs = []
        h = self.handles[idx]
        info = self.info(idx)
        if info.get("power_default"):
            msgs.append(self.set_power(idx, info["power_default"])[1])
        if info.get("core_offset") not in (None, 0):
            msgs.append(self.set_core_offset(idx, 0)[1])
        if info.get("mem_offset") not in (None, 0):
            msgs.append(self.set_mem_offset(idx, 0)[1])
        ok, m = self._set("Vaste klokken uit", self.nv.nvmlDeviceResetGpuLockedClocks, h)
        if ok:
            msgs.append(m)
        return "; ".join(msgs) or "standaard"


# ------------------------------------------------------------------ CPU via Windows-energiebeheer

BOOST_MODES = {0: "Uitgeschakeld", 1: "Ingeschakeld", 2: "Agressief", 3: "Efficiënt ingeschakeld",
               4: "Efficiënt agressief", 5: "Agressief bij garantie", 6: "Efficiënt agressief bij garantie"}
_SUB = "SUB_PROCESSOR"


def _powercfg(*args):
    r = subprocess.run(["powercfg", *args], capture_output=True, text=True, creationflags=NOWIN,
                       encoding="utf-8", errors="replace")
    return r.returncode, r.stdout + r.stderr


def cpu_power_get():
    out = {}
    if os.name != "nt":
        return out
    for key, alias in (("boost", "PERFBOOSTMODE"), ("max", "PROCTHROTTLEMAX"), ("min", "PROCTHROTTLEMIN")):
        rc, txt = _powercfg("/query", "SCHEME_CURRENT", _SUB, alias)
        vals = re.findall(r"0x([0-9a-fA-F]+)", txt)
        if rc == 0 and len(vals) >= 2:
            out[key] = int(vals[-2], 16)  # AC-waarde (netstroom)
    rc, txt = _powercfg("/getactivescheme")
    out["scheme"] = txt.strip().split("(")[-1].rstrip(")") if rc == 0 else "?"
    return out


def cpu_power_set(boost=None, max_state=None, min_state=None):
    msgs = []
    for alias, val, label in (("PERFBOOSTMODE", boost, "boost-modus"),
                              ("PROCTHROTTLEMAX", max_state, "max. processorstatus"),
                              ("PROCTHROTTLEMIN", min_state, "min. processorstatus")):
        if val is None:
            continue
        rc, txt = _powercfg("/setacvalueindex", "SCHEME_CURRENT", _SUB, alias, str(int(val)))
        msgs.append(f"{label}: {'ok' if rc == 0 else txt.strip()[:80]}")
    _powercfg("/setactive", "SCHEME_CURRENT")
    return "; ".join(msgs)
