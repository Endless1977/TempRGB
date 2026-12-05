"""Bouwt een standalone TempRGB (geen Python of losse tools nodig).

Gebruik (op Windows):   python build.py
Resultaat:              dist/TempRGB/TempRGB.exe  +  dist/TempRGB-portable.zip

Wat erin zit:
  TempRGB.exe                 het programma (vraagt zelf om adminrechten)
  tools/LibreHardwareMonitor  sensor- en fanbibliotheek (MPL-2.0)
  tools/OpenRGB               RGB-module, draait onzichtbaar (GPL-2.0, broncode: codeberg.org/OpenRGB)
  tools/PresentMon-*.exe      FPS-module (MIT)
  tools/PawnIO_setup.exe      driver-installatie, wordt bij de eerste start aangeboden
"""
import os
import shutil
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
BUILD = os.path.join(HERE, "build")
DIST = os.path.join(HERE, "dist")
STAGE_TOOLS = os.path.join(BUILD, "tools")


def log(msg):
    print(msg, flush=True)


def fetch_tools():
    from temprgb import config, hwscan
    config.TOOLS_DIR = STAGE_TOOLS
    os.makedirs(STAGE_TOOLS, exist_ok=True)
    if not hwscan.find_tool("lhm"):
        hwscan.download_lhm(log)
    if not hwscan.find_tool("openrgb"):
        hwscan.download_openrgb(log)
    if not hwscan.find_tool("presentmon"):
        hwscan.download_presentmon(log)
    pawn = os.path.join(STAGE_TOOLS, "PawnIO_setup.exe")
    if not os.path.isfile(pawn):
        import json
        import urllib.request
        req = urllib.request.Request("https://api.github.com/repos/namazso/PawnIO.Setup/releases/latest",
                                     headers={"User-Agent": "TempRGB"})
        with urllib.request.urlopen(req, timeout=20) as r:
            rel = json.loads(r.read().decode())
        url = next(a["browser_download_url"] for a in rel["assets"] if a["name"].lower() == "pawnio_setup.exe")
        hwscan._download(url, pawn, log)
    # het LibreHardwareMonitor-programma zelf is niet nodig, alleen de bibliotheek
    for f in ("LibreHardwareMonitor.exe", "LibreHardwareMonitor.exe.config", "LibreHardwareMonitor.config"):
        p = os.path.join(STAGE_TOOLS, "LibreHardwareMonitor", f)
        if os.path.isfile(p):
            os.remove(p)


def make_icon():
    """Icoon: wapen.png als die er is, anders het TempRGB-icoon."""
    ico = os.path.join(BUILD, "TempRGB.ico")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QGuiApplication, QImage
    app = QGuiApplication.instance() or QGuiApplication([])
    from temprgb.app import make_icon as mk
    img = mk().pixmap(256, 256).toImage()
    os.makedirs(BUILD, exist_ok=True)
    ok = img.convertToFormat(QImage.Format_ARGB32).save(ico, "ICO")
    _ = app
    return ico if ok else None


def pyinstaller(ico):
    args = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--uac-admin",
            "--name", "TempRGB", "--distpath", DIST, "--workpath", os.path.join(BUILD, "work"),
            "--specpath", BUILD,
            "--collect-all", "pythonnet", "--collect-all", "clr_loader",
            "--hidden-import", "pynvml", "--hidden-import", "openrgb",
            os.path.join(HERE, "TempRGB.pyw")]
    if ico:
        args[3:3] = ["--icon", ico]
    log("PyInstaller: " + " ".join(args[2:]))
    subprocess.check_call(args)


def assemble():
    out = os.path.join(DIST, "TempRGB")
    dst = os.path.join(out, "tools")
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(STAGE_TOOLS, dst)
    for f in ("README.md", "wapen.png", "rgb_scan.bat"):
        if os.path.isfile(os.path.join(HERE, f)):
            shutil.copy2(os.path.join(HERE, f), out)
    with open(os.path.join(out, "LICENTIES.txt"), "w", encoding="utf-8") as f:
        f.write("TempRGB bevat de volgende onderdelen van derden:\n"
                "- LibreHardwareMonitorLib — MPL-2.0 — https://github.com/LibreHardwareMonitor/LibreHardwareMonitor\n"
                "- OpenRGB — GPL-2.0 — broncode: https://codeberg.org/OpenRGB/OpenRGB\n"
                "- Intel PresentMon — MIT — https://github.com/GameTechDev/PresentMon\n"
                "- PawnIO — https://github.com/namazso/PawnIO\n"
                "- Qt / PySide6 — LGPL-3.0 — https://www.qt.io\n")
    zpath = os.path.join(DIST, "TempRGB-portable.zip")
    log(f"zip maken: {zpath}")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for root, _dirs, files in os.walk(out):
            for name in files:
                full = os.path.join(root, name)
                z.write(full, os.path.join("TempRGB", os.path.relpath(full, out)))
    log("Klaar: " + os.path.join(out, "TempRGB.exe"))


if __name__ == "__main__":
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "pyinstaller",
                           "-r", os.path.join(HERE, "requirements.txt")])
    fetch_tools()
    pyinstaller(make_icon())
    assemble()
