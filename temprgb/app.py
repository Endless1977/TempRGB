"""TempRGB - RGB-besturing + temperatuur/FPS-overlay voor Windows."""
import os
import subprocess
import sys
import threading
import time

from PySide6.QtCore import Qt, QTimer, QObject, Signal, QSize
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap, QFont, QBrush, QLinearGradient
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QColorDialog, QComboBox, QFormLayout, QGridLayout, QGroupBox,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow,
    QMenu, QMessageBox, QPlainTextEdit, QPushButton, QSlider, QSpinBox, QSystemTrayIcon,
    QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget, QFontComboBox, QSplitter,
    QAbstractItemView, QDoubleSpinBox, QFrame,
)

from . import config, hwscan
from . import theme as T
from .hwcontrol import FanEngine, LhmBackend
from .tuning import GpuTuner
from .tabs import AdvancedTab, FansTab, ManualsTab, TuningTab
from .fps import FpsMonitor
from .overlay import Overlay
from .rgb import DEFAULT_STOPS, EFFECTS, STOP_NAMES, ZONE_EFFECTS, RgbEngine, temp_color
from .sensors import LibSensorReader, auto_select

# ------------------------------------------------------------------ hulpjes


def fmt_value(s):
    if s is None or s.value is None:
        return "—"
    u, v = s.unit, s.value
    if u in ("°C", "C"):
        return f"{v:.0f}°C"
    if u == "MHz":
        return f"{v:.0f} MHz"
    if u == "%":
        return f"{v:.0f}%"
    if u == "W":
        return f"{v:.0f} W"
    if u == "RPM":
        return f"{v:.0f} rpm"
    if u in ("GB", "MB"):
        return f"{v:.1f} {u}" if u == "GB" else f"{v:.0f} {u}"
    if u == "V":
        return f"{v:.3f} V"
    return s.text


def make_icon():
    p = os.path.join(config.BASE_DIR, "wapen.png")
    if os.path.isfile(p):
        return QIcon(p)
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    g = QPainter(pm)
    g.setRenderHint(QPainter.Antialiasing)
    grad = QLinearGradient(0, 0, 64, 64)
    for i, c in enumerate(("#FF0040", "#FFB000", "#30FF60", "#00B0FF", "#A040FF")):
        grad.setColorAt(i / 4, QColor(c))
    g.setBrush(QBrush(grad))
    g.setPen(Qt.NoPen)
    g.drawRoundedRect(4, 4, 56, 56, 14, 14)
    g.setPen(QColor("white"))
    f = QFont("Segoe UI", 20)
    f.setBold(True)
    g.setFont(f)
    g.drawText(pm.rect(), Qt.AlignCenter, "T")
    g.end()
    return QIcon(pm)


VK = {**{f"F{i}": 0x6F + i for i in range(1, 13)},
      **{chr(c): c for c in range(ord("A"), ord("Z") + 1)},
      **{str(i): 0x30 + i for i in range(10)}}
MODS = {"CTRL": 0x11, "SHIFT": 0x10, "ALT": 0x12}


def parse_hotkey(text):
    keys = [k.strip().upper() for k in text.split("+") if k.strip()]
    codes = []
    for k in keys:
        if k in MODS:
            codes.append(MODS[k])
        elif k in VK:
            codes.append(VK[k])
        else:
            return []
    return codes


def set_autostart(enable):
    """Taakplanner: bij aanmelden starten met hoogste rechten (geen UAC-vraag)."""
    if os.name != "nt":
        return False, "alleen op Windows"
    if enable:
        if getattr(sys, "frozen", False):
            cmd = f'"{sys.executable}" --tray'
        else:
            exe = sys.executable.replace("python.exe", "pythonw.exe")
            cmd = f'"{exe}" "{os.path.join(config.BASE_DIR, "TempRGB.pyw")}" --tray'
        r = subprocess.run(["schtasks", "/Create", "/TN", "TempRGB", "/TR", cmd, "/SC", "ONLOGON",
                            "/RL", "HIGHEST", "/F"], capture_output=True, text=True,
                           creationflags=hwscan.NOWIN)
    else:
        r = subprocess.run(["schtasks", "/Delete", "/TN", "TempRGB", "/F"], capture_output=True,
                           text=True, creationflags=hwscan.NOWIN)
    return r.returncode == 0, (r.stdout + r.stderr).strip()


def autostart_enabled():
    if os.name != "nt":
        return False
    r = subprocess.run(["schtasks", "/Query", "/TN", "TempRGB"], capture_output=True, text=True,
                       creationflags=hwscan.NOWIN)
    return r.returncode == 0


class ColorButton(QPushButton):
    changed = Signal(str)

    def __init__(self, color="#FFFFFF"):
        super().__init__()
        self.setFixedWidth(90)
        self.set_color(color)
        self.clicked.connect(self._pick)

    def set_color(self, c):
        self.color = c
        self.setStyleSheet(f"QPushButton {{ background:{c}; border:1px solid #3A6AA8; border-radius:3px;"
                           f" min-height:26px; padding:0; }} QPushButton:hover {{ border:1px solid #8FD3FF; }}")

    def _pick(self):
        c = QColorDialog.getColor(QColor(self.color), self, "Kies kleur")
        if c.isValid():
            self.set_color(c.name())
            self.changed.emit(c.name())


# ------------------------------------------------------------------ scan in achtergrond

class ScanWorker(QObject):
    log = Signal(str)
    done = Signal(dict)

    def __init__(self, cfg, install=False, start_tools=True, hw=None):
        super().__init__()
        self.cfg, self.install, self.start_tools, self.hw = cfg, install, start_tools, hw

    def run(self):
        res = {}
        try:
            self.log.emit("Hardware uitlezen…")
            hw = hwscan.scan_hardware()
            res["hw"] = hw
            b = hw["board"]
            self.log.emit(f"  Moederbord: {b.get('maker')} {b.get('model')} (BIOS {b.get('bios')})")
            for c in hw["cpu"]:
                self.log.emit(f"  CPU: {c['name']}")
            for g in hw["gpu"]:
                self.log.emit(f"  GPU: {g['name']}  merk: {g['brand']}  driver {g['driver']}")
            for r in hw["ram"]:
                rgb = hwscan.ram_rgb_guess(r["part"])
                self.log.emit(f"  RAM {r['slot']}: {r['maker']} {r['part']} {r['gb']}GB"
                              + (f"  → {rgb}" if rgb else ""))
            self.log.emit(f"  Administrator: {'ja' if hw['admin'] else 'NEE (sensoren/FPS/RAM-RGB werken dan niet)'}")
            note = hwscan.ram_speed_note(hw["ram"])
            if note:
                self.log.emit("  ℹ " + note)
            conf = hwscan.conflicts(hw["processes"])
            res["conflicts"] = conf
            for c in conf:
                self.log.emit(f"  ⚠ draait: {c} — kan met de RGB-aansturing vechten")

            self.log.emit("Onderdelen controleren…")
            tools = hwscan.find_all_tools(self.cfg["paths"])
            pawn = hwscan.pawnio_installed()
            if self.install:
                if not pawn:
                    bundled = os.path.join(config.TOOLS_DIR, "PawnIO_setup.exe")
                    try:
                        pawn = (hwscan.install_pawnio(bundled, self.log.emit) if os.path.isfile(bundled)
                                else hwscan.download_pawnio(self.log.emit))
                    except Exception as e:
                        self.log.emit(f"  PawnIO mislukt: {e}")
                for kind, fn, nice in (("lhm", hwscan.download_lhm, "Sensorbibliotheek"),
                                       ("openrgb", hwscan.download_openrgb, "RGB-module (OpenRGB)"),
                                       ("presentmon", hwscan.download_presentmon, "FPS-module (PresentMon)")):
                    if not tools[kind]:
                        try:
                            fn(self.log.emit)
                        except Exception as e:
                            self.log.emit(f"  {nice} download mislukt: {e}")
                tools = hwscan.find_all_tools(self.cfg["paths"])
            from .hwcontrol import lhm_dir
            self.log.emit(f"  Driver (PawnIO): {'OK' if pawn else 'ONTBREEKT – klik op Ontbrekende onderdelen installeren'}")
            self.log.emit(f"  Sensoren: {'ingebouwd' if lhm_dir() else 'bibliotheek ontbreekt'}")
            self.log.emit(f"  RGB: {'ingebouwd' if tools['openrgb'] else 'module ontbreekt'}")
            self.log.emit(f"  FPS: {'ingebouwd' if tools['presentmon'] else 'module ontbreekt'}")
            res["tools"] = tools
            res["pawnio"] = pawn
            if tools["openrgb"] and hwscan.start_openrgb(tools["openrgb"]):
                self.log.emit("  RGB-module gestart op de achtergrond (eerste keer zoekt hij ~10 s)")
            if self.hw is not None:
                if not self.hw.ok and lhm_dir() and not self.hw.is_alive():
                    self.log.emit("  sensoren worden na een herstart van TempRGB geladen")
                else:
                    self.hw.ready.wait(20)
                    self.log.emit(f"  sensoren: {len(self.hw.sensors)} gevonden" if self.hw.ok
                                  else f"  sensoren: {self.hw.status}")
            res["ok"] = True
        except Exception as e:
            self.log.emit(f"FOUT: {e}")
            res["ok"] = False
        self.done.emit(res)


