"""Hardwarescan + automatisch koppelen.

1. Leest moederbord, CPU, GPU('s) en RAM-modules uit via Windows (CIM/WMI).
2. Zoekt de hulptools: OpenRGB, LibreHardwareMonitor, PresentMon.
3. Kan ontbrekende tools installeren (winget / GitHub-release van Intel).
4. Start OpenRGB (SDK-server) en LHM (webserver) als ze nog niet draaien.
5. Signaleert software die met RGB-aansturing botst (Armoury Crate, iCUE).
"""
import glob
import json
import os
import re
import shutil
import subprocess
import urllib.request

from . import config

CREATE_NO_WINDOW = 0x08000000
NOWIN = CREATE_NO_WINDOW if os.name == "nt" else 0

PCI_VENDORS = {"1043": "ASUS", "10DE": "NVIDIA (Founders Edition)", "1462": "MSI",
               "1458": "Gigabyte", "3842": "EVGA", "19DA": "Zotac", "1569": "Palit/Gainward",
               "196E": "PNY", "1B4C": "KFA2/Galax", "1682": "XFX", "174B": "Sapphire",
               "148C": "PowerColor", "1849": "ASRock", "7377": "Colorful", "10B0": "Gainward",
               "17AA": "Lenovo (OEM)", "1028": "Dell (OEM)", "103C": "HP (OEM)"}

RAM_VENDORS = {"029E": "Corsair", "CE00": "Samsung", "80CE": "Samsung", "AD00": "SK Hynix",
               "2C00": "Micron/Crucial", "04CD": "G.Skill", "0198": "Kingston",
               "9801": "Kingston", "04F1": "Team", "059B": "Crucial"}

CONFLICTS = {
    "LightingService": "ASUS Armoury Crate / Aura (LightingService)",
    "ArmouryCrate": "ASUS Armoury Crate",
    "ArmourySocketServer": "ASUS Armoury Crate",
    "AuraService": "ASUS Aura Sync",
    "iCUE": "Corsair iCUE",
    "Corsair.Service": "Corsair iCUE service",
    "CorsairService": "Corsair iCUE service",
    "SignalRgb": "SignalRGB",
    "GPUTweakIII": "ASUS GPU Tweak III (RGB)",
}

TOOL_PATTERNS = {
    "openrgb": ["OpenRGB.exe"],
    "lhm": ["LibreHardwareMonitor.exe"],
    "presentmon": ["PresentMon-*-x64.exe", "PresentMon64*.exe", "PresentMon*.exe"],
}


def _ps(script, timeout=40):
    """PowerShell draaien en JSON terugkrijgen."""
    cmd = ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
           "-Command", script]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                       encoding="utf-8", errors="replace", creationflags=NOWIN)
    out = r.stdout.strip()
    if not out:
        return None
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return None


def _as_list(x):
    if x is None:
        return []
    return x if isinstance(x, list) else [x]


def is_admin():
    if os.name != "nt":
        return False
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


# ------------------------------------------------------------------ hardware

