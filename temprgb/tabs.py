"""Tabbladen Ventilatoren, Overklokken en Geavanceerd."""
import json
import os
import time

from PySide6.QtCore import Qt, QPointF, QRectF, QTimer, QSize
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QBrush, QLinearGradient
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QFrame,
    QGridLayout, QHBoxLayout, QHeaderView, QLabel, QMessageBox, QPushButton, QSlider, QSpinBox,
    QSplitter, QTableWidget, QTableWidgetItem, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from . import config, hwcontrol, theme as T, tuning

WARN = "#FF4D3A"


# ================================================================== fancurve-editor

class CurveEditor(QWidget):
    """Sleepbare fancurve: x = temperatuur (20-100 °C), y = fan-% (0-100)."""

    def __init__(self, on_change):
        super().__init__()
        self.on_change = on_change
        self.points = []
        self.min_duty = 25
        self.emergency = 90
        self.cur_temp = None
        self.cur_duty = None
        self._drag = None
        self.setMinimumHeight(260)
        self.setMouseTracking(True)

    def set_points(self, pts):
        self.points = sorted([list(p) for p in pts])
        self.update()

    def _area(self):
        return QRectF(48, 14, self.width() - 62, self.height() - 46)

    def _to_px(self, t, v):
        a = self._area()
        return QPointF(a.left() + (t - 20) / 80 * a.width(), a.bottom() - v / 100 * a.height())

    def _from_px(self, p):
        a = self._area()
        t = 20 + (p.x() - a.left()) / a.width() * 80
        v = (a.bottom() - p.y()) / a.height() * 100
        return max(20, min(100, round(t))), max(0, min(100, round(v)))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        a = self._area()
        p.fillRect(self.rect(), QColor("#061226"))
        # noodzone en minimumzone
        if self.emergency < 100:
            x = self._to_px(self.emergency, 0).x()
            p.fillRect(QRectF(x, a.top(), a.right() - x, a.height()), QColor(255, 60, 40, 35))
        if self.min_duty > 0:
            y = self._to_px(20, self.min_duty).y()
            p.fillRect(QRectF(a.left(), y, a.width(), a.bottom() - y), QColor(255, 160, 40, 22))
        # raster
        p.setPen(QPen(QColor("#16345E"), 1))
        f = QFont(p.font())
        f.setPointSizeF(8.5)
        p.setFont(f)
        for t in range(20, 101, 10):
            x = self._to_px(t, 0).x()
            p.drawLine(QPointF(x, a.top()), QPointF(x, a.bottom()))
            p.setPen(QColor(T.MUTED))
            p.drawText(QRectF(x - 20, a.bottom() + 4, 40, 16), Qt.AlignCenter, f"{t}°")
            p.setPen(QPen(QColor("#16345E"), 1))
        for v in range(0, 101, 20):
            y = self._to_px(20, v).y()
            p.drawLine(QPointF(a.left(), y), QPointF(a.right(), y))
            p.setPen(QColor(T.MUTED))
            p.drawText(QRectF(0, y - 8, 42, 16), Qt.AlignRight | Qt.AlignVCenter, f"{v}%")
            p.setPen(QPen(QColor("#16345E"), 1))
        if not self.points:
            p.end()
            return
        pts = sorted(self.points)
        path = QPainterPath(self._to_px(20, pts[0][1]))
        for t, v in pts:
            path.lineTo(self._to_px(t, v))
        path.lineTo(self._to_px(100, pts[-1][1]))
        fill = QPainterPath(path)
        fill.lineTo(self._to_px(100, 0))
        fill.lineTo(self._to_px(20, 0))
        g = QLinearGradient(0, a.top(), 0, a.bottom())
        g.setColorAt(0, QColor(30, 155, 255, 90))
        g.setColorAt(1, QColor(30, 155, 255, 5))
        p.fillPath(fill, QBrush(g))
        glow = QColor(T.ACCENT)
        glow.setAlpha(70)
        p.setPen(QPen(glow, 7))
        p.drawPath(path)
        p.setPen(QPen(QColor("#5CC4FF"), 2.4))
        p.drawPath(path)
        for t, v in pts:
            c = self._to_px(t, v)
            p.setBrush(QColor("white"))
            p.setPen(QPen(QColor(T.ACCENT), 2))
            p.drawEllipse(c, 6, 6)
        if self.cur_temp is not None:
            x = self._to_px(max(20, min(100, self.cur_temp)), 0).x()
            p.setPen(QPen(QColor(T.ORANGE), 1.5, Qt.DashLine))
            p.drawLine(QPointF(x, a.top()), QPointF(x, a.bottom()))
            if self.cur_duty is not None:
                c = self._to_px(max(20, min(100, self.cur_temp)), self.cur_duty)
                p.setBrush(QColor(T.ORANGE))
                p.setPen(Qt.NoPen)
                p.drawEllipse(c, 5, 5)
                p.setPen(QColor(T.ORANGE))
                p.drawText(QRectF(c.x() + 8, c.y() - 20, 140, 16), Qt.AlignLeft,
                           f"{self.cur_temp:.0f}°C → {self.cur_duty:.0f}%")
        p.end()

    def _hit(self, pos):
        for i, (t, v) in enumerate(self.points):
            c = self._to_px(t, v)
            if (c.x() - pos.x()) ** 2 + (c.y() - pos.y()) ** 2 < 120:
                return i
        return None

    def mousePressEvent(self, e):
        i = self._hit(e.position())
        if e.button() == Qt.RightButton and i is not None and len(self.points) > 2:
            del self.points[i]
            self._changed()
            return
        if i is None and e.button() == Qt.LeftButton and len(self.points) < 10:
            self.points.append(list(self._from_px(e.position())))
            self.points.sort()
            i = self._hit(e.position())
            self._changed()
        self._drag = i

    def mouseMoveEvent(self, e):
        if self._drag is None:
            self.setCursor(Qt.PointingHandCursor if self._hit(e.position()) is not None else Qt.ArrowCursor)
            return
        t, v = self._from_px(e.position())
        pts = self.points
        i = self._drag
        lo_t = pts[i - 1][0] + 1 if i > 0 else 20
        hi_t = pts[i + 1][0] - 1 if i < len(pts) - 1 else 100
        pts[i] = [max(lo_t, min(hi_t, t)), max(self.min_duty, v)]
        self._changed()

    def mouseReleaseEvent(self, _):
        self._drag = None

    def _changed(self):
        self.points.sort()
        self.update()
        self.on_change([list(p) for p in self.points])


# ================================================================== ventilatoren

