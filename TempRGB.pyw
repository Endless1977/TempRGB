"""Start TempRGB (dubbelklik; vraagt om administratorrechten voor sensoren, FPS en RAM-RGB).

Alle meldingen en fouten gaan naar temprgb.log naast dit bestand.
"""
import datetime
import faulthandler
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
# als .exe (PyInstaller) staat het log naast TempRGB.exe
LOG_DIR = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else HERE
LOG_PATH = os.path.join(LOG_DIR, "temprgb.log")


class _Tee:
    """Schrijft naar het logbestand en (als die er is) ook naar de console."""

    def __init__(self, f, console):
        self.f, self.console = f, console

    def write(self, s):
        self.f.write(s)
        if self.console:
            try:
                self.console.write(s)
            except Exception:
                pass

    def flush(self):
        self.f.flush()
        if self.console:
            try:
                self.console.flush()
            except Exception:
                pass


def _open_log():
    try:  # log niet eindeloos laten groeien
        if os.path.getsize(LOG_PATH) > 1_000_000:
            os.replace(LOG_PATH, LOG_PATH + ".old")
    except OSError:
        pass
    f = open(LOG_PATH, "a", encoding="utf-8", buffering=1)
    sys.stdout = _Tee(f, sys.__stdout__)
    sys.stderr = _Tee(f, sys.__stderr__)
    faulthandler.enable(f)  # ook harde crashes (bv. in Qt) komen in het log
    print(f"\n===== {datetime.datetime.now():%Y-%m-%d %H:%M:%S}  start  pid={os.getpid()}  "
          f"python={sys.version.split()[0]}  exe={sys.executable}  args={sys.argv[1:]}")
    return f


def _error_box(text):
    if os.name == "nt":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, "TempRGB - fout", 0x10)


if __name__ == "__main__":
    _open_log()
    try:
        from temprgb.app import main
        main()
    except SystemExit:
        raise
    except BaseException:
        tb = traceback.format_exc()
        print(tb)
        if "DLL load failed" in tb and "Qt" in tb:
            _error_box("Qt (PySide6) kan niet laden: er ontbreekt een Windows-onderdeel.\n\n"
                       "Draai install.bat opnieuw; die installeert de Visual C++ runtime en zet\n"
                       "PySide6 opnieuw neer.\n\n" + tb[-600:])
        else:
            _error_box("TempRGB kon niet starten:\n\n" + tb[-1500:] + f"\n\nZie ook {LOG_PATH}")
        if "--debug" in sys.argv:
            input("Druk op Enter om te sluiten...")
        sys.exit(1)