# ------------------------------------------------------------------ hoofdvenster

class MainWindow(QMainWindow):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.cfg = app.cfg
        self.setWindowTitle("TempRGB — RGB & overlay")
        self.setWindowIcon(app.icon)
        avail = QApplication.primaryScreen().availableGeometry()
        self.resize(min(1500, avail.width() - 40), min(1000, avail.height() - 60))
        root = T.GlowRoot()
        rv = QVBoxLayout(root)
        rv.setContentsMargins(14, 12, 14, 6)
        tabs = QTabWidget()
        tabs.setIconSize(QSize(26, 26))
        tabs.addTab(self._build_scan_tab(), T.icon("home"), "HW-Scan")
        tabs.addTab(self._build_overlay_tab(), T.icon("chart"), "Overlay")
        tabs.addTab(self._build_rgb_tab(), T.icon("rainbow"), "RGB")
        self.fans_tab = FansTab(app)
        tabs.addTab(self.fans_tab, T.icon("fan"), "Ventilatoren")
        self.tuning_tab = TuningTab(app)
        tabs.addTab(self.tuning_tab, T.icon("flame"), "Overklokken")
        self.manuals_tab = ManualsTab(app)
        tabs.addTab(self.manuals_tab, T.icon("info"), "Handleidingen")
        self.adv_tab = AdvancedTab(app)
        tabs.addTab(self.adv_tab, T.icon("chip_hw", "#FF6B5A"), "Geavanceerd")
        corner = QWidget()
        ch = QHBoxLayout(corner)
        ch.setContentsMargins(0, 0, 4, 4)
        ch.addWidget(T.Stripes(T.ACCENT, 5, 150, 40))
        gear = QPushButton()
        gear.setObjectName("gear")
        gear.setIcon(T.icon("gear"))
        gear.setIconSize(QSize(34, 34))
        gear.setMenu(self._gear_menu())
        gear.setStyleSheet("QPushButton::menu-indicator { image: none; width: 0; }")
        ch.addWidget(gear)
        tabs.setCornerWidget(corner, Qt.TopRightCorner)
        self.tabs = tabs
        rv.addWidget(tabs)
        root.set_tabs(tabs)
        self.setCentralWidget(root)
        sb = self.statusBar()
        sb.setSizeGripEnabled(False)
        self.st_sens = T.StatusItem("signal")
        self.st_rgb = T.StatusItem("fan")
        self.st_fps = T.StatusItem("screen")
        self.st_adm = T.StatusItem("gear")
        sbw = QWidget()
        sbl = QHBoxLayout(sbw)
        sbl.setContentsMargins(6, 2, 6, 2)
        for i, it in enumerate((self.st_sens, self.st_rgb, self.st_fps, self.st_adm)):
            if i:
                sbl.addWidget(T.vsep())
            sbl.addWidget(it)
        sbl.addStretch(1)
        sbl.addWidget(T.Stripes(T.ORANGE, 3, 90, 26))
        sb.addPermanentWidget(sbw, 1)
        self._sensor_ids = set()
        self._admin = hwscan.is_admin()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(1000)

    def _gear_menu(self):
        m = QMenu(self)
        a1 = QAction("Overlay tonen", m, checkable=True)
        a1.setChecked(self.cfg["overlay"]["enabled"])
        a1.toggled.connect(lambda b: self.app.set_overlay_visible(b))
        a2 = QAction("RGB-module automatisch starten", m, checkable=True)
        a2.setChecked(self.cfg["paths"].get("start_tools", True))
        a2.toggled.connect(lambda b: self.chk_start_tools.setChecked(b))
        a3 = QAction("Starten bij aanmelden", m, checkable=True)
        a3.setChecked(autostart_enabled())
        a3.toggled.connect(lambda b: self.chk_autostart.setChecked(b))
        a4 = QAction("Afsluiten", m)
        a4.triggered.connect(lambda: self.app.quit())
        m.aboutToShow.connect(lambda: (a1.setChecked(self.cfg["overlay"]["enabled"]),
                                       a2.setChecked(self.chk_start_tools.isChecked()),
                                       a3.setChecked(self.chk_autostart.isChecked())))
        for a in (a1, a2, a3):
            m.addAction(a)
        m.addSeparator()
        m.addAction(a4)
        return m

    # ================= HW-scan =================
    def _build_scan_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        row = QHBoxLayout()
        v.setContentsMargins(6, 14, 6, 6)
        b1 = QPushButton("Scan && koppel automatisch")
        b1.setIcon(T.icon("refresh"))
        b1.setIconSize(QSize(22, 22))
        b1.setMinimumHeight(42)
        T.glow(b1, radius=22, strength=120, corner=7)
        b1.clicked.connect(lambda: self.app.run_scan(install=False, relink=True))
        b2 = QPushButton("Ontbrekende onderdelen installeren")
        b2.setIcon(T.icon("link"))
        b2.setMinimumHeight(42)
        T.glow(b2, radius=22, strength=120, corner=7)
        b2.clicked.connect(self._ask_install)
        b3 = QPushButton("Alleen sensoren opnieuw koppelen")
        b3.setIcon(T.icon("thermo_hot"))
        b3.setMinimumHeight(42)
        T.glow(b3, radius=22, strength=120, corner=7)
        b3.clicked.connect(lambda: self.app.auto_link_sensors(force=True))
        row.addWidget(b1)
        row.addWidget(b2)
        row.addWidget(b3)
        row.addStretch()
        v.addLayout(row)
        self.chk_start_tools = QCheckBox("RGB-module automatisch op de achtergrond starten")
        self.chk_start_tools.setChecked(self.cfg["paths"].get("start_tools", True))
        self.chk_start_tools.toggled.connect(lambda b: self._set(self.cfg["paths"], "start_tools", b))
        v.addWidget(self.chk_start_tools)
        self.chk_autostart = QCheckBox("TempRGB starten bij aanmelden (met adminrechten, via Taakplanner)")
        self.chk_autostart.setChecked(autostart_enabled())
        self.chk_autostart.toggled.connect(self._toggle_autostart)
        v.addWidget(self.chk_autostart)
        self.links = QTreeWidget()
        T.glow(self.links, radius=30, strength=130, corner=10)
        self.links.setHeaderLabels(["Onderdeel", "Gevonden", "Koppeling / status"])
        self.links.header().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.links.setMinimumHeight(170)
        v.addWidget(self.links)
        self.log = QPlainTextEdit()
        T.glow(self.log, radius=30, strength=130, corner=10)
        self.log.setReadOnly(True)
        self.log.setFont(QFont("Consolas", 9))
        v.addWidget(self.log, 1)
        return w

    def _ask_install(self):
        r = QMessageBox.question(
            self, "Onderdelen installeren",
            "TempRGB haalt de ontbrekende onderdelen op en zet ze in de map tools\\:\n\n"
            "• PawnIO-driver (ondertekend, open source) – nodig voor sensoren, fans en RAM-RGB\n"
            "• Sensorbibliotheek (LibreHardwareMonitorLib, MPL-2.0)\n"
            "• RGB-module (OpenRGB, GPL-2.0) – draait onzichtbaar op de achtergrond\n"
            "• FPS-module (Intel PresentMon, MIT)\n\n"
            "Hiermee ga je akkoord met de licenties van deze onderdelen. Doorgaan?")
        if r == QMessageBox.Yes:
            self.app.run_scan(install=True, relink=True)

    def _toggle_autostart(self, on):
        ok, msg = set_autostart(on)
        if not ok:
            QMessageBox.warning(self, "Autostart", f"Lukt niet (start TempRGB als administrator):\n{msg}")

    def add_log(self, text):
        self.log.appendPlainText(text)
        print("[scan] " + text)

    def show_links(self, res):
        self.links.clear()
        hw = res.get("hw") or {}
        tools = res.get("tools") or {}
        rgb_names = {d.type: d.name for d in self.app.rgb.devices}
        for cat, desc, typ in hwscan.expectations(hw) if hw else []:
            found = rgb_names.get(typ)
            status = f"✔ OpenRGB: {found}" if found else (
                "OpenRGB nog niet verbonden" if not self.app.rgb.connected else "✖ niet gevonden in OpenRGB")
            QTreeWidgetItem(self.links, [cat, desc, status])
        for name, what, modes, direct in hwscan.match_rgb_devices(hw, self.app.rgb.devices) if hw else []:
            if not any(name == rgb_names.get(t) for t in ("MOTHERBOARD", "GPU", "DRAM")):
                QTreeWidgetItem(self.links, ["RGB extra", name, what])
        n_sel = len(self.cfg["overlay"]["sensors"])
        QTreeWidgetItem(self.links, ["Sensoren", "ingebouwd" if self.app.hw.ok else "bibliotheek ontbreekt",
                                     f"{n_sel} sensoren in de overlay" if self.app.sensors.ok
                                     else "geen data: " + self.app.sensors.error[:60]])
        QTreeWidgetItem(self.links, ["Driver", "PawnIO", "OK" if res.get("pawnio") else
                                     "ontbreekt: klik op 'Ontbrekende onderdelen installeren'"])
        QTreeWidgetItem(self.links, ["FPS", "ingebouwd" if tools.get("presentmon") else "module ontbreekt",
                                     self.app.fps.status if self.app.fps else "—"])
        for c in res.get("conflicts", []):
            QTreeWidgetItem(self.links, ["⚠ Conflict", c,
                                         "sluit/stop deze RGB-software, anders overschrijft hij de kleuren"])

    # ================= Overlay =================
    def _build_overlay_tab(self):
        oc = self.cfg["overlay"]
        w = QWidget()
        h = QHBoxLayout(w)
        split = QSplitter()
        h.addWidget(split)

        left = QWidget()
        lv = QVBoxLayout(left)
        top = QHBoxLayout()
        self.chk_overlay = QCheckBox("Overlay tonen")
        self.chk_overlay.setChecked(oc["enabled"])
        self.chk_overlay.toggled.connect(self.app.set_overlay_visible)
        top.addWidget(self.chk_overlay)
        top.addWidget(QLabel(f"   sneltoets: {oc['hotkey']}"))
        top.addStretch()
        lv.addLayout(top)
        fpsbox = QHBoxLayout()
        for key, text in (("show_fps", "FPS"), ("show_frametime", "Frametijd"),
                          ("show_1pct_low", "1% low"), ("show_app_name", "Naam spel")):
            cb = QCheckBox(text)
            cb.setChecked(oc.get(key, False))
            cb.toggled.connect(lambda b, k=key: self._set(oc, k, b))
            fpsbox.addWidget(cb)
        fpsbox.addStretch()
        lv.addLayout(fpsbox)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Zoek sensor… (bv. hot spot, junction, core, fan)")
        self.filter.textChanged.connect(self._apply_filter)
        lv.addWidget(self.filter)
        self.tree = QTreeWidget()
        T.glow(self.tree, radius=30, strength=130, corner=10)
        self.tree.setHeaderLabels(["Sensor (vinkje = in overlay)", "Waarde", "Label in overlay"])
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.itemChanged.connect(self._tree_changed)
        lv.addWidget(self.tree, 1)
        split.addWidget(left)

        right = QWidget()
        rv = QVBoxLayout(right)
        orderbox = QGroupBox("Volgorde in overlay")
        T.glow(orderbox, radius=30, strength=130, corner=10)
        ov = QVBoxLayout(orderbox)
        self.order = QListWidget()
        self.order.setDragDropMode(QAbstractItemView.InternalMove)
        self.order.model().rowsMoved.connect(self._order_moved)
        ov.addWidget(self.order)
        rv.addWidget(orderbox, 1)

        look = QGroupBox("Uiterlijk")
        T.glow(look, radius=30, strength=130, corner=10)
        f = QFormLayout(look)
        corner = QComboBox()
        corner.addItems(["linksboven", "rechtsboven", "linksonder", "rechtsonder"])
        corner.setCurrentText(oc["corner"])
        corner.currentTextChanged.connect(lambda t: self._set(oc, "corner", t, True))
        f.addRow("Hoek", corner)
        scr = QSpinBox()
        scr.setRange(0, max(0, len(QApplication.screens()) - 1))
        scr.setValue(oc.get("screen", 0))
        scr.valueChanged.connect(lambda x: self._set(oc, "screen", x, True))
        f.addRow("Scherm", scr)
        for key, text, lo, hi in (("offset_x", "Afstand X", 0, 4000), ("offset_y", "Afstand Y", 0, 4000),
                                  ("font_size", "Lettergrootte", 6, 40), ("bg_opacity", "Achtergrond %", 0, 100),
                                  ("update_ms", "Verversen (ms)", 100, 5000),
                                  ("warn_temp", "Oranje vanaf °C", 30, 120), ("crit_temp", "Rood vanaf °C", 30, 120)):
            sp = QSpinBox()
            sp.setRange(lo, hi)
            sp.setValue(int(oc[key]))
            sp.valueChanged.connect(lambda x, k=key: self._set(oc, k, x, True))
            f.addRow(text, sp)
        font = QFontComboBox()
        font.setCurrentFont(QFont(oc["font_family"]))
        font.currentFontChanged.connect(lambda q: self._set(oc, "font_family", q.family(), True))
        f.addRow("Lettertype", font)
        for key, text in (("label_color", "Kleur labels"), ("text_color", "Kleur waarden"),
                          ("bg_color", "Achtergrondkleur")):
            cb = ColorButton(oc[key])
            cb.changed.connect(lambda c, k=key: self._set(oc, k, c, True))
            f.addRow(text, cb)
        rv.addWidget(look)
        split.addWidget(right)
        split.setSizes([620, 340])
        self._rebuild_order()
        return w

    def _set(self, d, k, v, overlay=False):
        d[k] = v
        self.app.save_later()
        if overlay and self.app.overlay:
            self.app.overlay.apply_settings()

    def rebuild_tree(self):
        sensors = self.app.sensors.sensors
        self._sensor_ids = set(sensors)
        sel = {s["id"]: s["label"] for s in self.cfg["overlay"]["sensors"]}
        self.tree.blockSignals(True)
        self.tree.clear()
        self._items = {}
        hw_nodes, grp_nodes = {}, {}
        for s in sorted(sensors.values(), key=lambda s: (s.hardware, s.group, s.id)):
            hn = hw_nodes.get(s.hardware)
            if hn is None:
                hn = hw_nodes[s.hardware] = QTreeWidgetItem(self.tree, [s.hardware or "?"])
                hn.setFirstColumnSpanned(True)
                f = hn.font(0)
                f.setBold(True)
                hn.setFont(0, f)
            gk = (s.hardware, s.group)
            gn = grp_nodes.get(gk)
            if gn is None:
                gn = grp_nodes[gk] = QTreeWidgetItem(hn, [s.group])
            it = QTreeWidgetItem(gn, [s.name, s.text, sel.get(s.id, s.label)])
            it.setData(0, Qt.UserRole, s.id)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsEditable)
            it.setCheckState(0, Qt.Checked if s.id in sel else Qt.Unchecked)
            self._items[s.id] = it
            if s.id in sel:
                hn.setExpanded(True)
                gn.setExpanded(True)
        self.tree.blockSignals(False)
        self._apply_filter(self.filter.text())

    def _apply_filter(self, text):
        t = text.lower().strip()
        for i in range(self.tree.topLevelItemCount()):
            hn = self.tree.topLevelItem(i)
            any_hw = False
            for j in range(hn.childCount()):
                gn = hn.child(j)
                any_g = False
                for k in range(gn.childCount()):
                    it = gn.child(k)
                    vis = not t or t in it.text(0).lower() or t in gn.text(0).lower() or t in hn.text(0).lower()
                    it.setHidden(not vis)
                    any_g |= vis
                gn.setHidden(not any_g)
                if t and any_g:
                    gn.setExpanded(True)
                any_hw |= any_g
            hn.setHidden(not any_hw)
            if t and any_hw:
                hn.setExpanded(True)

    def _tree_changed(self, it, col):
        sid = it.data(0, Qt.UserRole)
        if not sid:
            return
        lst = self.cfg["overlay"]["sensors"]
        entry = next((e for e in lst if e["id"] == sid), None)
        if it.checkState(0) == Qt.Checked:
            if entry is None:
                lst.append({"id": sid, "label": it.text(2)})
            else:
                entry["label"] = it.text(2)
        elif entry is not None:
            lst.remove(entry)
        self._rebuild_order()
        self.app.save_later()

    def _rebuild_order(self):
        self.order.clear()
        for e in self.cfg["overlay"]["sensors"]:
            it = QListWidgetItem(e["label"])
            it.setData(Qt.UserRole, e["id"])
            self.order.addItem(it)

    def _order_moved(self, *a):
        by_id = {e["id"]: e for e in self.cfg["overlay"]["sensors"]}
        new = []
        for i in range(self.order.count()):
            sid = self.order.item(i).data(Qt.UserRole)
            if sid in by_id:
                new.append(by_id[sid])
        self.cfg["overlay"]["sensors"] = new
        self.app.save_later()

    def update_values(self):
        for sid, it in getattr(self, "_items", {}).items():
            s = self.app.sensors.sensors.get(sid)
            if s:
                txt = s.text
                if it.text(1) != txt:
                    self.tree.blockSignals(True)
                    it.setText(1, txt)
                    self.tree.blockSignals(False)

    # ================= RGB =================
    def _build_rgb_tab(self):
        rc = self.cfg["rgb"]
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(6, 14, 6, 6)
        v.setSpacing(10)
        top = QHBoxLayout()
        pill = QFrame()
        pill.setObjectName("pill")
        T.glow(pill, T.ORANGE, radius=20, strength=90, corner=14)
        pl = QHBoxLayout(pill)
        pl.setContentsMargins(14, 6, 28, 6)
        pl.setSpacing(12)
        self.rgb_status = QLabel()
        f = self.rgb_status.font()
        f.setPointSizeF(11.5)
        self.rgb_status.setFont(f)
        link_ic = QLabel()
        link_ic.setPixmap(T.icon("link", T.ORANGE).pixmap(QSize(30, 30)))
        pl.addWidget(link_ic)
        pl.addWidget(self.rgb_status)
        top.addWidget(pill)
        top.addStretch(1)
        for text, ic, fn in (("Verbinden met OpenRGB", "link", self.app.rgb.request_connect),
                             ("Apparaten verversen", "refresh",
                              lambda: (self.app.rgb.rescan(), self.rebuild_devices())),
                             ("Opnieuw toepassen", "refresh", self.app.rgb.apply_now),
                             ("Zones testen", "leds", self._zone_tester)):
            b = QPushButton(text)
            b.setIcon(T.icon(ic))
            b.setIconSize(QSize(22, 22))
            b.setMinimumHeight(42)
            b.clicked.connect(fn)
            T.glow(b, radius=22, strength=120, corner=7)
            top.addWidget(b)
        v.addLayout(top)
        self.chk_sync = QCheckBox("Alles synchroon (één instelling voor alle apparaten)")
        self.chk_sync.setChecked(rc.get("sync_all", False))
        self.chk_sync.toggled.connect(self._sync_toggled)
        srow = QHBoxLayout()
        srow.addWidget(self.chk_sync)
        srow.addSpacing(24)
        self.chk_hold = QCheckBox("Egale kleur blijft staan na afsluiten (opslaan in het apparaat)")
        self.chk_hold.setToolTip("Bij effect 'Statisch' zet TempRGB bij het afsluiten de kleur in de eigen\n"
                                 "Static-modus van het apparaat en slaat die daar op. Zo blijft de verlichting\n"
                                 "zoals ingesteld, ook als TempRGB niet draait of na een herstart.")
        self.chk_hold.setChecked(rc.get("hold_static", True))
        self.chk_hold.toggled.connect(lambda on: (rc.__setitem__("hold_static", on), self.app.save_later()))
        srow.addWidget(self.chk_hold)
        b_hold = QPushButton("Nu vastzetten")
        b_hold.setIcon(T.icon("check"))
        b_hold.setToolTip("Sla de egale kleuren nu al op in de apparaten")
        b_hold.clicked.connect(self._hold_now)
        srow.addWidget(b_hold)
        srow.addStretch(1)
        v.addLayout(srow)

        split = QSplitter()
        left = QFrame()
        left.setObjectName("panel")
        ll = QVBoxLayout(left)
        ll.setContentsMargins(6, 6, 6, 6)
        self.dev_tree = QTreeWidget()
        self.dev_tree.setStyleSheet("QTreeWidget { border: none; background: transparent; }")
        self.dev_tree.setHeaderLabels(["Apparaat / zone (fans per leds)", "", "Effect"])
        self.dev_tree.setIconSize(QSize(24, 24))
        self.dev_tree.setIndentation(18)
        self.dev_tree.currentItemChanged.connect(self._dev_selected)
        hdr = self.dev_tree.header()
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.Fixed)
        hdr.setSectionResizeMode(2, QHeaderView.Fixed)
        hdr.setStretchLastSection(False)
        self.dev_tree.setColumnWidth(1, 50)
        self.dev_tree.setColumnWidth(2, 190)
        ll.addWidget(self.dev_tree)
        left.setMinimumWidth(470)
        T.glow(left, radius=40, strength=190)
        split.addWidget(left)

        right = QFrame()
        right.setObjectName("panel")
        T.glow(right, radius=40, strength=190)
        ev = QVBoxLayout(right)
        ev.setContentsMargins(12, 12, 12, 12)
        ev.setSpacing(10)
        th = QHBoxLayout()
        self.e_title_icon = QLabel()
        self.e_title_icon.setPixmap(T.icon("rainbow").pixmap(QSize(40, 40)))
        self.e_title = QLabel()
        self.e_title.setObjectName("title")
        T.text_glow(self.e_title)
        self.e_dot = QLabel()
        th.addWidget(self.e_title_icon)
        th.addWidget(self.e_title, 1)
        th.addWidget(self.e_dot)
        ev.addLayout(th)

        sec1 = T.Section("Effect", "sparkle")
        g = QFormLayout(sec1.body)
        g.setContentsMargins(16, 10, 16, 12)
        g.setHorizontalSpacing(30)
        g.setVerticalSpacing(8)
        self.e_effect = QComboBox()
        self.e_effect.setIconSize(QSize(24, 24))
        self.e_effect.setMinimumHeight(36)
        self.e_color = ColorButton()
        self.e_color2 = ColorButton()
        self.e_speed, speed_row, self.e_speed_lbl = self._slider_row(1, 200)
        self.e_bri, bri_row, self.e_bri_lbl = self._slider_row(0, 100)
        self.e_hw = QComboBox()
        self.e_leds = QSpinBox()
        self.e_leds.setRange(0, 300)
        self.e_leds_btn = QPushButton("Toepassen")
        self.e_leds_btn.setIcon(T.icon("check"))
        lr = QHBoxLayout()
        lr.setContentsMargins(0, 0, 0, 0)
        lr.addWidget(self.e_leds, 1)
        lr.addSpacing(20)
        lr.addWidget(self.e_leds_btn, 1)
        self.e_leds_row = QWidget()
        self.e_leds_row.setLayout(lr)
        self.e_leds_label = QLabel("Leds op deze header")
        g.addRow("Effect", self.e_effect)
        g.addRow("Kleur 1", self.e_color)
        g.addRow("Kleur 2", self.e_color2)
        g.addRow("Snelheid", speed_row)
        g.addRow("Helderheid", bri_row)
        g.addRow("Hardware-modus", self.e_hw)
        g.addRow(self.e_leds_label, self.e_leds_row)
        ev.addWidget(sec1)

        sec2 = T.Section("Temperatuur-kleuren (vloeiende overgang tussen de punten)", "thermo_cold")
        tg = QGridLayout(sec2.body)
        tg.setContentsMargins(16, 10, 16, 12)
        tg.setHorizontalSpacing(24)
        tg.setVerticalSpacing(6)
        self.e_sensor = QComboBox()
        tg.addWidget(QLabel("Sensor"), 0, 0)
        tg.addWidget(self.e_sensor, 0, 1, 1, 3)
        self.e_stop_t, self.e_stop_c = [], []
        for i, name in enumerate(STOP_NAMES):
            sp = QSpinBox()
            sp.setRange(0, 120)
            sp.setSuffix(" °C")
            cb = ColorButton()
            cb.setFixedWidth(116)
            tg.addWidget(QLabel(name), i + 1, 0)
            tg.addWidget(sp, i + 1, 1)
            tg.addWidget(cb, i + 1, 2)
            sp.valueChanged.connect(lambda _x: self._edit_stops())
            cb.changed.connect(lambda _c: self._edit_stops())
            self.e_stop_t.append(sp)
            self.e_stop_c.append(cb)
        self.e_smooth = QDoubleSpinBox()
        self.e_smooth.setRange(0.1, 30)
        self.e_smooth.setSingleStep(0.5)
        self.e_smooth.setSuffix(" s")
        tg.addWidget(QLabel("Overgangstijd"), 5, 0)
        tg.addWidget(self.e_smooth, 5, 1)
        tg.setColumnStretch(3, 1)
        self.e_preview = T.GradientBar(temp_color)
        tg.addWidget(self.e_preview, 6, 0, 1, 4)
        self.e_now = QLabel()
        tg.addWidget(self.e_now, 7, 0, 1, 4)
        ev.addWidget(sec2)
        self.e_info = T.InfoBox()
        ev.addWidget(self.e_info)
        ev.addStretch()
        split.addWidget(right)
        split.setSizes([640, 800])
        v.addWidget(split, 1)

        self.e_effect.currentTextChanged.connect(lambda t: self._edit("effect", t))
        self.e_color.changed.connect(lambda c: self._edit("color", c))
        self.e_color2.changed.connect(lambda c: self._edit("color2", c))
        self.e_speed.valueChanged.connect(lambda x: self._edit("speed", x))
        self.e_bri.valueChanged.connect(lambda x: self._edit("brightness", x))
        self.e_hw.currentTextChanged.connect(lambda t: self._edit("hw_mode", t))
        self.e_sensor.currentIndexChanged.connect(
            lambda i: self._edit("sensor", self.e_sensor.itemData(i) or ""))
        self.e_smooth.valueChanged.connect(lambda x: self._edit("smooth", x))
        self.e_leds_btn.clicked.connect(self._resize_zone)
        self._loading = False
        self._dev_sig = None
        return w

    def _slider_row(self, lo, hi):
        sl = QSlider(Qt.Horizontal)
        sl.setRange(lo, hi)
        lbl = QLabel()
        lbl.setObjectName("valueBox")
        lbl.setFixedWidth(70)
        lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        sl.valueChanged.connect(lambda x: lbl.setText(f"{x}%"))
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(sl, 1)
        h.addSpacing(14)
        h.addWidget(lbl)
        return sl, row, lbl

    def _sync_toggled(self, on):
        self.cfg["rgb"]["sync_all"] = on
        self.rebuild_devices()
        self.app.rgb.apply_now()
        self.app.save_later()

    def _dev_signature(self):
        return tuple((d.name, tuple((z[0], z[2]) for z in d.zones)) for d in self.app.rgb.devices) \
            + (self.cfg["rgb"].get("sync_all"), tuple(sorted(self.app.rgb.hidden())))

    def _hold_now(self):
        done = self.app.rgb.hold_static()
        self.app.rgb.apply_now()
        self.statusBar().showMessage(
            ("Vastgezet in: " + ", ".join(done)) if done else
            "Niets vastgezet: alleen apparaten met effect 'Statisch' worden opgeslagen.", 8000)

    def _zone_tester(self):
        from .tabs import ZoneTester
        ZoneTester(self.app, self).exec()
        self.rebuild_devices()

    def rebuild_devices(self):
        cur = self.dev_tree.currentItem().data(0, Qt.UserRole) if self.dev_tree.currentItem() else None
        self.dev_tree.blockSignals(True)
        self.dev_tree.clear()
        if self.cfg["rgb"].get("sync_all"):
            it = QTreeWidgetItem(self.dev_tree, ["Alle apparaten", "", ""])
            it.setIcon(0, T.icon("rainbow"))
            it.setData(0, Qt.UserRole, "__alle__")
        for d in self.app.rgb.devices:
            it = QTreeWidgetItem(self.dev_tree, [f"{d.category}: {d.name}", str(d.n_leds), ""])
            it.setIcon(0, T.icon(T.DEVICE_ICONS.get(d.type, "leds")))
            it.setToolTip(0, f"{d.category}: {d.name}")
            it.setData(0, Qt.UserRole, d.name)
            if not self.cfg["rgb"].get("sync_all"):
                for z in d.zones:
                    if f"{d.name}::{z[0]}" in self.app.rgb.hidden():
                        continue
                    label = z[0] + ("  (ARGB-header)" if z[3] else "")
                    zi = QTreeWidgetItem(it, [label, str(z[2]), ""])
                    zi.setIcon(0, T.icon("leds" if z[3] or z[2] > 1 else "monitor"))
                    zi.setToolTip(0, label)
                    zi.setData(0, Qt.UserRole, f"{d.name}::{z[0]}")
                it.setExpanded(True)
        self._update_tree_effects()
        self.dev_tree.blockSignals(False)
        self._dev_sig = self._dev_signature()
        it = self._find_dev_item(cur) or self.dev_tree.topLevelItem(0)
        if it:
            self.dev_tree.setCurrentItem(it)
            self._dev_selected(it)

    def _find_dev_item(self, key):
        if key is None:
            return None
        stack = [self.dev_tree.topLevelItem(i) for i in range(self.dev_tree.topLevelItemCount())]
        while stack:
            it = stack.pop()
            if it.data(0, Qt.UserRole) == key:
                return it
            stack.extend(it.child(i) for i in range(it.childCount()))
        return None

    def _update_tree_effects(self):
        stack = [self.dev_tree.topLevelItem(i) for i in range(self.dev_tree.topLevelItemCount())]
        while stack:
            it = stack.pop()
            key = it.data(0, Qt.UserRole)
            if key:
                eff = self.app.rgb.dev_cfg(key)["effect"]
                it.setText(2, eff)
                it.setIcon(2, T.icon(T.EFFECT_ICONS.get(eff, "static"), T.ACCENT_LIGHT))
                if "::" in key:
                    it.setIcon(0, T.icon("rainbow") if eff in ("Regenboog", "Regenboog-golf", "Kleurwissel")
                               else T.icon("leds" if it.text(1) not in ("0", "1") else "monitor"))
            stack.extend(it.child(i) for i in range(it.childCount()))

    def _refresh_sensor_combo(self, want):
        self.e_sensor.blockSignals(True)
        self.e_sensor.clear()
        self.e_sensor.addItem("(geen)", "")
        for s in sorted(self.app.sensors.sensors.values(), key=lambda s: (s.hardware, s.name)):
            if s.unit in ("°C", "C"):
                self.e_sensor.addItem(f"{s.hardware}: {s.name}", s.id)
        if want and self.e_sensor.findData(want) < 0:
            self.e_sensor.addItem(f"(niet gevonden) {want}", want)
        self.e_sensor.setCurrentIndex(max(0, self.e_sensor.findData(want)))
        self.e_sensor.blockSignals(False)

    def _current_key(self):
        it = self.dev_tree.currentItem()
        return it.data(0, Qt.UserRole) if it else None

    def _dev_selected(self, item, _prev=None):
        if not item:
            return
        key = item.data(0, Qt.UserRole)
        is_zone = "::" in key
        c = self.app.rgb.dev_cfg(key)
        dname = key.split("::")[0]
        dev = next((d for d in self.app.rgb.devices if d.name == dname), None)
        zone = None
        if dev and is_zone:
            zone = next((z for z in dev.zones if z[0] == key.split("::", 1)[1]), None)
        self._loading = True
        self.e_title.setText(item.text(0))
        self.e_effect.clear()
        for e in (ZONE_EFFECTS if is_zone else EFFECTS):
            self.e_effect.addItem(T.icon(T.EFFECT_ICONS.get(e, "static")), e)
        self.e_effect.setCurrentText(c["effect"])
        self.e_title_icon.setPixmap(item.icon(0).pixmap(QSize(40, 40)) if not is_zone
                                    else T.icon("rainbow").pixmap(QSize(40, 40)))
        self.e_color.set_color(c["color"])
        self.e_color2.set_color(c["color2"])
        self.e_speed.setValue(int(c["speed"]))
        self.e_bri.setValue(int(c["brightness"]))
        self.e_speed_lbl.setText(f"{int(c['speed'])}%")
        self.e_bri_lbl.setText(f"{int(c['brightness'])}%")
        self.e_hw.clear()
        self.e_hw.addItems(dev.mode_names if dev else
                           sorted({m for d in self.app.rgb.devices for m in d.mode_names}))
        self.e_hw.setCurrentText(c["hw_mode"])
        self.e_hw.setEnabled(not is_zone)
        self._refresh_sensor_combo(c["sensor"])
        stops = sorted(c.get("stops") or DEFAULT_STOPS, key=lambda s: s[0])
        for i in range(4):
            t, col = stops[i] if i < len(stops) else DEFAULT_STOPS[i]
            self.e_stop_t[i].setValue(int(t))
            self.e_stop_c[i].set_color(col)
        self.e_smooth.setValue(float(c.get("smooth", 3.0)))
        self.e_leds_row.setVisible(bool(zone and zone[3]))
        self.e_leds_label.setVisible(bool(zone and zone[3]))
        if zone and zone[3]:
            self.e_leds.setRange(zone[4], zone[5])
            self.e_leds.setValue(zone[2])
        self._draw_preview(stops)
        info = []
        if dev:
            info.append(f"Type: {dev.type} · modi: {', '.join(dev.mode_names)}")
            if not dev.has_direct:
                info.append("Geen 'Direct'-modus: per-led effecten worden één (gemiddelde) kleur.")
        if is_zone:
            info.append("'Zoals apparaat' = deze zone volgt de instelling van het hele apparaat. "
                        "Kies een eigen effect om deze fan/strip apart in te stellen.")
            if zone and zone[3] and zone[2] == 0:
                info.append("⚠ Deze ARGB-header staat op 0 leds: vul hierboven het aantal leds van je fan(s) in "
                            "(bv. 8–24 per fan, bij doorgelusde fans opgeteld).")
        self.e_info.setText("\n".join(info))
        self._loading = False

    def _draw_preview(self, stops):
        self.e_preview.set_stops(stops)

    def _edit_stops(self):
        if self._loading:
            return
        stops = [[self.e_stop_t[i].value(), self.e_stop_c[i].color] for i in range(4)]
        self._edit("stops", stops)
        self._draw_preview(stops)

    def _edit(self, key, val):
        if self._loading:
            return
        k = self._current_key()
        if not k:
            return
        self.app.rgb.dev_cfg(k)[key] = val
        if key in ("effect", "hw_mode", "color", "color2", "brightness", "speed"):
            self.app.rgb.apply_now()
            self._update_tree_effects()
        self.app.save_later()

    def _resize_zone(self):
        k = self._current_key()
        if not k or "::" not in k:
            return
        dname, zname = k.split("::", 1)
        if self.app.rgb.resize_zone(dname, zname, self.e_leds.value()):
            self.rebuild_devices()

    def _update_rgb_live(self):
        k = self._current_key()
        if not k:
            return
        c = self.app.rgb.dev_cfg(k)
        if c["effect"] == "Temperatuur":
            s = self.app.sensors.get(c["sensor"])
            sm = self.app.rgb.renderer.state.get(k, {}).get("temp")
            if s and s.value is not None:
                col = QColor(*temp_color(sm if sm is not None else s.value, c["stops"]))
                self.e_now.setText(f"Nu: {s.value:.0f}°C  →  <span style='background:{col.name()}'>"
                                   f"&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;</span>")
            else:
                self.e_now.setText("Nu: geen sensorwaarde")
        else:
            self.e_now.setText("")

    # ================= periodiek =================
    def _tick(self):
        s = self.app.sensors
        if set(s.sensors) != self._sensor_ids and s.sensors:
            self.rebuild_tree()
        elif self.isVisible():
            self.update_values()
        if self._dev_signature() != self._dev_sig:
            self.rebuild_devices()
        if self.isVisible():
            self._update_rgb_live()
        self.rgb_status.setText("OpenRGB: " + self.app.rgb.status)
        self.e_dot.setPixmap(T.status_dot(T.GREEN if self.app.rgb.connected else "#E0453A"))
        fps = self.app.fps.status if self.app.fps else "—"
        self.st_sens.setText(f"Sensoren: {'OK (' + str(len(s.sensors)) + ')' if s.ok else s.error[:50]}")
        self.st_rgb.setText(f"RGB: {self.app.rgb.status}")
        self.st_fps.setText(f"FPS: {fps}")
        self.st_adm.setText(f"admin: {'ja' if self._admin else 'nee'}")

    def closeEvent(self, e):
        # sluiten = naar systeemvak
        if self.app.tray and self.app.tray.isVisible():
            e.ignore()
            self.hide()
        else:
            e.accept()


