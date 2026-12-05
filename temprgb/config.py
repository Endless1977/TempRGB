"""Instellingen laden/opslaan (config.json naast het programma)."""
import copy
import json
import os
import sys

APP_NAME = "TempRGB"

if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
TOOLS_DIR = os.path.join(BASE_DIR, "tools")

DEFAULTS = {
    "overlay": {
        "enabled": True,
        "corner": "linksboven",          # linksboven / rechtsboven / linksonder / rechtsonder
        "offset_x": 12,
        "offset_y": 12,
        "screen": 0,
        "font_family": "Consolas",
        "font_size": 11,
        "text_color": "#E6F1FF",
        "label_color": "#7FB4FF",
        "bg_color": "#000000",
        "bg_opacity": 55,                # 0-100 %
        "update_ms": 500,
        "show_fps": True,
        "show_frametime": True,
        "show_1pct_low": False,
        "show_app_name": False,
        "warn_temp": 75,                 # oranje vanaf
        "crit_temp": 85,                 # rood vanaf
        "hotkey": "Ctrl+Shift+F10",
        "sensors": [],                   # [{"id": ..., "label": ...}] in volgorde
    },
    "rgb": {
        "auto_connect": True,
        "host": "127.0.0.1",
        "port": 6742,
        "sync_all": False,
        "fps": 20,
        "devices": {},
        "hold_static": True,                  # egale kleur ook na afsluiten in de hardware laten staan
        "msi_override": {"enabled": False},   # eigen MSI-GPU-ledbesturing (cross-flash)                   # naam -> {"effect","color","color2","speed","brightness","hw_mode","sensor","t_min","t_max"}
    },
    "manuals": {"auto": True, "models": {}},
    "fans": {
        "channels": {},                  # control-id -> {"mode","fixed","sensor","points","hysteresis","step"}
        "advanced_unlocked": False,
        "no_safety": False,
    },
    "paths": {
        "lhm_exe": "",
        "openrgb_exe": "",
        "presentmon_exe": "",
        "start_tools": True,             # OpenRGB / LHM zelf opstarten als ze niet draaien
    },
}


def _merge(dst, src):
    for k, v in src.items():
        if isinstance(v, dict) and isinstance(dst.get(k), dict):
            _merge(dst[k], v)
        else:
            dst[k] = v
    return dst


def load():
    cfg = copy.deepcopy(DEFAULTS)
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            _merge(cfg, json.load(f))
    except FileNotFoundError:
        pass
    except Exception as e:  # kapotte config: niet crashen, standaard gebruiken
        print("config.json kon niet gelezen worden:", e)
    return cfg


def save(cfg):
    tmp = CONFIG_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
    os.replace(tmp, CONFIG_PATH)