class FansTab(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.cfg = app.cfg["fans"]
        self._loading = False
        v = QVBoxLayout(self)
        v.setContentsMargins(6, 14, 6, 6)
        top = QHBoxLayout()
        self.status = QLabel()
        self.status.setObjectName("muted")
        top.addWidget(self.status, 1)
        b = QPushButton("Alles terug naar BIOS")
        b.setIcon(T.icon("refresh"))
        b.clicked.connect(self._all_bios)
        T.glow(b, radius=22, strength=120, corner=7)
        top.addWidget(b)
        v.addLayout(top)

        split = QSplitter()
        left = QFrame()
        left.setObjectName("panel")
        T.glow(left, radius=40, strength=190)
        ll = QVBoxLayout(left)
        ll.setContentsMargins(6, 6, 6, 6)
        self.list = QTreeWidget()
        self.list.setStyleSheet("QTreeWidget { border: none; background: transparent; }")
        self.list.setHeaderLabels(["Ventilator", "Toerental", "Nu", "Modus"])
        self.list.setIconSize(QSize(22, 22))
        self.list.setRootIsDecorated(False)
        hdr = self.list.header()
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        for i, w in ((1, 90), (2, 60), (3, 80)):
            hdr.setSectionResizeMode(i, QHeaderView.Fixed)
            self.list.setColumnWidth(i, w)
        self.list.currentItemChanged.connect(self._select)
        ll.addWidget(self.list)
        left.setMinimumWidth(430)
        split.addWidget(left)

        right = QFrame()
        right.setObjectName("panel")
        T.glow(right, radius=40, strength=190)
        rv = QVBoxLayout(right)
        rv.setContentsMargins(12, 12, 12, 12)
        th = QHBoxLayout()
        ic = QLabel()
        ic.setPixmap(T.icon("fan").pixmap(QSize(40, 40)))
        self.title = QLabel("Kies een ventilator")
        self.title.setObjectName("title")
        T.text_glow(self.title)
        th.addWidget(ic)
        th.addWidget(self.title, 1)
        rv.addLayout(th)

        sec = T.Section("Regeling", "fan")
        f = QFormLayout(sec.body)
        f.setContentsMargins(16, 10, 16, 12)
        self.mode = QComboBox()
        self.mode.addItems(["BIOS", "Vast %", "Curve"])
        self.fixed = QSlider(Qt.Horizontal)
        self.fixed.setRange(0, 100)
        self.fixed_lbl = QLabel()
        self.fixed_lbl.setObjectName("valueBox")
        self.fixed_lbl.setFixedWidth(70)
        fr = QHBoxLayout()
        fr.addWidget(self.fixed, 1)
        fr.addWidget(self.fixed_lbl)
        self.fixed_row = QWidget()
        self.fixed_row.setLayout(fr)
        fr.setContentsMargins(0, 0, 0, 0)
        self.sensor = QComboBox()
        self.hyst = QSpinBox()
        self.hyst.setRange(0, 10)
        self.hyst.setSuffix(" °C")
        presets = QHBoxLayout()
        for name in hwcontrol.PRESETS:
            pb = QPushButton(name)
            pb.clicked.connect(lambda _=False, n=name: self._preset(n))
            presets.addWidget(pb)
        pw = QWidget()
        pw.setLayout(presets)
        presets.setContentsMargins(0, 0, 0, 0)
        f.addRow("Modus", self.mode)
        f.addRow("Vaste snelheid", self.fixed_row)
        f.addRow("Temperatuurbron", self.sensor)
        f.addRow("Hysterese", self.hyst)
        f.addRow("Voorkeuze", pw)
        rv.addWidget(sec)

        sec2 = T.Section("Fancurve (sleep punten · klik = punt erbij · rechtsklik = weg)", "chart")
        cv = QVBoxLayout(sec2.body)
        cv.setContentsMargins(12, 8, 12, 12)
        self.curve = CurveEditor(lambda pts: self._edit("points", pts))
        cv.addWidget(self.curve)
        rv.addWidget(sec2, 1)
        self.info = T.InfoBox()
        rv.addWidget(self.info)
        split.addWidget(right)
        split.setSizes([480, 900])
        v.addWidget(split, 1)

        self.mode.currentTextChanged.connect(lambda t: self._edit("mode", t))
        self.fixed.valueChanged.connect(lambda x: (self.fixed_lbl.setText(f"{x}%"), self._edit("fixed", x)))
        self.sensor.currentIndexChanged.connect(lambda i: self._edit("sensor", self.sensor.itemData(i) or ""))
        self.hyst.valueChanged.connect(lambda x: self._edit("hysteresis", x))
        self._ids = []
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(1000)

    # ---------- helpers ----------
    def _safe(self):
        return not (self.cfg.get("advanced_unlocked") and self.cfg.get("no_safety"))

    def _cid(self):
        it = self.list.currentItem()
        return it.data(0, Qt.UserRole) if it else None

    def _all_bios(self):
        for cid in self.app.hw.controls:
            self.app.fans.chan_cfg(cid)["mode"] = "BIOS"
        self.app.hw.restore_all(wait=False)
        self.app.save_later()
        self._select(self.list.currentItem())

    def _preset(self, name):
        if not self._cid():
            return
        c = self.app.fans.chan_cfg(self._cid())
        c["points"] = [list(p) for p in hwcontrol.PRESETS[name]]
        if c["mode"] == "BIOS":
            c["mode"] = "Curve"
        self._select(self.list.currentItem())
        self.app.save_later()

    def _edit(self, key, val):
        if self._loading or not self._cid():
            return
        c = self.app.fans.chan_cfg(self._cid())
        if key == "points" and self._safe():
            val = [[t, max(hwcontrol.SAFE_MIN_DUTY, v)] for t, v in val]
        c[key] = val
        self._update_visibility(c["mode"])
        self.app.save_later()

    def _update_visibility(self, mode):
        self.fixed_row.setEnabled(mode == "Vast %")
        self.curve.setEnabled(mode == "Curve")
        self.sensor.setEnabled(mode == "Curve")

    def _fill_sensors(self, want):
        self.sensor.blockSignals(True)
        self.sensor.clear()
        temps = [s for s in self.app.hw.sensors.values() if s.type == "Temperature" and s.value is not None]
        if not temps:  # val terug op de webdata
            temps = [s for s in self.app.sensors.sensors.values() if s.unit in ("°C", "C")]
        for s in sorted(temps, key=lambda s: (s.hardware, s.name)):
            self.sensor.addItem(f"{s.hardware}: {s.name}", s.id)
        i = self.sensor.findData(want)
        if i < 0 and want:
            self.sensor.addItem(f"(niet gevonden) {want}", want)
            i = self.sensor.count() - 1
        self.sensor.setCurrentIndex(max(0, i))
        self.sensor.blockSignals(False)
        if not want and self.sensor.count():
            self._edit("sensor", self.sensor.currentData())

    def _select(self, item, _prev=None):
        if not item:
            return
        cid = item.data(0, Qt.UserRole)
        ctrl = self.app.hw.controls.get(cid)
        c = self.app.fans.chan_cfg(cid)
        if not c["sensor"]:
            # logische standaardbron: GPU-fan → GPU-temp, rest → CPU-temp
            want = "GPU Core" if ctrl and "gpu" in ctrl.hw_type.lower() else ""
            for s in self.app.hw.sensors.values():
                if s.type == "Temperature" and ((want and s.name == want and s.hardware == ctrl.hardware)
                                                 or (not want and s.hw_type == "Cpu" and
                                                     s.name in ("Core (Tctl/Tdie)", "CPU Package", "Core Average"))):
                    c["sensor"] = s.id
                    break
        self._loading = True
        self.title.setText(ctrl.label if ctrl else cid)
        self.mode.setCurrentText(c["mode"])
        lo = 0 if not self._safe() else hwcontrol.SAFE_MIN_DUTY
        self.fixed.setMinimum(lo)
        self.fixed.setValue(int(c["fixed"]))
        self.fixed_lbl.setText(f"{int(c['fixed'])}%")
        self.hyst.setValue(int(c["hysteresis"]))
        self.curve.min_duty = lo
        self.curve.emergency = 100 if not self._safe() else hwcontrol.EMERGENCY_TEMP
        self.curve.set_points(c["points"])
        self._fill_sensors(c["sensor"])
        self._update_visibility(c["mode"])
        if self._safe():
            self.info.setText(f"Veilige modus: fans minimaal {hwcontrol.SAFE_MIN_DUTY}%, boven "
                              f"{hwcontrol.EMERGENCY_TEMP} °C altijd 100%, en 100% als de sensor wegvalt. "
                              "Bij afsluiten gaan alle fans terug naar de BIOS-regeling.")
        else:
            self.info.setText("⚠ Veiligheden UIT (geavanceerd): 0% en geen noodstand mogelijk.")
        self._loading = False

    def refresh(self):
        hw = self.app.hw
        if not hw.ok:
            self.status.setText("Fan-besturing: " + hw.status)
            return
        self.status.setText(f"{len(hw.controls)} regelbare kanalen gevonden")
        ids = sorted(hw.controls, key=lambda k: (hw.controls[k].hardware, hw.controls[k].name))
        if ids != self._ids:
            self._ids = ids
            cur = self._cid()
            self.list.clear()
            for cid in ids:
                ctrl = hw.controls[cid]
                it = QTreeWidgetItem(self.list, [ctrl.label, "", "", ""])
                it.setIcon(0, T.icon("gpu" if "gpu" in ctrl.hw_type.lower() else "fan"))
                it.setData(0, Qt.UserRole, cid)
            for i in range(self.list.topLevelItemCount()):
                if self.list.topLevelItem(i).data(0, Qt.UserRole) == cur or (cur is None and i == 0):
                    self.list.setCurrentItem(self.list.topLevelItem(i))
                    break
        for i in range(self.list.topLevelItemCount()):
            it = self.list.topLevelItem(i)
            ctrl = hw.controls.get(it.data(0, Qt.UserRole))
            if not ctrl:
                continue
            it.setText(1, f"{ctrl.rpm:.0f} rpm" if ctrl.rpm is not None else "—")
            it.setText(2, f"{ctrl.value:.0f}%" if ctrl.value is not None else "—")
            it.setText(3, self.app.fans.chan_cfg(ctrl.id)["mode"])
        cid = self._cid()
        if cid:
            st = self.app.fans.state.get(cid, {})
            self.curve.cur_temp = st.get("temp")
            self.curve.cur_duty = st.get("target")
            self.curve.update()


# ================================================================== overklokken

class ConfirmDialog(QDialog):
    """'Instellingen behouden?' — zonder klik binnen x s wordt alles teruggezet."""

    def __init__(self, parent, seconds=15):
        super().__init__(parent)
        self.setWindowTitle("Instellingen behouden?")
        self.left = seconds
        v = QVBoxLayout(self)
        self.lbl = QLabel()
        self.lbl.setWordWrap(True)
        v.addWidget(self.lbl)
        bb = QDialogButtonBox()
        self.keep = bb.addButton("Behouden", QDialogButtonBox.AcceptRole)
        bb.addButton("Terugzetten", QDialogButtonBox.RejectRole)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.t = QTimer(self)
        self.t.timeout.connect(self._tick)
        self.t.start(1000)
        self._tick(first=True)

    def _tick(self, first=False):
        if not first:
            self.left -= 1
        if self.left <= 0:
            self.reject()
            return
        self.lbl.setText(f"Draait je pc stabiel? Klik op <b>Behouden</b>.<br>Anders wordt alles over "
                         f"<b>{self.left} s</b> automatisch teruggezet.")


class GpuCurveEditor(QWidget):
    """Schematische spanning/klok-curve. Slepen = hele curve omhoog/omlaag (offset);
    de oranje lijn bovenin slepen = plafond (maximale klok). Lager plafond + positieve
    offset = undervolten: dezelfde klok bij lagere spanning."""

    V_LO, V_HI = 700, 1100   # mV (schematisch)

    def __init__(self, on_change):
        super().__init__()
        self.on_change = on_change
        self.base = 1000
        self.boost = 2000
        self.offset = 0
        self.cap = 2000
        self.off_range = (-200, 100)
        self._drag = None
        self.setMinimumHeight(220)
        self.setMouseTracking(True)

    def configure(self, boost, offset, cap, off_range):
        self.boost = max(600, boost or 2000)
        self.base = int(self.boost * 0.5)
        self.offset, self.cap, self.off_range = offset, cap or self.boost + 300, off_range
        self.update()

    def _clock(self, mv, with_offset=True):
        f = max(0.0, min(1.0, (mv - self.V_LO) / (self.V_HI - self.V_LO)))
        c = self.base + (self.boost - self.base) * f ** 0.8
        return c + (self.offset if with_offset else 0)

    def _area(self):
        return QRectF(56, 12, self.width() - 70, self.height() - 40)

    def _y_range(self):
        return self.base - 100, self.boost + 450

    def _px(self, mv, mhz):
        a = self._area()
        lo, hi = self._y_range()
        return QPointF(a.left() + (mv - self.V_LO) / (self.V_HI - self.V_LO) * a.width(),
                       a.bottom() - (mhz - lo) / (hi - lo) * a.height())

    def _mhz_at(self, y):
        a = self._area()
        lo, hi = self._y_range()
        return lo + (a.bottom() - y) / a.height() * (hi - lo)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        a = self._area()
        p.fillRect(self.rect(), QColor("#061226"))
        f = QFont(p.font())
        f.setPointSizeF(8.5)
        p.setFont(f)
        lo, hi = self._y_range()
        for mhz in range(int(lo // 250 + 1) * 250, int(hi), 250):
            y = self._px(self.V_LO, mhz).y()
            p.setPen(QPen(QColor("#16345E"), 1))
            p.drawLine(QPointF(a.left(), y), QPointF(a.right(), y))
            p.setPen(QColor(T.MUTED))
            p.drawText(QRectF(0, y - 8, 50, 16), Qt.AlignRight | Qt.AlignVCenter, f"{mhz}")
        for mv in range(self.V_LO, self.V_HI + 1, 50):
            x = self._px(mv, lo).x()
            p.setPen(QPen(QColor("#16345E"), 1))
            p.drawLine(QPointF(x, a.top()), QPointF(x, a.bottom()))
            p.setPen(QColor(T.MUTED))
            p.drawText(QRectF(x - 24, a.bottom() + 4, 48, 14), Qt.AlignCenter, f"{mv/1000:.2f}V")
        # standaardcurve (grijs)
        path0 = QPainterPath(self._px(self.V_LO, self._clock(self.V_LO, False)))
        for mv in range(self.V_LO, self.V_HI + 1, 10):
            path0.lineTo(self._px(mv, self._clock(mv, False)))
        p.setPen(QPen(QColor("#5D7393"), 1.5, Qt.DashLine))
        p.drawPath(path0)
        # eigen curve (offset + plafond)
        path = QPainterPath(self._px(self.V_LO, min(self.cap, self._clock(self.V_LO))))
        for mv in range(self.V_LO, self.V_HI + 1, 10):
            path.lineTo(self._px(mv, min(self.cap, self._clock(mv))))
        glow = QColor(T.ACCENT)
        glow.setAlpha(70)
        p.setPen(QPen(glow, 7))
        p.drawPath(path)
        p.setPen(QPen(QColor("#5CC4FF"), 2.4))
        p.drawPath(path)
        # plafond
        yc = self._px(self.V_LO, self.cap).y()
        p.setPen(QPen(QColor(T.ORANGE), 2, Qt.DashLine))
        p.drawLine(QPointF(a.left(), yc), QPointF(a.right(), yc))
        p.setPen(QColor(T.ORANGE))
        p.drawText(QRectF(a.left() + 6, yc - 18, 220, 16), Qt.AlignLeft, f"plafond {self.cap} MHz")
        # spanning waar het plafond bereikt wordt
        hit = next((mv for mv in range(self.V_LO, self.V_HI + 1, 5) if self._clock(mv) >= self.cap), None)
        if hit:
            pt = self._px(hit, self.cap)
            p.setBrush(QColor(T.ORANGE))
            p.setPen(Qt.NoPen)
            p.drawEllipse(pt, 5, 5)
            p.setPen(QColor(T.TEXT))
            p.drawText(QRectF(pt.x() + 8, pt.y() + 4, 200, 16), Qt.AlignLeft, f"≈ {hit/1000:.3f} V (schematisch)")
        p.setPen(QColor(T.MUTED))
        p.drawText(QRectF(a.right() - 260, a.bottom() - 18, 255, 16), Qt.AlignRight,
                   f"offset {self.offset:+d} MHz · grijs = standaard")
        p.end()

    def mousePressEvent(self, e):
        y = e.position().y()
        self._drag = "cap" if abs(y - self._px(self.V_LO, self.cap).y()) < 10 else "offset"
        self._start_y, self._start_off = y, self.offset

    def mouseMoveEvent(self, e):
        y = e.position().y()
        if self._drag is None:
            self.setCursor(Qt.SizeVerCursor if abs(y - self._px(self.V_LO, self.cap).y()) < 10 else Qt.OpenHandCursor)
            return
        if self._drag == "cap":
            self.cap = int(max(self.base, min(self.boost + 400, round(self._mhz_at(y) / 15) * 15)))
        else:
            d = self._mhz_at(y) - self._mhz_at(self._start_y)
            lo, hi = self.off_range
            self.offset = int(max(lo, min(hi, round((self._start_off + d) / 15) * 15)))
        self.update()
        self.on_change(self.offset, self.cap)

    def mouseReleaseEvent(self, _):
        self._drag = None


class TuningTab(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.gpu = app.gpu
        v = QVBoxLayout(self)
        v.setContentsMargins(6, 14, 6, 6)
        topbar = QHBoxLayout()
        self.banner = QLabel()
        self.banner.setWordWrap(True)
        topbar.addWidget(self.banner, 1)
        b_def = QPushButton("Alles terug naar standaard")
        b_def.setIcon(T.icon("refresh"))
        b_def.setMinimumHeight(40)
        b_def.clicked.connect(self._all_default)
        T.glow(b_def, radius=22, strength=120, corner=7)
        self.b_stop = QPushButton("■  NOODSTOP")
        self.b_stop.setMinimumHeight(40)
        self.b_stop.setStyleSheet(f"QPushButton {{ background:#7A0F0F; border:1px solid {WARN}; color:white; "
                                  "font-weight:bold; padding:8px 22px; } QPushButton:hover { background:#A01515; }")
        self.b_stop.clicked.connect(lambda: self.app.safety.emergency("noodstop-knop"))
        T.glow(self.b_stop, WARN, radius=24, strength=170, corner=7)
        topbar.addWidget(b_def)
        topbar.addWidget(self.b_stop)
        v.addLayout(topbar)
        self.safety_lbl = QLabel()
        self.safety_lbl.setWordWrap(True)
        v.addWidget(self.safety_lbl)
        app.safety.state_changed.connect(self._safety_text)
        row = QHBoxLayout()

        # ---- GPU ----
        gp = QFrame()
        gp.setObjectName("panel")
        T.glow(gp, radius=40, strength=190)
        gl = QVBoxLayout(gp)
        gl.setContentsMargins(12, 12, 12, 12)
        h = QHBoxLayout()
        ic = QLabel()
        ic.setPixmap(T.icon("gpu").pixmap(QSize(40, 40)))
        self.gpu_title = QLabel("Videokaart")
        self.gpu_title.setObjectName("title")
        T.text_glow(self.gpu_title)
        h.addWidget(ic)
        h.addWidget(self.gpu_title, 1)
        gl.addLayout(h)
        sec = T.Section("NVIDIA (via de officiële driver-bibliotheek)", "sparkle")
        g = QGridLayout(sec.body)
        g.setContentsMargins(16, 10, 16, 12)
        self.pw = self._slider_row(g, 0, "Vermogenslimiet", "W")
        self.co = self._slider_row(g, 1, "Core-klok offset", "MHz")
        self.mo = self._slider_row(g, 2, "Geheugenklok offset", "MHz")
        bl = QHBoxLayout()
        self.gpu_apply = QPushButton("Toepassen (15 s test)")
        self.gpu_apply.setIcon(T.icon("check"))
        self.gpu_apply.clicked.connect(self._apply_gpu)
        self.gpu_reset = QPushButton("Standaard")
        self.gpu_reset.setIcon(T.icon("refresh"))
        self.gpu_reset.clicked.connect(self._reset_gpu)
        bl.addWidget(self.gpu_apply)
        bl.addWidget(self.gpu_reset)
        g.addLayout(bl, 3, 0, 1, 3)
        gl.addWidget(sec)
        sec_c = T.Section("Klokcurve: offset + plafond (slepen; oranje lijn = plafond)", "chart")
        cl_ = QVBoxLayout(sec_c.body)
        cl_.setContentsMargins(12, 8, 12, 10)
        self.curve = GpuCurveEditor(self._curve_changed)
        cl_.addWidget(self.curve)
        cr = QHBoxLayout()
        self.c_off = QSpinBox()
        self.c_off.setSuffix(" MHz offset")
        self.c_off.setSingleStep(15)
        self.c_cap = QSpinBox()
        self.c_cap.setRange(300, 4000)
        self.c_cap.setSingleStep(15)
        self.c_cap.setSuffix(" MHz plafond")
        self.c_off.valueChanged.connect(lambda x: self._curve_spin())
        self.c_cap.valueChanged.connect(lambda x: self._curve_spin())
        self.c_secs = QSpinBox()
        self.c_secs.setRange(15, 1800)
        self.c_secs.setValue(120)
        self.c_secs.setSuffix(" s test")
        self.c_test = QPushButton("Curve testen")
        self.c_test.setIcon(T.icon("flame"))
        self.c_test.clicked.connect(self._test_curve)
        for w_ in (self.c_off, self.c_cap, self.c_secs, self.c_test):
            cr.addWidget(w_)
        cl_.addLayout(cr)
        hint = QLabel("Start de test en speel/benchmark. Te heet, of reageert de driver niet, dan gaat de "
                      "noodstop vanzelf af: alles terug naar standaard en fans 100 %.")
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        cl_.addWidget(hint)
        gl.addWidget(sec_c)
        self.gpu_live = QLabel()
        self.gpu_live.setObjectName("muted")
        gl.addWidget(self.gpu_live)
        self.gpu_info = T.InfoBox()
        gl.addWidget(self.gpu_info)
        gl.addStretch()
        row.addWidget(gp, 1)

        # ---- CPU / RAM ----
        cp = QFrame()
        cp.setObjectName("panel")
        T.glow(cp, radius=40, strength=190)
        cl = QVBoxLayout(cp)
        cl.setContentsMargins(12, 12, 12, 12)
        h = QHBoxLayout()
        ic = QLabel()
        ic.setPixmap(T.icon("chip").pixmap(QSize(40, 40)))
        t = QLabel("Processor & geheugen")
        t.setObjectName("title")
        T.text_glow(t)
        h.addWidget(ic)
        h.addWidget(t, 1)
        cl.addLayout(h)
        sec2 = T.Section("Windows-energiebeheer (veilig, direct terug te zetten)", "sparkle")
        f = QFormLayout(sec2.body)
        f.setContentsMargins(16, 10, 16, 12)
        self.boost = QComboBox()
        for k, name in tuning.BOOST_MODES.items():
            self.boost.addItem(name, k)
        self.pmax = QSpinBox()
        self.pmax.setRange(50, 100)
        self.pmax.setSuffix(" %")
        self.pmin = QSpinBox()
        self.pmin.setRange(0, 100)
        self.pmin.setSuffix(" %")
        b = QPushButton("Toepassen")
        b.setIcon(T.icon("check"))
        b.clicked.connect(self._apply_cpu)
        f.addRow("Boost-modus", self.boost)
        f.addRow("Max. processorstatus", self.pmax)
        f.addRow("Min. processorstatus", self.pmin)
        f.addRow("", b)
        cl.addWidget(sec2)
        self.cpu_info = T.InfoBox()
        self._cpu_info_base = ("Echte CPU-overklok (PBO, Curve Optimizer, spanning) en geheugen (EXPO/XMP, "
                               "timings) stel je in de BIOS in: Windows-programma's kunnen dat niet veilig.")
        self.cpu_info.setText(self._cpu_info_base)
        cl.addWidget(self.cpu_info)
        self.cpu_live = QLabel()
        self.cpu_live.setObjectName("muted")
        self.cpu_live.setWordWrap(True)
        cl.addWidget(self.cpu_live)
        cl.addStretch()
        row.addWidget(cp, 1)
        v.addLayout(row, 1)
        self.log = QLabel()
        self.log.setWordWrap(True)
        v.addWidget(self.log)
        QTimer.singleShot(500, self.load)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.live)
        self.timer.start(1500)

    def _slider_row(self, g, r, label, unit):
        sl = QSlider(Qt.Horizontal)
        sl.unit = unit
        val = QLabel()
        val.setObjectName("valueBox")
        val.setFixedWidth(90)
        val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        sl.valueChanged.connect(lambda x: val.setText(f"{x:+d} {unit}" if unit == "MHz" else f"{x} {unit}"))
        g.addWidget(QLabel(label), r, 0)
        g.addWidget(sl, r, 1)
        g.addWidget(val, r, 2)
        sl.lbl = val
        return sl

    @staticmethod
    def _show(sl):
        x = sl.value()
        sl.lbl.setText(f"{x:+d} {sl.unit}" if sl.unit == "MHz" else f"{x} {sl.unit}")

    def advanced(self):
        return self.app.cfg["fans"].get("advanced_unlocked", False)

    def load(self):
        adv = self.advanced()
        self.banner.setText("<span style='color:#FF8A1E'>⚠ Geavanceerde grenzen actief</span>" if adv else
                            "Veilige grenzen: alleen waarden binnen de marges van de driver en kleine offsets.")
        if not self.gpu.ok:
            self.gpu_info.setText("GPU-afstemming niet beschikbaar: " + self.gpu.status)
            for w in (self.pw, self.co, self.mo, self.gpu_apply, self.gpu_reset):
                w.setEnabled(False)
        else:
            d = self.gpu.info(0)
            self.gpu_title.setText(d["name"])
            if d["power_min"] and d["power_max"]:
                lo = d["power_min"] if adv else max(d["power_min"], (d["power_default"] or d["power_max"]) *
                                                     tuning.SAFE_POWER_MIN_FRAC)
                self.pw.setRange(int(lo), int(d["power_max"]))
                self.pw.setValue(int(d["power_now"] or d["power_default"] or d["power_max"]))
            else:
                self.pw.setEnabled(False)
            for sl, rng_key, off_key, safe in ((self.co, "core_range", "core_offset", tuning.SAFE_CORE),
                                               (self.mo, "mem_range", "mem_offset", tuning.SAFE_MEM)):
                rng = d.get(rng_key)
                if d.get(off_key) is None:
                    sl.setEnabled(False)
                    continue
                lo, hi = rng if (rng and adv) else safe
                if rng and not adv:
                    lo, hi = max(lo, rng[0]), min(hi, rng[1])
                sl.setRange(int(lo), int(hi))
                sl.setValue(int(d[off_key]))
            for sl in (self.pw, self.co, self.mo):
                self._show(sl)
            cr = (d.get("core_range") if adv and d.get("core_range") else tuning.SAFE_CORE)
            self.c_off.setRange(int(cr[0]), int(cr[1]))
            off = int(d.get("core_offset") or 0)
            boost = int(d.get("core_max") or 2000)
            self.curve.configure(boost, off, boost + max(0, off), (int(cr[0]), int(cr[1])))
            self._curve_changed(off, boost + max(0, off))
            self.c_off.setEnabled(d.get("core_offset") is not None)
            notes = [f"Driver {d['driver']}. Vermogen: {d['power_min'] or '?'}–{d['power_max'] or '?'} W "
                     f"(standaard {d['power_default'] or '?'} W)."]
            if d.get("core_offset") is None:
                notes.append("Klok-offsets worden door deze kaart/driver niet via NVML aangeboden.")
            notes.append("Na een herstart van Windows staat alles weer op standaard.")
            self.gpu_info.setText(" ".join(notes))
        from . import hwscan
        scan = getattr(self.app, "_last_scan", None) or {}
        note = hwscan.ram_speed_note((scan.get("hw") or {}).get("ram", []))
        self.cpu_info.setText(self._cpu_info_base + (" Tip: " + note if note else ""))
        cp = tuning.cpu_power_get()
        if cp:
            i = self.boost.findData(cp.get("boost", 2))
            self.boost.setCurrentIndex(max(0, i))
            self.pmax.setValue(cp.get("max", 100))
            self.pmin.setValue(cp.get("min", 5))
            self.pmin.setMaximum(100 if adv else 100)
            self.pmax.setMinimum(5 if adv else 50)

    def live(self):
        if self.gpu.ok and self.isVisible():
            d = self.gpu.info(0)
            self.gpu_live.setText(f"Nu: {d['temp']} °C · core {d['core_clock']} MHz · geheugen {d['mem_clock']} MHz · "
                                  f"{d['power_draw']:.0f} W van {d['power_now'] or 0:.0f} W · fan {d['fan_speed']}%")
        if self.isVisible():
            cl = [s for s in self.app.hw.sensors.values() if s.hw_type == "Cpu" and s.type in ("Clock", "Temperature",
                                                                                           "Power")]
            pick = [s for s in cl if s.name in ("Core (Tctl/Tdie)", "Cores (Average)", "Package", "CPU Package")]
            self.cpu_live.setText("Nu: " + " · ".join(f"{s.name} {s.value:.0f}" for s in pick if s.value is not None))

    def _apply_gpu(self):
        d = self.gpu.info(0)
        before = (d["power_now"], d["core_offset"], d["mem_offset"])
        msgs = []
        if self.pw.isEnabled():
            msgs.append(self.gpu.set_power(0, self.pw.value())[1])
        if self.co.isEnabled() and self.co.value() != (d["core_offset"] or 0):
            msgs.append(self.gpu.set_core_offset(0, self.co.value())[1])
        if self.mo.isEnabled() and self.mo.value() != (d["mem_offset"] or 0):
            msgs.append(self.gpu.set_mem_offset(0, self.mo.value())[1])
        self.log.setText(" · ".join(msgs))
        print("[oc] " + " · ".join(msgs))
        if ConfirmDialog(self).exec() == QDialog.Accepted:
            self.app.oc_applied = True
        else:
            p, c, m = before
            if p:
                self.gpu.set_power(0, p)
            if c is not None:
                self.gpu.set_core_offset(0, c)
            if m is not None:
                self.gpu.set_mem_offset(0, m)
            self.log.setText("Teruggezet naar de vorige waarden.")
            print("[oc] teruggezet")
        self.load()

    # ---------- curve / standaard / noodstop ----------
    def _curve_changed(self, off, cap):
        for sp, val in ((self.c_off, off), (self.c_cap, cap)):
            sp.blockSignals(True)
            sp.setValue(val)
            sp.blockSignals(False)

    def _curve_spin(self):
        self.curve.offset, self.curve.cap = self.c_off.value(), self.c_cap.value()
        self.curve.update()

    def _safety_text(self, text):
        red = "NOOD" in text
        self.safety_lbl.setText(f"<span style='color:{WARN if red else T.ORANGE}; font-weight:bold'>{text}</span>")

    def _all_default(self):
        msgs = self.app.safety.reset_all()
        self.log.setText(" · ".join(msgs))
        self.load()

    def _test_curve(self):
        if not self.gpu.ok:
            return
        d = self.gpu.info(0)
        self._before = (d["power_now"], d["core_offset"])
        msgs = []
        if d.get("core_offset") is not None:
            msgs.append(self.gpu.set_core_offset(0, self.c_off.value())[1])
        maxclk = d.get("core_max") or 99999
        if self.c_cap.value() < maxclk + self.c_off.value():
            ok, m = self.gpu.lock_clocks(0, min(210, self.c_cap.value()), self.c_cap.value())
            msgs.append(m)
        self.log.setText(" · ".join(msgs))
        print("[oc] curve-test: " + " · ".join(msgs))
        self.c_test.setEnabled(False)
        self.app.safety.start_test(self.c_secs.value(), self._test_done)

    def _test_done(self, ok, reason):
        self.c_test.setEnabled(True)
        if not ok:
            self.log.setText(f"Test afgebroken: {reason}. Alles staat weer op standaard.")
            self.load()
            return
        if ConfirmDialog(self).exec() == QDialog.Accepted:
            self.app.oc_applied = True
            self.log.setText("Curve behouden.")
        else:
            self.app.safety.reset_all()
            self.log.setText("Teruggezet naar standaard.")
        self.load()

    def _reset_gpu(self):
        msg = self.gpu.reset(0)
        self.log.setText(msg)
        self.load()

    def _apply_cpu(self):
        msg = tuning.cpu_power_set(self.boost.currentData(), self.pmax.value(), self.pmin.value())
        self.log.setText("CPU: " + msg)


# ================================================================== geavanceerd

class AdvancedTab(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.cfg = app.cfg["fans"]
        v = QVBoxLayout(self)
        v.setContentsMargins(6, 14, 6, 6)
        warn = QFrame()
        warn.setStyleSheet(f"QFrame {{ background:#2A0B0B; border:1px solid {WARN}; border-radius:10px; }}"
                           "QLabel { border:none; background:transparent; }")
        T.glow(warn, WARN, radius=30, strength=170, corner=10)
        wl = QHBoxLayout(warn)
        ic = QLabel("⚠")
        ic.setStyleSheet(f"font-size: 30pt; color:{WARN};")
        txt = QLabel("<b>Let op: geavanceerde instellingen kunnen je pc instabiel maken of hardware "
                     "beschadigen</b> (oververhitting door stilstaande fans, te hoge klokken). "
                     "Gebruik dit alleen als je weet wat je doet. Alles gaat op eigen risico.")
        txt.setWordWrap(True)
        wl.addWidget(ic)
        wl.addWidget(txt, 1)
        v.addWidget(warn)

        opts = QHBoxLayout()
        self.unlock = QCheckBox("Ik begrijp de risico's — geavanceerd ontgrendelen")
        self.unlock.setChecked(self.cfg.get("advanced_unlocked", False))
        self.unlock.toggled.connect(self._unlock)
        self.nosafe = QCheckBox("Fan-veiligheden uit (0% toegestaan, geen noodstand)")
        self.nosafe.setChecked(self.cfg.get("no_safety", False))
        self.nosafe.toggled.connect(lambda b: self._set("no_safety", b))
        exp = QPushButton("Volledig hardwarerapport opslaan")
        exp.setIcon(T.icon("screen"))
        exp.clicked.connect(self._export)
        opts.addWidget(self.unlock)
        opts.addWidget(self.nosafe)
        opts.addStretch()
        opts.addWidget(exp)
        v.addLayout(opts)

        split = QSplitter()
        p1 = QFrame()
        p1.setObjectName("panel")
        T.glow(p1, radius=40, strength=190)
        l1 = QVBoxLayout(p1)
        l1.setContentsMargins(6, 6, 6, 6)
        self.tree = QTreeWidget()
        self.tree.setStyleSheet("QTreeWidget { border: none; background: transparent; }")
        self.tree.setHeaderLabels(["Hardware / sensor", "Type", "Waarde", "Min", "Max"])
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tree.currentItemChanged.connect(self._sel)
        l1.addWidget(self.tree)
        split.addWidget(p1)

        p2 = QFrame()
        p2.setObjectName("panel")
        T.glow(p2, radius=40, strength=190)
        l2 = QVBoxLayout(p2)
        l2.setContentsMargins(12, 12, 12, 12)
        sec = T.Section("Handmatige besturing (kanaal kiezen in de lijst)", "gear")
        g = QFormLayout(sec.body)
        g.setContentsMargins(16, 10, 16, 12)
        self.ctrl_name = QLabel("—")
        self.ctrl_slider = QSlider(Qt.Horizontal)
        self.ctrl_slider.setRange(0, 100)
        self.ctrl_val = QLabel()
        self.ctrl_val.setObjectName("valueBox")
        self.ctrl_slider.valueChanged.connect(lambda x: self.ctrl_val.setText(f"{x}%"))
        r = QHBoxLayout()
        r.addWidget(self.ctrl_slider, 1)
        r.addWidget(self.ctrl_val)
        rw = QWidget()
        rw.setLayout(r)
        r.setContentsMargins(0, 0, 0, 0)
        bb = QHBoxLayout()
        self.ctrl_set = QPushButton("Zet")
        self.ctrl_set.clicked.connect(self._ctrl_set)
        self.ctrl_def = QPushButton("Terug naar BIOS")
        self.ctrl_def.clicked.connect(self._ctrl_def)
        bb.addWidget(self.ctrl_set)
        bb.addWidget(self.ctrl_def)
        bw = QWidget()
        bw.setLayout(bb)
        bb.setContentsMargins(0, 0, 0, 0)
        g.addRow("Kanaal", self.ctrl_name)
        g.addRow("Waarde", rw)
        g.addRow("", bw)
        l2.addWidget(sec)

        sec2 = T.Section("Videokaart: vaste klokken (NVML)", "gpu")
        g2 = QFormLayout(sec2.body)
        g2.setContentsMargins(16, 10, 16, 12)
        self.lck_lo = QSpinBox()
        self.lck_lo.setRange(0, 4000)
        self.lck_lo.setSuffix(" MHz")
        self.lck_hi = QSpinBox()
        self.lck_hi.setRange(0, 4000)
        self.lck_hi.setSuffix(" MHz")
        self.lck_btn = QPushButton("Vastzetten (15 s test)")
        self.lck_btn.clicked.connect(self._lock)
        g2.addRow("Minimaal", self.lck_lo)
        g2.addRow("Maximaal", self.lck_hi)
        g2.addRow("", self.lck_btn)
        l2.addWidget(sec2)
        sec3 = T.Section("Eigen GPU-ledbesturing (MSI, ook na cross-flash)", "rainbow")
        g3 = QFormLayout(sec3.body)
        g3.setContentsMargins(16, 10, 16, 12)
        self.msi_gpu = QComboBox()
        self.msi_note = QLabel()
        self.msi_note.setWordWrap(True)
        self.msi_note.setObjectName("muted")
        self.msi_chk = QCheckBox("Deze kaart aansturen als MSI-videokaart (MSI GPU v2-chip, I2C-adres 0x68)")
        mo = app.cfg["rgb"].get("msi_override") or {}
        self.msi_chk.setChecked(bool(mo.get("enabled")))
        self.msi_chk.toggled.connect(self._msi_toggle)
        self.msi_save = QPushButton("Huidige instelling opslaan op de kaart")
        self.msi_save.clicked.connect(self._msi_save)
        self.msi_status = QLabel()
        self.msi_status.setWordWrap(True)
        g3.addRow("Videokaart", self.msi_gpu)
        g3.addRow("", self.msi_note)
        g3.addRow("", self.msi_chk)
        g3.addRow("", self.msi_save)
        g3.addRow("Status", self.msi_status)
        l2.addWidget(sec3)
        self.note = T.InfoBox()
        l2.addWidget(self.note)
        l2.addStretch()
        QTimer.singleShot(800, self._msi_fill)
        split.addWidget(p2)
        split.setSizes([900, 520])
        v.addWidget(split, 1)
        self._sig = None
        self._items = {}
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(1500)
        self._apply_lock_state()
        if app.gpu.ok:
            d = app.gpu.info(0)
            if d.get("core_max"):
                self.lck_hi.setValue(int(d["core_max"]))
                self.lck_lo.setValue(min(int(d["core_max"]), 210))

    def _set(self, k, val):
        self.cfg[k] = val
        self.app.save_later()

    def _unlock(self, on):
        if on:
            r = QMessageBox.warning(self, "Geavanceerd ontgrendelen",
                                    "Hiermee vervallen de veilige grenzen voor fans en overklokken.\n\n"
                                    "Verkeerde instellingen kunnen oververhitting, instabiliteit of schade "
                                    "veroorzaken. Doorgaan?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if r != QMessageBox.Yes:
                self.unlock.blockSignals(True)
                self.unlock.setChecked(False)
                self.unlock.blockSignals(False)
                return
        self._set("advanced_unlocked", on)
        if not on:
            self.nosafe.setChecked(False)
        self._apply_lock_state()
        self.app.win.tuning_tab.load()

    def _apply_lock_state(self):
        on = self.cfg.get("advanced_unlocked", False)
        for w in (self.nosafe, self.ctrl_slider, self.ctrl_set, self.ctrl_def, self.lck_lo, self.lck_hi,
                  self.lck_btn, self.msi_chk, self.msi_save, self.msi_gpu):
            w.setEnabled(on)
        self.note.setText("" if on else "Vink 'Ik begrijp de risico's' aan om de besturing hier te gebruiken. "
                                        "Bekijken kan altijd.")

    def refresh(self):
        hw = self.app.hw
        if not hw.ok:
            self.note.setText("Hardwarebibliotheek: " + hw.status)
            return
        sig = tuple(sorted(hw.sensors))
        if sig != self._sig:
            self._sig = sig
            self.tree.clear()
            self._items = {}
            nodes = {}
            for name, htype, hid, _subs in hw.hardware:
                n = QTreeWidgetItem(self.tree, [name, htype, "", "", ""])
                f = n.font(0)
                f.setBold(True)
                n.setFont(0, f)
                n.setIcon(0, T.icon({"Motherboard": "chip", "SuperIO": "chip", "Cpu": "chip",
                                     "GpuNvidia": "gpu", "GpuAmd": "gpu", "Memory": "ram",
                                     "Storage": "leds"}.get(htype, "monitor")))
                nodes[name.split(" › ")[-1]] = n
            groups = {}
            for s in sorted(hw.sensors.values(), key=lambda s: (s.hardware, s.type, s.index)):
                parent = nodes.get(s.hardware)
                if parent is None:
                    continue
                gk = (s.hardware, s.type)
                gn = groups.get(gk)
                if gn is None:
                    gn = groups[gk] = QTreeWidgetItem(parent, [s.type, "", "", "", ""])
                it = QTreeWidgetItem(gn, [s.name, s.type, "", "", ""])
                it.setData(0, Qt.UserRole, s.id)
                if s.control:
                    it.setIcon(0, T.icon("fan"))
                self._items[s.id] = it
        for sid, it in self._items.items():
            s = hw.sensors.get(sid)
            if s:
                for col, val in ((2, s.value), (3, s.min), (4, s.max)):
                    it.setText(col, "" if val is None else f"{val:.2f}".rstrip("0").rstrip("."))

    def _sel(self, item, _prev=None):
        sid = item.data(0, Qt.UserRole) if item else None
        ctrl = self.app.hw.controls.get(sid) if sid else None
        self._ctrl = ctrl
        self.ctrl_name.setText(ctrl.label if ctrl else "— (geen regelbaar kanaal)")
        if ctrl:
            self.ctrl_slider.setRange(int(ctrl.min), int(ctrl.max))
            self.ctrl_slider.setValue(int(ctrl.value or 50))

    def _ctrl_set(self):
        if getattr(self, "_ctrl", None):
            # handmatig wint van de curve: kanaal op 'Vast %'
            c = self.app.fans.chan_cfg(self._ctrl.id)
            c["mode"] = "Vast %"
            c["fixed"] = self.ctrl_slider.value()
            self.app.hw.set_control(self._ctrl.id, self.ctrl_slider.value())
            self.app.save_later()

    def _ctrl_def(self):
        if getattr(self, "_ctrl", None):
            self.app.fans.chan_cfg(self._ctrl.id)["mode"] = "BIOS"
            self.app.hw.set_default(self._ctrl.id)
            self.app.save_later()

    def _lock(self):
        g = self.app.gpu
        if not g.ok:
            return
        ok, msg = g.lock_clocks(0, self.lck_lo.value(), self.lck_hi.value())
        self.note.setText(msg)
        if ok and ConfirmDialog(self).exec() != QDialog.Accepted:
            g._set("reset", g.nv.nvmlDeviceResetGpuLockedClocks, g.handles[0])
            self.note.setText("Vaste klokken teruggezet.")

    # ---------- eigen MSI-GPU-besturing ----------
    def _msi_fill(self):
        from .msi_gpu import list_gpus
        gpus, err = list_gpus()
        self.msi_gpu.clear()
        for idx, name, _ids, note in gpus:
            self.msi_gpu.addItem(name, idx)
            self.msi_gpu.setItemData(self.msi_gpu.count() - 1, note, Qt.ToolTipRole)
        mo = self.app.cfg["rgb"].get("msi_override") or {}
        i = self.msi_gpu.findData(mo.get("gpu", 0))
        self.msi_gpu.setCurrentIndex(max(0, i))
        notes = [n for _i, _n, _ids, n in gpus if n]
        self.msi_note.setText(notes[0] if notes else (err or "Gebruik dit alleen voor een MSI-kaart (bv. Vanguard) "
                                                      "die door een andere BIOS niet meer als MSI herkend wordt."))
        dev = self.app.msi_dev
        self.msi_status.setText(dev.status if dev else "uit")
        self.msi_save.setEnabled(bool(dev and dev.ready) and self.cfg.get("advanced_unlocked", False))

    def _msi_toggle(self, on):
        if not on:
            self.app.disable_msi_gpu()
            self.msi_status.setText("uit")
            self.msi_save.setEnabled(False)
            return
        r = QMessageBox.warning(
            self, "Eigen GPU-ledbesturing",
            "TempRGB gaat via de I2C-bus van de videokaart met de MSI-ledchip (adres 0x68) praten, "
            "met het protocol van OpenRGB.\n\n"
            "Op dezelfde bus zitten ook andere chips (o.a. de spanningsregeling). TempRGB leest eerst "
            "of er echt een MSI-ledchip antwoordt en schrijft anders niets, maar gebruik dit ALLEEN "
            "als dit echt een MSI-kaart is (bv. een Vanguard met een andere BIOS).\n\nDoorgaan?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if r != QMessageBox.Yes:
            self.msi_chk.blockSignals(True)
            self.msi_chk.setChecked(False)
            self.msi_chk.blockSignals(False)
            return
        idx = self.msi_gpu.currentData() or 0
        ok, msg = self.app.enable_msi_gpu(idx)
        self.msi_status.setText(msg)
        if not ok:
            self.msi_chk.blockSignals(True)
            self.msi_chk.setChecked(False)
            self.msi_chk.blockSignals(False)
            QMessageBox.information(self, "Niet ingeschakeld", msg)
        else:
            self.msi_save.setEnabled(True)
            self.note.setText("Ingeschakeld. Stel de kleur/het effect in op het RGB-tabblad. Tip: kies daar "
                              "'Hardware-modus' voor vloeiende effecten (de kaart doet ze dan zelf).")

    def _msi_save(self):
        dev = self.app.msi_dev
        if not dev:
            return
        r = QMessageBox.question(self, "Opslaan op de kaart",
                                 "De huidige ledinstelling wordt in het geheugen van de kaart gezet, zodat hij "
                                 "die ook zonder TempRGB toont. Doe dit niet te vaak (flashgeheugen). Doorgaan?")
        if r == QMessageBox.Yes:
            dev.save_to_card()
            self.msi_status.setText("Opgeslagen op de kaart.")

    def _export(self):
        hw = self.app.hw
        rep = {"tijd": time.strftime("%Y-%m-%d %H:%M:%S"),
               "hardware": [{"naam": n, "type": t, "id": i, "sub": s} for n, t, i, s in hw.hardware],
               "sensoren": [{k: getattr(s, k) for k in s.__slots__} for s in hw.sensors.values()],
               "regelbaar": [{"id": c.id, "naam": c.label, "min": c.min, "max": c.max} for c in hw.controls.values()],
               "rgb": [{"naam": d.name, "type": d.type, "leds": d.n_leds, "modi": d.mode_names,
                        "zones": [z[:6] for z in d.zones]} for d in self.app.rgb.devices]}
        if self.app.gpu.ok:
            rep["gpu"] = self.app.gpu.info(0)
        path = os.path.join(config.BASE_DIR, "hardware_rapport.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(rep, f, indent=2, ensure_ascii=False, default=str)
        self.note.setText(f"Opgeslagen: {path}")


# ================================================================== handleidingen

class ManualsTab(QWidget):
    """Handleidingen bij de gevonden hardware: automatisch (ASUS ROG / MSI) of via 'Online zoeken'."""

    def __init__(self, app):
        super().__init__()
        from . import manuals
        self.m = manuals
        self.app = app
        self.comps = []
        v = QVBoxLayout(self)
        v.setContentsMargins(6, 14, 6, 6)
        top = QHBoxLayout()
        b_all = QPushButton("Alles downloaden")
        b_all.setIcon(T.icon("refresh"))
        b_all.setMinimumHeight(42)
        b_all.clicked.connect(lambda: self.download_all())
        T.glow(b_all, radius=22, strength=120, corner=7)
        b_open = QPushButton("Map met handleidingen openen")
        b_open.setIcon(T.icon("screen"))
        b_open.setMinimumHeight(42)
        b_open.clicked.connect(lambda: self._open(manuals.ROOT))
        self.auto = QCheckBox("Na elke HW-scan automatisch downloaden")
        self.auto.setChecked(app.cfg.setdefault("manuals", {}).get("auto", True))
        self.auto.toggled.connect(lambda b: (app.cfg["manuals"].__setitem__("auto", b), app.save_later()))
        top.addWidget(b_all)
        top.addWidget(b_open)
        top.addWidget(self.auto)
        top.addStretch()
        v.addLayout(top)
        panel = QFrame()
        panel.setObjectName("panel")
        T.glow(panel, radius=40, strength=190)
        pl = QVBoxLayout(panel)
        pl.setContentsMargins(6, 6, 6, 6)
        self.table = QTreeWidget()
        self.table.setStyleSheet("QTreeWidget { border: none; background: transparent; }")
        self.table.setHeaderLabels(["Onderdeel", "Model (dubbelklik om aan te passen)", "Status", ""])
        self.table.setRootIsDecorated(False)
        self.table.setIconSize(QSize(22, 22))
        hdr = self.table.header()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.Stretch)
        hdr.setSectionResizeMode(3, QHeaderView.Fixed)
        self.table.setColumnWidth(3, 330)
        self.table.itemChanged.connect(self._model_edited)
        pl.addWidget(self.table)
        v.addWidget(panel, 1)
        self.info = T.InfoBox()
        self.info.setText("Automatisch downloaden kan bij ASUS ROG en MSI (officiële supportgegevens). Voor andere "
                          "onderdelen opent 'Online zoeken' de supportpagina van de fabrikant. Klopt een modelnaam "
                          "niet precies, pas hem dan aan en klik op Downloaden.")
        v.addWidget(self.info)
        self._status = {}
        self.refresh_list()

    _ICONS = {"Moederbord": "chip", "Processor": "chip", "Videokaart": "gpu", "Geheugen": "ram",
              "Monitor": "monitor", "Opslag": "leds"}

    def refresh_list(self):
        scan = getattr(self.app, "_last_scan", None) or {}
        hw = scan.get("hw") or {}
        overrides = self.app.cfg.setdefault("manuals", {}).setdefault("models", {})
        self.comps = self.m.components(hw) if hw else []
        for c in self.comps:
            if c["key"] in overrides:
                c["model"] = overrides[c["key"]]
        self.table.blockSignals(True)
        self.table.clear()
        for i, c in enumerate(self.comps):
            n = self.m.existing(c)
            st = self._status.get(c["key"]) or (f"{n} document(en) aanwezig" if n else "nog niet gedownload")
            it = QTreeWidgetItem(self.table, [c["kind"], c["model"], st, ""])
            it.setIcon(0, T.icon(self._ICONS.get(c["kind"], "info")))
            it.setFlags(it.flags() | Qt.ItemIsEditable)
            it.setData(0, Qt.UserRole, i)
            w = QWidget()
            h = QHBoxLayout(w)
            h.setContentsMargins(2, 2, 2, 2)
            for text, fn in (("Downloaden", lambda _=False, k=i: self.download_one(k)),
                             ("Map", lambda _=False, k=i: self._open(self.m.folder(self.comps[k]))),
                             ("Online zoeken", lambda _=False, k=i: self._open_url(self.m.support_url(self.comps[k])))):
                b = QPushButton(text)
                b.setStyleSheet("QPushButton { padding: 4px 10px; }")
                b.clicked.connect(fn)
                h.addWidget(b)
            self.table.setItemWidget(it, 3, w)
        if not self.comps:
            QTreeWidgetItem(self.table, ["—", "Doe eerst een HW-scan", "", ""])
        self.table.blockSignals(False)

    def _model_edited(self, item, col):
        if col != 1:
            return
        i = item.data(0, Qt.UserRole)
        if i is None:
            return
        c = self.comps[i]
        c["model"] = item.text(1).strip()
        self.app.cfg["manuals"]["models"][c["key"]] = c["model"]
        self.app.save_later()

    def _set_status(self, key, text):
        self._status[key] = text
        for j in range(self.table.topLevelItemCount()):
            it = self.table.topLevelItem(j)
            i = it.data(0, Qt.UserRole)
            if i is not None and self.comps[i]["key"] == key:
                it.setText(2, text)

    def _run(self, comps):
        import threading

        def work():
            for c in comps:
                self._post(c["key"], "bezig…")
                try:
                    n, msg, _d = self.m.download(c, log=lambda s: print("[handleiding] " + s))
                except Exception as e:
                    msg = f"mislukt: {e}"
                print(f"[handleiding] {c['label']}: {msg}")
                self._post(c["key"], msg)
        threading.Thread(target=work, daemon=True).start()

    def _post(self, key, text):
        # statusupdate veilig naar de GUI-thread sturen
        self.app.call_in_gui(lambda: self._set_status(key, text))

    def download_one(self, i):
        self._run([self.comps[i]])

    def download_all(self, only_new=False):
        if not self.comps:
            self.refresh_list()
        todo = [c for c in self.comps if not (only_new and self.m.existing(c))]
        if todo:
            self._run(todo)

    def _open(self, path):
        os.makedirs(path, exist_ok=True)
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def _open_url(self, url):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl(url))


class ZoneTester(QDialog):
    """Laat elke RGB-zone om de beurt oplichten zodat je ziet welke aansluiting wat is.
    Per zone: markeren als 'niet gebruikt' (verdwijnt uit de lijst, blijft uit) en het
    echte aantal leds zoeken met de led-teller."""

    COLORS = [(255, 0, 0), (0, 255, 0), (0, 90, 255), (255, 255, 255), (255, 0, 255), (0, 255, 255),
              (255, 160, 0), (255, 255, 0)]

    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        self.setWindowTitle("Zonetester")
        self.resize(820, 560)
        self.items = []         # (apparaat, zone-tuple)
        for d in app.rgb.devices:
            for z in d.zones:
                self.items.append((d, z))
        hidden = app.rgb.hidden()
        v = QVBoxLayout(self)
        intro = QLabel("Elke zone licht om de beurt op in een eigen kleur; de rest gaat uit. Kijk in de kast wat er "
                       "oplicht. Zie je <b>niets</b>, vink dan <b>niet gebruikt</b> aan: die zone verdwijnt uit het "
                       "RGB-tabblad en blijft uit. Met de <b>led-teller</b> zoek je het echte aantal leds: verhoog "
                       "tot de witte led de laatste is die oplicht.")
        intro.setWordWrap(True)
        v.addWidget(intro)
        self.table = QTableWidget(len(self.items), 4)
        self.table.setHorizontalHeaderLabels(["Kleur", "Apparaat / zone", "Leds", "Niet gebruikt"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.checks = []
        for r, (d, z) in enumerate(self.items):
            c = self.COLORS[r % len(self.COLORS)]
            sw = QTableWidgetItem("")
            sw.setBackground(QColor(*c))
            self.table.setItem(r, 0, sw)
            self.table.setItem(r, 1, QTableWidgetItem(f"{d.category}: {d.name}  ›  {z[0]}"))
            self.table.setItem(r, 2, QTableWidgetItem(str(z[2])))
            cb = QCheckBox()
            cb.setChecked(f"{d.name}::{z[0]}" in hidden)
            self.checks.append(cb)
            self.table.setCellWidget(r, 3, cb)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.setColumnWidth(0, 60)
        self.table.currentCellChanged.connect(lambda r, *_: self._show(r))
        v.addWidget(self.table, 1)
        self.now = QLabel()
        self.now.setStyleSheet(f"color:{T.ORANGE}; font-weight:bold; font-size:12pt")
        v.addWidget(self.now)
        row = QHBoxLayout()
        self.b_prev = QPushButton("◀ Vorige")
        self.b_next = QPushButton("Volgende ▶")
        self.b_auto = QPushButton("Automatisch doorlopen")
        self.b_auto.setCheckable(True)
        self.b_all = QPushButton("Alle zones tegelijk")
        self.b_hw = QPushButton("Hardware-test (rood, zonder Direct)")
        self.b_hw.setToolTip("Zet het apparaat in zijn eigen 'Static'-modus met rood. Licht dat wel op en de\n"
                             "gewone test niet? Dan werkt Direct-modus niet op deze controller.")
        self.b_hw.clicked.connect(self._hw_test)
        self.b_prev.clicked.connect(lambda: self._step(-1))
        self.b_next.clicked.connect(lambda: self._step(1))
        self.b_auto.toggled.connect(lambda on: self.auto.start(2500) if on else self.auto.stop())
        self.b_all.clicked.connect(self._all)
        for b in (self.b_prev, self.b_next, self.b_auto, self.b_all, self.b_hw):
            row.addWidget(b)
        v.addLayout(row)
        cnt = QHBoxLayout()
        self.chk_count = QCheckBox("Led-teller:")
        self.count = QSpinBox()
        self.count.setRange(1, 500)
        self.count.setSuffix(" leds")
        self.b_setcount = QPushButton("Aantal vastleggen voor deze zone")
        self.chk_count.toggled.connect(lambda _x: self._show(self.table.currentRow()))
        self.count.valueChanged.connect(lambda _x: self._show(self.table.currentRow()))
        self.b_setcount.clicked.connect(self._set_count)
        cnt.addWidget(self.chk_count)
        cnt.addWidget(self.count)
        cnt.addWidget(self.b_setcount)
        cnt.addStretch(1)
        v.addLayout(cnt)
        bb = QHBoxLayout()
        bb.addStretch(1)
        b_ok = QPushButton("Opslaan en sluiten")
        b_ok.setIcon(T.icon("check"))
        b_ok.clicked.connect(self.accept)
        bb.addWidget(b_ok)
        v.addLayout(bb)
        self.auto = QTimer(self)
        self.auto.timeout.connect(lambda: self._step(1))
        if self.items:
            self.table.selectRow(0)
            self._show(0)
        else:
            self.now.setText("Geen RGB-apparaten gevonden. Doe eerst een HW-scan.")

    def _show(self, r):
        if not (0 <= r < len(self.items)):
            return
        d, z = self.items[r]
        cur = next((zz for zz in d.zones if zz[0] == z[0]), z)
        counting = self.chk_count.isChecked()
        if counting and cur[3] and self.count.value() > cur[2]:
            # ARGB-header: teller voorbij het ingestelde aantal -> zone meegroeien
            self.app.rgb.resize_zone(d.name, z[0], self.count.value())
            cur = next((zz for zz in d.zones if zz[0] == z[0]), cur)
            self.table.item(r, 2).setText(str(cur[2]))
        n = cur[2]
        self.count.blockSignals(True)
        self.count.setMaximum(500 if cur[3] else max(1, n))
        self.count.blockSignals(False)
        self.app.rgb.test = {"dev": d.name, "zone": z[0], "color": self.COLORS[r % len(self.COLORS)],
                             "count": self.count.value() if counting else None}
        self.app.rgb.apply_now()
        txt = f"Nu: {d.category} › {z[0]}  ({n} leds)"
        if n == 0:
            txt += " — 0 leds: zet de led-teller aan of klik 'Aantal vastleggen' (30)"
        elif counting:
            txt += f" — teller: {self.count.value()} groen, laatste wit"
        self.now.setText(txt)
        self.b_setcount.setEnabled(bool(cur[3]))
        self.count.setEnabled(True)

    def _step(self, delta):
        if not self.items:
            return
        r = (self.table.currentRow() + delta) % len(self.items)
        self.table.selectRow(r)

    def _all(self):
        self.b_auto.setChecked(False)
        self.app.rgb.test = None
        self.app.rgb.apply_now()
        self.now.setText("Alle zones weer op hun eigen effect.")

    def _hw_test(self):
        r = self.table.currentRow()
        if not (0 <= r < len(self.items)):
            return
        self.b_auto.setChecked(False)
        d, _z = self.items[r]
        self.app.rgb.test = {"dev": d.name, "hw": True, "color": (255, 0, 0)}
        self.app.rgb.apply_now()
        self.now.setText(f"Hardware-test: {d.category} in Static-modus, rood (hele apparaat). "
                         "Klik een zone om terug te gaan naar de gewone test.")

    def _set_count(self):
        r = self.table.currentRow()
        if not (0 <= r < len(self.items)):
            return
        d, z = self.items[r]
        n = self.count.value() if self.chk_count.isChecked() else 30
        if self.app.rgb.resize_zone(d.name, z[0], n):
            self.table.item(r, 2).setText(str(n))
            self.count.setMaximum(500)
            self._show(r)

    def done(self, result):
        self.auto.stop()
        self.app.rgb.test = None
        hid = [f"{d.name}::{z[0]}" for (d, z), cb in zip(self.items, self.checks) if cb.isChecked()]
        keep = [k for k in self.app.cfg["rgb"].get("hidden_zones", [])
                if not any(k == f"{d.name}::{z[0]}" for d, z in self.items)]
        self.app.cfg["rgb"]["hidden_zones"] = keep + hid
        self.app.rgb.apply_now()
        self.app.save_later()
        super().done(result)