# ------------------------------------------------------------------ applicatie

class TempRGBApp(QObject):
    _gui_call = Signal(object)

    def call_in_gui(self, fn):
        """Voer fn uit in de GUI-thread (veilig vanuit achtergrondthreads)."""
        self._gui_call.emit(fn)

    def __init__(self, qapp, start_hidden=False):
        super().__init__()
        self._gui_call.connect(lambda fn: fn())
        self.qapp = qapp
        self.cfg = config.load()
        self.icon = make_icon()
        qapp.setWindowIcon(self.icon)
        threading.Thread(target=lambda: hwscan.stop_own_processes("LibreHardwareMonitor"),
                         daemon=True).start()   # programma van oudere TempRGB-versies niet meer nodig
        self.hw = LhmBackend()
        self.hw.start()
        self.sensors = LibSensorReader(self.hw)
        self.msi_dev = None
        self.fps = None
        self._start_fps(hwscan.find_tool("presentmon", self.cfg["paths"].get("presentmon_exe", "")))
        self.rgb = RgbEngine(self.cfg["rgb"], self.sensors.get)
        self.rgb.start()
        self.fans = FanEngine(self.hw, self.cfg["fans"], self.sensors.get)
        self.fans.start()
        self.gpu = GpuTuner()
        print(f"[gpu] {self.gpu.status}")
        from .safety import Safety
        self.safety = Safety(self)
        mo = self.cfg["rgb"].get("msi_override") or {}
        if mo.get("enabled"):
            QTimer.singleShot(1500, lambda: self.enable_msi_gpu(mo.get("gpu", 0), mo.get("label", "")))
        self.overlay = Overlay(self.cfg["overlay"], self.overlay_rows)
        self.win = MainWindow(self)
        self.tray = None
        self._make_tray()
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.timeout.connect(lambda: config.save(self.cfg))
        self._hk = parse_hotkey(self.cfg["overlay"]["hotkey"])
        self._hk_down = False
        self._hk_timer = QTimer(self)
        self._hk_timer.timeout.connect(self._poll_hotkey)
        if os.name == "nt" and self._hk:
            self._hk_timer.start(60)
        if self.cfg["overlay"]["enabled"]:
            self.overlay.show()
        if not start_hidden:
            self.win.show()
        self._linked_once = bool(self.cfg["overlay"]["sensors"])
        self._started = time.monotonic()
        self._rgb_linked = False
        self._wait_link = QTimer(self)
        self._wait_link.timeout.connect(self._first_link)
        self._wait_link.start(1000)
        # eerste keer: meteen een volledige scan
        if not os.path.isfile(config.CONFIG_PATH):
            QTimer.singleShot(300, lambda: self.run_scan(install=False, relink=True))
        elif self.cfg["paths"].get("start_tools", True):
            QTimer.singleShot(300, lambda: self.run_scan(install=False, relink=False, quiet=True))

    def _start_fps(self, exe):
        if self.fps:
            self.fps.stop()
        if exe:
            self.cfg["paths"]["presentmon_exe"] = exe
        self.fps = FpsMonitor(exe)
        self.fps.start()

    def save_later(self):
        self._save_timer.start(600)

    # ---------- scan ----------
    def run_scan(self, install=False, relink=True, quiet=False):
        if getattr(self, "_scanning", False):
            return
        self._scanning = True
        if not quiet:
            self.win.add_log("────────── HW-scan ──────────")
        worker = ScanWorker(self.cfg, install, True, self.hw)
        worker.log.connect(self.win.add_log)
        worker.done.connect(lambda res: self._scan_done(res, relink))
        self._worker = worker
        threading.Thread(target=worker.run, daemon=True).start()

    # ---------- eigen MSI-GPU-ledbesturing ----------
    def enable_msi_gpu(self, idx, label=""):
        """Maakt de eigen MSI-besturing aan en controleert eerst of de chip er echt is.
        Geeft (ok, melding)."""
        from .msi_gpu import MsiGpuDevice
        self.disable_msi_gpu(save=False)
        dev = MsiGpuDevice(idx, label or f"MSI-videokaart (GPU {idx}, eigen besturing)")
        ok = dev.probe()
        print(f"[msi-gpu] {dev.status}")
        if not ok:
            dev.stop()
            return False, dev.status
        self.msi_dev = dev
        self.rgb.extra = [dev]
        self.rgb.hidden_gpu = True
        c = self.rgb.dev_cfg(dev.name)
        if c["effect"] == "Niet aansturen":
            c["effect"] = "Statisch"
        self.cfg["rgb"]["msi_override"] = {"enabled": True, "gpu": idx, "label": dev.name}
        self.rgb.apply_now()
        self.save_later()
        return True, dev.status

    def disable_msi_gpu(self, save=True):
        if self.msi_dev:
            self.msi_dev.stop()
        self.msi_dev = None
        self.rgb.extra = []
        self.rgb.hidden_gpu = False
        if save:
            self.cfg["rgb"]["msi_override"] = {"enabled": False}
            self.save_later()

    def restart_hw_if_needed(self):
        """Na het installeren van de sensorbibliotheek de ingebouwde bron (her)starten."""
        from .hwcontrol import lhm_dir
        if self.hw.ok or self.hw.is_alive() or not lhm_dir():
            return
        self.hw = LhmBackend()
        self.hw.start()
        self.sensors.backend = self.hw
        self.fans.backend = self.hw
        self.win.add_log("Sensorbibliotheek geladen.")

    def _scan_done(self, res, relink):
        self._scanning = False
        self._last_scan = res
        self.restart_hw_if_needed()
        try:
            self.win.manuals_tab.refresh_list()
            if self.cfg.setdefault("manuals", {}).get("auto", True) and res.get("hw"):
                self.win.manuals_tab.download_all(only_new=True)
        except Exception as e:
            print(f"[handleiding] {e}")
        try:
            self.win.tuning_tab.load()
        except Exception as e:
            print(f"[oc] {e}")
        self._last_scan = res
        tools = res.get("tools") or {}
        if tools.get("openrgb"):
            self.cfg["paths"]["openrgb_exe"] = tools["openrgb"]
        if tools.get("lhm"):
            self.cfg["paths"]["lhm_exe"] = tools["lhm"]
        if tools.get("presentmon") and tools["presentmon"] != (self.fps.exe if self.fps else ""):
            self._start_fps(tools["presentmon"])
        elif self.fps and not self.fps.is_alive() and tools.get("presentmon"):
            self._start_fps(tools["presentmon"])
        self.rgb.request_connect()
        if relink:
            self.auto_link_sensors(force=True)
            self._rgb_linked = False
            if not self._wait_link.isActive():
                self._wait_link.start(1000)
            QTimer.singleShot(12000, self.auto_link_rgb)  # OpenRGB heeft tijd nodig om te scannen
            QTimer.singleShot(4000, self.auto_link_rgb)
        self.win.show_links(res)
        QTimer.singleShot(13000, lambda: self.win.show_links(res))
        if res.get("ok") and res.get("pawnio") is False and not getattr(self, "_asked_pawnio", False):
            self._asked_pawnio = True
            r = QMessageBox.question(
                self.win, "Driver nodig",
                "Voor sensoren, fans en geheugen-RGB heeft TempRGB de PawnIO-driver nodig "
                "(ondertekend, open source; dezelfde die LibreHardwareMonitor en OpenRGB gebruiken).\n\n"
                "Nu installeren?")
            if r == QMessageBox.Yes:
                QTimer.singleShot(100, lambda: self.run_scan(install=True, relink=True))
        config.save(self.cfg)

    def _first_link(self):
        """Koppelt zodra de tools klaar zijn (OpenRGB doet er bij de eerste start even over)."""
        if self.sensors.ok and not self._linked_once:
            self.auto_link_sensors(force=True)
        n_dev = len(self.rgb.devices)
        if self.rgb.connected and n_dev and (not self._rgb_linked or n_dev > getattr(self, "_rgb_linked_n", 0)):
            self._rgb_linked = True
            self._rgb_linked_n = n_dev
            self.auto_link_rgb()
        if self._linked_once and self._rgb_linked and time.monotonic() - self._started > 150:
            self._wait_link.stop()

    def auto_link_sensors(self, force=False):
        if not self.sensors.ok:
            if force:
                self.win.add_log("Sensoren koppelen: nog geen data van LibreHardwareMonitor.")
            return
        chosen = auto_select(self.sensors.sensors)
        if chosen and (force or not self.cfg["overlay"]["sensors"]):
            self.cfg["overlay"]["sensors"] = chosen
            self._linked_once = True
            self.win.add_log("Overlay gekoppeld: " + ", ".join(c["label"] for c in chosen))
            self.win.rebuild_tree()
            self.win._rebuild_order()
            self.save_later()

    def auto_link_rgb(self):
        """Moederbord ↔ CPU-temp, videokaart ↔ GPU-temp, geheugen ↔ RAM-temp (of CPU)."""
        if not self.rgb.connected or not self.rgb.devices:
            return
        by_label = {e["label"]: e["id"] for e in auto_select(self.sensors.sensors)} if self.sensors.ok else {}
        cpu = by_label.get("CPU temp", "")
        target = {"MOTHERBOARD": cpu, "GPU": by_label.get("GPU temp", ""),
                  "DRAM": by_label.get("RAM temp", cpu)}
        linked = []
        # lege ARGB-headers (0 leds) een startwaarde geven, anders gaat er niets naartoe
        for d in list(self.rgb.devices):
            for name, _s, cnt, resizable, lo, hi, _z in list(d.zones):
                if resizable and cnt == 0 and f"{d.name}::{name}" not in self.rgb.hidden():
                    size = max(lo, min(hi, 30))
                    if self.rgb.resize_zone(d.name, name, size):
                        linked.append(f"{d.category} '{name}' → {size} leds (pas aan in RGB-tab)")
        for d in self.rgb.devices:
            c = self.rgb.dev_cfg(d.name)
            if c["effect"] != "Niet aansturen" or d.type not in target:
                continue  # niets overschrijven wat je zelf hebt ingesteld
            sid = target[d.type]
            stops = ([[30, "#0050FF"], [40, "#00FF40"], [48, "#FFD000"], [55, "#FF0000"]]
                     if d.type == "DRAM" else [list(x) for x in DEFAULT_STOPS])
            c.update({"effect": "Temperatuur" if sid else "Statisch", "sensor": sid,
                      "color": "#00A0FF", "stops": stops, "smooth": 3.0})
            linked.append(f"{d.category} → {'temperatuur' if sid else 'statisch'}")
        if linked:
            self.win.add_log("RGB gekoppeld: " + "; ".join(linked) + "  (blauw koud → groen → geel → rood heet)")
            self.rgb.apply_now()
            self.win.rebuild_devices()
            self.save_later()
        if getattr(self, "_last_scan", None):
            self.win.show_links(self._last_scan)

    # ---------- overlay ----------
    def overlay_rows(self):
        oc = self.cfg["overlay"]
        rows = []
        warn, crit = oc["warn_temp"], oc["crit_temp"]
        if oc.get("show_fps") or oc.get("show_frametime") or oc.get("show_1pct_low"):
            st = self.fps.stats() if self.fps and self.fps.running else None
            if oc.get("show_app_name") and st and st[3]:
                rows.append(("Spel", st[3][:24], None))
            if oc.get("show_fps"):
                rows.append(("FPS", f"{st[0]:.0f}" if st else "—", "#7CFF7C" if st else None))
            if oc.get("show_frametime"):
                rows.append(("Frametijd", f"{st[1]:.1f} ms" if st else "—", None))
            if oc.get("show_1pct_low"):
                rows.append(("1% low", f"{st[2]:.0f}" if st and st[2] else "—", None))
        for e in oc["sensors"]:
            s = self.sensors.get(e["id"])
            color = None
            if s and s.value is not None and s.unit in ("°C", "C"):
                color = "#FF4040" if s.value >= crit else "#FFB030" if s.value >= warn else None
            rows.append((e["label"], fmt_value(s), color))
        return rows

    def set_overlay_visible(self, on):
        self.cfg["overlay"]["enabled"] = on
        self.overlay.setVisible(on)
        if self.win.chk_overlay.isChecked() != on:
            self.win.chk_overlay.setChecked(on)
        if self._act_overlay.isChecked() != on:
            self._act_overlay.setChecked(on)
        self.save_later()

    def _poll_hotkey(self):
        import ctypes
        ks = ctypes.windll.user32.GetAsyncKeyState
        down = all(ks(k) & 0x8000 for k in self._hk)
        if down and not self._hk_down:
            self.set_overlay_visible(not self.cfg["overlay"]["enabled"])
        self._hk_down = down
        # noodstop: Ctrl+Shift+F12 (werkt ook in een spel op volledig scherm)
        stop = all(ks(k) & 0x8000 for k in (0x11, 0x10, 0x7B))
        if stop and not getattr(self, "_stop_down", False):
            self.safety.emergency("sneltoets Ctrl+Shift+F12")
        self._stop_down = stop

    # ---------- tray ----------
    def _make_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(self.icon)
        self.tray.setToolTip("TempRGB")
        m = QMenu()
        a_show = QAction("Instellingen", m)
        a_show.triggered.connect(lambda: (self.win.showNormal(), self.win.activateWindow()))
        self._act_overlay = QAction("Overlay", m, checkable=True)
        self._act_overlay.setChecked(self.cfg["overlay"]["enabled"])
        self._act_overlay.toggled.connect(self.set_overlay_visible)
        a_quit = QAction("Afsluiten", m)
        a_quit.triggered.connect(self.quit)
        for a in (a_show, self._act_overlay):
            m.addAction(a)
        m.addSeparator()
        m.addAction(a_quit)
        self._tray_menu = m
        self.tray.setContextMenu(m)
        self.tray.activated.connect(
            lambda r: (self.win.showNormal(), self.win.activateWindow())
            if r == QSystemTrayIcon.DoubleClick else None)
        self.tray.show()

    def quit(self):
        config.save(self.cfg)
        self.fans.stop()
        self.hw.stop()          # alle fans terug naar BIOS-regeling
        if self.gpu.ok and getattr(self, "oc_applied", False):
            print("[oc] terug naar standaard bij afsluiten: " + self.gpu.reset(0))
        self.sensors.stop()
        if self.fps:
            self.fps.stop()
        if self.cfg["rgb"].get("hold_static", True):
            try:
                self.rgb.hold_static(final=True)
            except Exception as e:
                print(f"[rgb] vastzetten bij afsluiten: {e}")
        self.rgb.stop()
        if self.msi_dev:
            self.msi_dev.stop()
        hwscan.stop_openrgb()
        if self.tray:
            self.tray.hide()
        self.qapp.quit()