def scan_hardware():
    hw = {"board": {}, "cpu": [], "gpu": [], "ram": [], "monitors": [], "disks": [], "processes": [],
          "admin": is_admin()}
    if os.name != "nt":
        return hw
    script = r"""
$ErrorActionPreference='SilentlyContinue'
$b = Get-CimInstance Win32_BaseBoard | Select-Object Manufacturer,Product
$bios = Get-CimInstance Win32_BIOS | Select-Object SMBIOSBIOSVersion
$c = Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors,MaxClockSpeed
$g = Get-CimInstance Win32_VideoController | Select-Object Name,DriverVersion,PNPDeviceID,AdapterRAM
$m = Get-CimInstance Win32_PhysicalMemory | Select-Object DeviceLocator,Manufacturer,PartNumber,Capacity,ConfiguredClockSpeed
$p = Get-Process | Select-Object -ExpandProperty ProcessName -Unique
$mon = Get-CimInstance -Namespace root\wmi -ClassName WmiMonitorID | ForEach-Object {
  [pscustomobject]@{ maker = (($_.ManufacturerName | Where-Object { $_ -ne 0 } | ForEach-Object { [char]$_ }) -join '');
                     model = (($_.UserFriendlyName | Where-Object { $_ -ne 0 } | ForEach-Object { [char]$_ }) -join '') } }
$dsk = Get-CimInstance Win32_DiskDrive | Select-Object -ExpandProperty Model
[pscustomobject]@{board=$b; bios=$bios; cpu=$c; gpu=$g; ram=$m; proc=$p; mon=$mon; dsk=$dsk} | ConvertTo-Json -Depth 4 -Compress
"""
    data = _ps(script) or {}
    b = data.get("board") or {}
    hw["board"] = {"maker": (b.get("Manufacturer") or "").strip(),
                   "model": (b.get("Product") or "").strip(),
                   "bios": ((data.get("bios") or {}).get("SMBIOSBIOSVersion") or "").strip()}
    for c in _as_list(data.get("cpu")):
        hw["cpu"].append({"name": (c.get("Name") or "").strip(), "cores": c.get("NumberOfCores"),
                          "threads": c.get("NumberOfLogicalProcessors")})
    for g in _as_list(data.get("gpu")):
        pnp = g.get("PNPDeviceID") or ""
        m = re.search(r"SUBSYS_([0-9A-F]{4})([0-9A-F]{4})", pnp, re.I)
        sub_vendor = m.group(2).upper() if m else ""
        hw["gpu"].append({"name": g.get("Name") or "", "driver": g.get("DriverVersion") or "",
                          "brand": PCI_VENDORS.get(sub_vendor, sub_vendor or "?"),
                          "nvidia": "VEN_10DE" in pnp.upper()})
    for r in _as_list(data.get("ram")):
        maker = (r.get("Manufacturer") or "").strip()
        maker = RAM_VENDORS.get(maker.upper(), maker)
        part = (r.get("PartNumber") or "").strip()
        if part.upper().startswith("CM") and "corsair" not in maker.lower():
            maker = "Corsair"
        hw["ram"].append({"slot": r.get("DeviceLocator") or "", "maker": maker, "part": part,
                          "gb": round((r.get("Capacity") or 0) / 2**30),
                          "speed": r.get("ConfiguredClockSpeed")})
    hw["processes"] = _as_list(data.get("proc"))
    pnp_makers = {"AUS": "ASUS", "MSI": "MSI", "GSM": "LG", "SAM": "Samsung", "DEL": "Dell", "AOC": "AOC",
                  "BNQ": "BenQ", "GBT": "Gigabyte", "ACR": "Acer", "PHL": "Philips", "HWP": "HP", "LEN": "Lenovo",
                  "IVM": "iiyama", "VSC": "ViewSonic", "SNY": "Sony", "XMI": "Xiaomi", "AOR": "Aorus"}
    hw["monitors"] = [{"maker": pnp_makers.get(m.get("maker", ""), m.get("maker", "")), "model": m.get("model", "")}
                      for m in _as_list(data.get("mon")) if m and m.get("model")]
    hw["disks"] = [d.strip() for d in _as_list(data.get("dsk")) if d and d.strip()]
    return hw


def ram_rgb_guess(part):
    """Corsair-partnummers: CMW = Vengeance RGB Pro, CMH = Vengeance RGB (DDR5),
    CMN = Vengeance RGB RT/RS, CMG = Vengeance RGB RS, CMT = Dominator Platinum RGB,
    CMR = Vengeance RGB (DDR4)."""
    p = part.upper()
    for pre, name in (("CMW", "Vengeance RGB Pro"), ("CMH", "Vengeance RGB DDR5"),
                      ("CMN", "Vengeance RGB RT/RS"), ("CMG", "Vengeance RGB RS"),
                      ("CMT", "Dominator Platinum RGB"), ("CMR", "Vengeance RGB"),
                      ("CMP", "Dominator Platinum RGB DDR5")):
        if p.startswith(pre):
            return name
    return ""