def relaunch_as_admin():
    """Herstart met UAC als we geen admin zijn. True = nieuwe instantie gestart."""
    if os.name != "nt" or hwscan.is_admin() or "--no-admin" in sys.argv or getattr(sys, "frozen", False):
        return False  # de .exe vraagt zelf om adminrechten (manifest)
    import ctypes
    exe = sys.executable
    if exe.lower().endswith("python.exe") and "--debug" not in sys.argv:
        pw = exe[:-10] + "pythonw.exe"
        if os.path.isfile(pw):
            exe = pw
    script = os.path.join(config.BASE_DIR, "TempRGB.pyw")
    args = " ".join([f'"{script}"'] + [a for a in sys.argv[1:]] + ["--no-admin"])
    r = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, args, config.BASE_DIR, 1)
    print(f"herstart als administrator: {exe} {args} -> {r}")
    if r <= 32:
        print("UAC geweigerd of mislukt; verder zonder adminrechten")
    return r > 32


def _qt_log(mode, context, message):
    print(f"[Qt] {message}")


def main():
    from PySide6.QtCore import qInstallMessageHandler
    print(f"admin: {hwscan.is_admin()}  map: {config.BASE_DIR}")
    if relaunch_as_admin():
        return
    qInstallMessageHandler(_qt_log)
    if os.name == "nt":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Endless.TempRGB")
    qapp = QApplication(sys.argv)
    qapp.setQuitOnLastWindowClosed(False)
    qapp.setStyle("Fusion")
    _dark(qapp)
    qapp.setStyleSheet(T.stylesheet())
    print("venster opbouwen…")
    app = TempRGBApp(qapp, start_hidden="--tray" in sys.argv)
    print("gestart")
    qapp.aboutToQuit.connect(lambda: config.save(app.cfg))
    sys.exit(qapp.exec())


def _dark(qapp):
    from PySide6.QtGui import QPalette
    p = QPalette()
    base, alt, text, hl = QColor(24, 26, 32), QColor(34, 37, 45), QColor(225, 230, 240), QColor(0, 140, 255)
    p.setColor(QPalette.Window, alt)
    p.setColor(QPalette.WindowText, text)
    p.setColor(QPalette.Base, base)
    p.setColor(QPalette.AlternateBase, alt)
    p.setColor(QPalette.Text, text)
    p.setColor(QPalette.Button, alt)
    p.setColor(QPalette.ButtonText, text)
    p.setColor(QPalette.Highlight, hl)
    p.setColor(QPalette.HighlightedText, QColor("white"))
    p.setColor(QPalette.ToolTipBase, base)
    p.setColor(QPalette.ToolTipText, text)
    qapp.setPalette(p)