def conflicts(processes):
    found = []
    for p in processes:
        for key, desc in CONFLICTS.items():
            if p.lower().startswith(key.lower()) and desc not in found:
                found.append(desc)
    return found


def ram_speed_note(ram):
    """Corsair-partnummer bevat de geadverteerde snelheid (…6000Z30 = 6000 MT/s)."""
    for r in ram:
        m = re.search(r"(\d{4})[A-Z]\d{2}$", r.get("part", ""))
        if m and r.get("speed") and int(r["speed"]) < int(m.group(1)) - 200:
            return (f"RAM draait op {r['speed']} MT/s, het geheugen is {m.group(1)} MT/s: "
                    f"EXPO/XMP staat waarschijnlijk uit in de BIOS.")
    return ""


# ------------------------------------------------------------------ tools zoeken

def _search_roots():
    la = os.environ.get("LOCALAPPDATA", "")
    roots = [config.TOOLS_DIR, config.BASE_DIR,
             os.environ.get("ProgramFiles", r"C:\Program Files"),
             os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
             os.path.join(la, "Programs"),
             os.path.join(la, "Microsoft", "WinGet", "Packages"),
             os.path.join(os.path.expanduser("~"), "Downloads"),
             os.path.join(os.path.expanduser("~"), "Documents")]
    return [r for r in roots if r and os.path.isdir(r)]


REG_NAMES = {"openrgb": "OpenRGB", "lhm": "LibreHardwareMonitor", "presentmon": "PresentMon"}


def _registry_locations(kind):
    """InstallLocation uit de Windows 'Programma's'-lijst (ook winget-portable installs)."""
    if os.name != "nt":
        return []
    import winreg
    want = REG_NAMES[kind].lower()
    out = []
    for hive, path in ((winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
                       (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
                       (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall")):
        try:
            root = winreg.OpenKey(hive, path)
        except OSError:
            continue
        for i in range(winreg.QueryInfoKey(root)[0]):
            try:
                sub = winreg.OpenKey(root, winreg.EnumKey(root, i))
                name = str(winreg.QueryValueEx(sub, "DisplayName")[0]).lower()
                if want not in name.replace(" ", ""):
                    continue
                for val in ("InstallLocation", "DisplayIcon"):
                    try:
                        loc = str(winreg.QueryValueEx(sub, val)[0]).strip('"').split(",")[0]
                        if loc:
                            out.append(loc if os.path.isdir(loc) else os.path.dirname(loc))
                    except OSError:
                        pass
            except OSError:
                continue
    return [o for o in out if o and os.path.isdir(o)]


def find_tool(kind, configured=""):
    if configured and os.path.isfile(configured):
        return configured
    pats = TOOL_PATTERNS[kind]
    la = os.environ.get("LOCALAPPDATA", "")
    extra = _registry_locations(kind) + [os.path.join(la, "Microsoft", "WinGet", "Links")]
    for root in extra:
        for depth in range(0, 3):
            for pat in pats:
                hits = [h for h in glob.glob(os.path.join(root, *(["*"] * depth), pat))
                        if os.path.isfile(h) and "frameview" not in h.lower()]
                if hits:
                    return os.path.realpath(sorted(hits, reverse=True)[0])
    for root in _search_roots():
        # beperkte diepte, anders wordt de scan traag
        for depth in range(0, 5):
            for pat in pats:
                hits = glob.glob(os.path.join(root, *(["*"] * depth), pat))
                hits = [h for h in hits if os.path.isfile(h) and "frameview" not in h.lower()]
                if hits:
                    hits.sort(reverse=True)  # hoogste versie eerst
                    return hits[0]
    w = shutil.which(pats[0])
    return w or ""


def find_all_tools(paths_cfg):
    return {
        "openrgb": find_tool("openrgb", paths_cfg.get("openrgb_exe", "")),
        "lhm": find_tool("lhm", paths_cfg.get("lhm_exe", "")),
        "presentmon": find_tool("presentmon", paths_cfg.get("presentmon_exe", "")),
    }


# ------------------------------------------------------------------ installeren

WINGET_IDS = {
    "openrgb": "CalcProgrammer1.OpenRGB",
    "lhm": "LibreHardwareMonitor.LibreHardwareMonitor",
    "pawnio": "namazso.PawnIO",
}


def winget_install(kind, log=print):
    pkg = WINGET_IDS[kind]
    if not shutil.which("winget"):
        log("winget niet gevonden; installeer de tool handmatig.")
        return False
    log(f"winget install {pkg} ...")
    r = subprocess.run(["winget", "install", "-e", "--id", pkg, "--silent",
                        "--accept-package-agreements", "--accept-source-agreements"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=NOWIN, timeout=900)
    tail = (r.stdout or "").strip().splitlines()[-3:]
    for t in tail:
        log("  " + t.strip())
    return r.returncode == 0 or "already installed" in (r.stdout or "").lower()


def _download(url, dest, log):
    log(f"download {url.rsplit('/', 1)[-1]} ...")
    req = urllib.request.Request(url, headers={"User-Agent": "TempRGB"})
    with urllib.request.urlopen(req, timeout=180) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f)
    log(f"  {os.path.getsize(dest) // 1024} KB binnen")


def _unzip(zip_path, target, log):
    import zipfile
    os.makedirs(target, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        for m in z.namelist():  # geen paden buiten de doelmap
            if m.startswith("/") or ".." in m.replace("\\", "/").split("/"):
                raise RuntimeError(f"onveilig pad in zip: {m}")
        z.extractall(target)
    os.remove(zip_path)
    log(f"  uitgepakt naar {target}")


def download_lhm(log=print):
    """LibreHardwareMonitor (portable, .NET Framework) van GitHub naar tools/."""
    api = "https://api.github.com/repos/LibreHardwareMonitor/LibreHardwareMonitor/releases/latest"
    req = urllib.request.Request(api, headers={"User-Agent": "TempRGB"})
    with urllib.request.urlopen(req, timeout=20) as r:
        rel = json.loads(r.read().decode())
    assets = {a["name"]: a["browser_download_url"] for a in rel.get("assets", [])}
    url = assets.get("LibreHardwareMonitor.zip") or next(
        (u for n, u in assets.items() if n.lower().endswith(".zip")), None)
    if not url:
        raise RuntimeError("geen zip in de LibreHardwareMonitor-release")
    target = os.path.join(config.TOOLS_DIR, "LibreHardwareMonitor")
    os.makedirs(config.TOOLS_DIR, exist_ok=True)
    zp = os.path.join(config.TOOLS_DIR, "lhm.zip")
    _download(url, zp, log)
    _unzip(zp, target, log)
    return find_tool("lhm")


OPENRGB_FALLBACK = ("https://codeberg.org/OpenRGB/OpenRGB/releases/download/release_1.1/"
                    "OpenRGB_1.1_Windows_64_8e16de2.zip")


def download_openrgb(log=print):
    """OpenRGB portable (Windows 64-bit) van openrgb.org/codeberg naar tools/."""
    url = None
    try:
        req = urllib.request.Request("https://openrgb.org/releases.html", headers={"User-Agent": "TempRGB"})
        with urllib.request.urlopen(req, timeout=20) as r:
            html = r.read().decode("utf-8", "replace")
        m = re.search(r'https://codeberg\.org/OpenRGB/OpenRGB/releases/download/release_[\d.]+/'
                      r'OpenRGB_[\d.]+_Windows_64_[0-9a-f]+\.zip', html)
        url = m.group(0) if m else None
    except Exception as e:
        log(f"  releasepagina niet bereikbaar ({e}), gebruik bekende link")
    url = url or OPENRGB_FALLBACK
    target = os.path.join(config.TOOLS_DIR, "OpenRGB")
    os.makedirs(config.TOOLS_DIR, exist_ok=True)
    zp = os.path.join(config.TOOLS_DIR, "openrgb.zip")
    _download(url, zp, log)
    _unzip(zp, target, log)
    return find_tool("openrgb")


def pawnio_installed():
    if os.name != "nt":
        return True
    r = subprocess.run(["sc", "query", "PawnIO"], capture_output=True, text=True, creationflags=NOWIN)
    return r.returncode == 0 and "SERVICE_NAME" in r.stdout.upper()


def download_presentmon(log=print):
    """Laatste PresentMon console-exe van GitHub (Intel, MIT-licentie) naar tools/."""
    os.makedirs(config.TOOLS_DIR, exist_ok=True)
    api = "https://api.github.com/repos/GameTechDev/PresentMon/releases?per_page=10"
    req = urllib.request.Request(api, headers={"User-Agent": "TempRGB"})
    with urllib.request.urlopen(req, timeout=20) as r:
        releases = json.loads(r.read().decode())
    for rel in releases:
        if rel.get("prerelease") or rel.get("draft"):
            continue
        for a in rel.get("assets", []):
            if re.fullmatch(r"PresentMon-[\d.]+-x64\.exe", a["name"]):
                dest = os.path.join(config.TOOLS_DIR, a["name"])
                log(f"download {a['name']} ({a['size'] // 1024} KB) ...")
                req = urllib.request.Request(a["browser_download_url"], headers={"User-Agent": "TempRGB"})
                with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
                    shutil.copyfileobj(r, f)
                return dest
    raise RuntimeError("geen PresentMon console-exe gevonden in de releases")


# ------------------------------------------------------------------ starten

def process_running(name_prefix):
    if os.name != "nt":
        return False
    r = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True,
                       creationflags=NOWIN, errors="replace")
    return any(line.lower().startswith(f'"{name_prefix.lower()}') for line in r.stdout.splitlines())


def stop_own_processes(name):
    """Stopt processen met deze naam die uit ónze tools-map draaien (bv. een oude
    OpenRGB met tray-icoon of het LibreHardwareMonitor-programma van eerdere versies)."""
    if os.name != "nt":
        return
    tools = config.TOOLS_DIR.replace("'", "''")
    script = (f"Get-Process -Name '{name}' -ErrorAction SilentlyContinue | "
              f"Where-Object {{ $_.Path -like '{tools}*' }} | Stop-Process -Force")
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                   capture_output=True, creationflags=NOWIN, timeout=20)


_openrgb_proc = None


def start_openrgb(exe):
    """OpenRGB onzichtbaar als SDK-server starten (geen venster, geen tray-icoon).
    Eigen instellingenmap in tools/, zodat een eventuele eigen OpenRGB-installatie
    niet wordt aangeraakt."""
    global _openrgb_proc
    if not exe or os.name != "nt":
        return False
    if _openrgb_proc and _openrgb_proc.poll() is None:
        return False
    stop_own_processes("OpenRGB")          # oude zichtbare instantie van ons
    if process_running("OpenRGB"):         # gebruiker draait zelf OpenRGB: daarmee verbinden
        return False
    cfg_dir = os.path.join(config.TOOLS_DIR, "openrgb-config")
    os.makedirs(cfg_dir, exist_ok=True)
    args = [exe, "--server", "--config", cfg_dir, "--noautoconnect"]
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = 0
    _openrgb_proc = subprocess.Popen(args, cwd=os.path.dirname(exe), creationflags=NOWIN,
                                     startupinfo=si, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True


def stop_openrgb():
    global _openrgb_proc
    p = _openrgb_proc
    _openrgb_proc = None
    if p and p.poll() is None:
        try:
            p.terminate()
            p.wait(5)
        except Exception:
            try:
                p.kill()
            except Exception:
                pass


def download_pawnio(log=print):
    """PawnIO-driver (ondertekend, open source) stil installeren."""
    exe = os.path.join(config.TOOLS_DIR, "PawnIO_setup.exe")
    if not os.path.isfile(exe):
        api = "https://api.github.com/repos/namazso/PawnIO.Setup/releases/latest"
        req = urllib.request.Request(api, headers={"User-Agent": "TempRGB"})
        with urllib.request.urlopen(req, timeout=20) as r:
            rel = json.loads(r.read().decode())
        url = next((a["browser_download_url"] for a in rel.get("assets", [])
                    if a["name"].lower() == "pawnio_setup.exe"), None)
        if not url:
            raise RuntimeError("PawnIO_setup.exe niet gevonden in de release")
        os.makedirs(config.TOOLS_DIR, exist_ok=True)
        _download(url, exe, log)
    return install_pawnio(exe, log)


def install_pawnio(exe, log=print):
    log("PawnIO-driver installeren (stil)…")
    r = subprocess.run([exe, "-install", "-silent"], capture_output=True, text=True, creationflags=NOWIN,
                       timeout=180)
    ok = pawnio_installed()
    log("  PawnIO " + ("geïnstalleerd" if ok else f"mislukt (code {r.returncode})"))
    return ok


# ------------------------------------------------------------------ RGB koppelen

def match_rgb_devices(hw, rgb_devices):
    """Koppel OpenRGB-apparaten aan de gevonden hardware voor de uitleg in de UI."""
    links = []
    board = f"{hw['board'].get('maker', '')} {hw['board'].get('model', '')}".strip()
    for d in rgb_devices:
        what = d.category
        if d.type == "MOTHERBOARD":
            what = f"Moederbord ({board})" if board else "Moederbord"
        elif d.type == "GPU":
            g = next((g for g in hw["gpu"] if g.get("nvidia")), None)
            what = f"Videokaart ({g['name']}, {g['brand']})" if g else "Videokaart"
        elif d.type == "DRAM":
            parts = {r["part"] for r in hw["ram"]}
            what = "Geheugen (" + ", ".join(sorted(parts)) + ")" if parts else "Geheugen"
        links.append((d.name, what, d.mode_names, d.has_direct))
    return links


def expectations(hw):
    """Wat we verwachten te kunnen aansturen, zodat je ziet wat er ontbreekt."""
    exp = []
    bm = hw["board"].get("maker", "").upper()
    model = hw["board"].get("model", "")
    if "ASUS" in bm or "ASUSTEK" in bm:
        exp.append(("Moederbord", f"ASUS {model} → ASUS Aura (OpenRGB)", "MOTHERBOARD"))
    elif bm:
        exp.append(("Moederbord", f"{bm} {model}", "MOTHERBOARD"))
    for g in hw["gpu"]:
        if g.get("nvidia"):
            note = {"ASUS": "ASUS Aura GPU (I2C)",
                    "NVIDIA (Founders Edition)": "alleen het witte logo; OpenRGB-ondersteuning beperkt",
                    "MSI": "MSI Mystic Light GPU", "EVGA": "EVGA GPU", "Gigabyte": "Gigabyte RGB Fusion GPU",
                    "Lenovo (OEM)": "OEM-kaart uit een Lenovo Legion: geen RGB-aansturing via OpenRGB bekend",
                    }.get(g["brand"], "afhankelijk van merk/model")
            exp.append(("Videokaart", f"{g['name']} ({g['brand']}) → {note}", "GPU"))
    rgb_ram = [r for r in hw["ram"] if ram_rgb_guess(r["part"])]
    if rgb_ram:
        names = sorted({ram_rgb_guess(r["part"]) for r in rgb_ram})
        exp.append(("Geheugen", f"Corsair {', '.join(names)} × {len(rgb_ram)} → SMBus (OpenRGB)", "DRAM"))
    elif hw["ram"]:
        exp.append(("Geheugen", ", ".join(f"{r['maker']} {r['part']}" for r in hw["ram"]), "DRAM"))
    return exp
