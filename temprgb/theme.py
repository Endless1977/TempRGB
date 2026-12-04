"""Sci-fi thema voor TempRGB: donkerblauw, gloeiende randen, getekende iconen.

Alle iconen worden met QPainter getekend, dus er zijn geen plaatjes nodig.
"""
from PySide6.QtCore import Qt, QPointF, QRectF, QSize
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QIcon, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPixmap, QPolygonF, QRadialGradient)
from PySide6.QtWidgets import (QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel,
                               QSizePolicy, QVBoxLayout, QWidget)

ACCENT = "#1E9BFF"
ACCENT_LIGHT = "#5CC4FF"
BG = "#050B18"
PANEL = "#081429"
PANEL2 = "#0B1A33"
BORDER = "#1A4F8F"
TEXT = "#E8F2FF"
MUTED = "#8FA9C9"
ORANGE = "#FF8A1E"
GREEN = "#22D36B"

QSS = f"""
* {{ font-family: "Segoe UI", "Bahnschrift", sans-serif; font-size: 10pt; color: {TEXT}; }}
QMainWindow {{ background: {BG}; }}
QWidget {{ background: transparent; }}
QToolTip {{ background: {PANEL2}; border: 1px solid {ACCENT}; color: {TEXT}; padding: 4px; }}

/* ---------- tabs ---------- */
QTabWidget::pane {{ border: none; border-top: 2px solid #2A7FE0; top: -2px; background: transparent; }}
QTabBar {{ qproperty-drawBase: 0; }}
QTabBar::tab {{
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #0E2346, stop:1 #081733);
    border: 1px solid {BORDER}; border-bottom: none;
    border-top-left-radius: 10px; border-top-right-radius: 10px;
    padding: 10px 34px 10px 16px; margin-right: 6px; min-width: 120px;
    font-size: 12pt; color: {TEXT};
}}
QTabBar::tab:selected {{
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #1673D6, stop:1 #0A3E86);
    border: 1px solid {ACCENT_LIGHT}; border-bottom: none;
}}
QTabBar::tab:hover:!selected {{ background: #12305E; }}

/* ---------- knoppen ---------- */
QPushButton {{
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #10305E, stop:1 #0A1E3F);
    border: 1px solid {ACCENT}; border-radius: 7px; padding: 8px 16px; color: {TEXT};
}}
QPushButton:hover {{ background: #15407C; border-color: {ACCENT_LIGHT}; }}
QPushButton:pressed {{ background: #0A2A55; }}
QPushButton#gear {{ border: none; background: transparent; padding: 4px; }}
QPushButton#gear:hover {{ background: #12305E; border-radius: 8px; }}

/* ---------- invoer ---------- */
QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit, QFontComboBox {{
    background: #07142A; border: 1px solid #24508A; border-radius: 6px; padding: 5px 8px;
    selection-background-color: {ACCENT};
}}
QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover, QLineEdit:focus {{ border-color: {ACCENT_LIGHT}; }}
QComboBox:disabled, QSpinBox:disabled {{ color: #5D7393; border-color: #1A3358; }}
QComboBox::drop-down {{ border: none; width: 30px; }}
QComboBox::down-arrow {{ image: url(@ASSETS@/down.png); width: 14px; height: 14px; margin-right: 10px; }}
QComboBox::down-arrow:disabled {{ image: url(@ASSETS@/down_dim.png); }}
QComboBox QAbstractItemView {{ background: {PANEL2}; border: 1px solid {ACCENT}; selection-background-color: #1462C2; outline: 0; }}
QSpinBox::up-button, QDoubleSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::down-button {{
    width: 18px; border: none; background: transparent; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url(@ASSETS@/up.png); width: 11px; height: 11px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url(@ASSETS@/down.png); width: 11px; height: 11px; }}

/* ---------- vinkjes ---------- */
QCheckBox {{ spacing: 10px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 4px; border: 1px solid {ACCENT};
                        background: #0A2347; }}
QCheckBox::indicator:checked {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {ACCENT_LIGHT}, stop:1 #1462C2);
                                border-color: {ACCENT_LIGHT}; image: url(@ASSETS@/check.png); }}
QTreeView::indicator {{ width: 15px; height: 15px; border-radius: 3px; border: 1px solid {ACCENT}; background: #0A2347; }}
QTreeView::indicator:checked {{ background: {ACCENT}; image: url(@ASSETS@/check.png); }}

/* ---------- schuifregelaars ---------- */
QSlider::groove:horizontal {{ height: 6px; border-radius: 3px; background: #1A2B45; }}
QSlider::sub-page:horizontal {{ border-radius: 3px;
    background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #0E6FE0, stop:1 {ACCENT_LIGHT}); }}
QSlider::handle:horizontal {{ width: 18px; height: 18px; margin: -7px 0; border-radius: 9px;
    background: qradialgradient(cx:0.5,cy:0.5,radius:0.6, stop:0 #FFFFFF, stop:0.55 #BFE6FF, stop:1 {ACCENT});
    border: 1px solid {ACCENT_LIGHT}; }}

/* ---------- lijsten / bomen ---------- */
QTreeWidget, QListWidget, QPlainTextEdit {{
    background: {PANEL}; border: 1px solid #1B4C88; border-radius: 10px; outline: 0;
    alternate-background-color: #0A1830;
}}
QTreeWidget::item, QListWidget::item {{ padding: 5px 2px; border: none; }}
QTreeWidget::item:selected, QListWidget::item:selected {{
    background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #1673D6, stop:1 #1E8CF0); color: white; }}
QTreeWidget::item:hover:!selected {{ background: #0F2A52; }}
QHeaderView::section {{ background: #0A1C38; color: {TEXT}; border: none; border-bottom: 1px solid #1B4C88;
                        border-right: 1px solid #16365F; padding: 9px 10px; font-size: 10.5pt; }}
QTreeView::branch {{ background: transparent; }}
QTreeView::branch:selected {{ background: #1673D6; }}
QTreeView::branch:has-children:!has-siblings:closed, QTreeView::branch:closed:has-children:has-siblings {{
    image: url(@ASSETS@/right.png); }}
QTreeView::branch:open:has-children:!has-siblings, QTreeView::branch:open:has-children:has-siblings {{
    image: url(@ASSETS@/down.png); }}
QPlainTextEdit {{ font-family: Consolas; font-size: 9pt; color: #BFD8F5; }}

/* ---------- panelen ---------- */
QFrame#panel {{ background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #0A1A35, stop:1 #071226);
                border: 1px solid #2C8BFF; border-radius: 12px; }}
QFrame#section {{ background: #081730; border: 1px solid #2366B8; border-radius: 10px; }}
QFrame#sectionHead {{ background: #0C2245; border: none; border-top-left-radius: 10px;
                      border-top-right-radius: 10px; border-bottom: 1px solid #17406F; }}
QFrame#info {{ background: #081A36; border: 1px solid #1B4C88; border-radius: 10px; }}
QFrame#pill {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #10294F, stop:1 #0A1A35);
               border: 1px solid #2A5C9C; border-top-right-radius: 22px; border-bottom-left-radius: 22px;
               border-top-left-radius: 8px; border-bottom-right-radius: 8px; }}
QLabel#title {{ font-size: 15pt; font-weight: 600; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#valueBox {{ background: #07142A; border: 1px solid #24508A; border-radius: 6px; padding: 4px 8px; }}
QGroupBox {{ background: #081730; border: 1px solid #1B4C88; border-radius: 10px; margin-top: 16px; padding-top: 10px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 6px; color: {ACCENT_LIGHT}; }}
QSplitter::handle {{ background: transparent; width: 8px; }}
QStatusBar {{ background: #040914; border-top: 1px solid #16365F; }}
QStatusBar::item {{ border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 4px; }}
QScrollBar::handle:vertical {{ background: #1B4C88; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QMenu {{ background: {PANEL2}; border: 1px solid {ACCENT}; padding: 4px; }}
QMenu::item {{ padding: 6px 24px; }}
QMenu::item:selected {{ background: #1462C2; }}
QMessageBox, QColorDialog {{ background: {PANEL2}; }}
"""


def _chevron(direction, color, size=28):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(color), size * 0.13)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    a, b, c = size * 0.22, size * 0.5, size * 0.78
    pts = {"down": [(a, size * 0.36), (b, size * 0.64), (c, size * 0.36)],
           "up": [(a, size * 0.64), (b, size * 0.36), (c, size * 0.64)],
           "right": [(size * 0.36, a), (size * 0.64, b), (size * 0.36, c)]}[direction]
    p.drawPolyline(QPolygonF([QPointF(x, y) for x, y in pts]))
    p.end()
    return pm


def stylesheet():
    """QSS met de pijltjes/vinkjes als plaatjes in een tijdelijke map."""
    import os
    import tempfile
    d = os.path.join(tempfile.gettempdir(), "TempRGB_theme")
    os.makedirs(d, exist_ok=True)
    _chevron("down", TEXT).save(os.path.join(d, "down.png"))
    _chevron("down", "#5D7393").save(os.path.join(d, "down_dim.png"))
    _chevron("up", TEXT).save(os.path.join(d, "up.png"))
    _chevron("right", TEXT).save(os.path.join(d, "right.png"))
    make_icon("check", "#FFFFFF", 28).pixmap(28, 28).save(os.path.join(d, "check.png"))
    return QSS.replace("@ASSETS@", d.replace("\\", "/"))


class GlowRoot(QWidget):
    """Achtergrond van het venster die neon-glow rond geregistreerde widgets tekent.

    Eén keer tekenen voor het hele venster is veel lichter dan een
    QGraphicsEffect per widget, en glows kunnen zo in elkaar overlopen.
    """
    current = None

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("root")
        self.items = []          # (widget, kleur, grootte, sterkte, radius)
        self.tabwidget = None
        GlowRoot.current = self

    def add(self, widget, color=ACCENT, size=18, strength=120, radius=12):
        self.items.append((widget, QColor(color), size, strength, radius))
        widget.installEventFilter(self)

    def set_tabs(self, tabs):
        self.tabwidget = tabs
        tabs.currentChanged.connect(lambda _i: self.update())
        tabs.tabBar().installEventFilter(self)

    def eventFilter(self, obj, ev):
        if ev.type() in (ev.Type.Move, ev.Type.Resize, ev.Type.Show, ev.Type.Hide):
            self.update()
        return False

    @staticmethod
    def _halo(p, rect, color, size, strength, radius):
        steps = max(4, int(size / 2))
        for i in range(steps, 0, -1):
            f = i / steps
            c = QColor(color)
            c.setAlpha(int(strength * (1 - f) ** 1.6))
            grow = size * f
            p.setPen(QPen(c, size / steps * 1.6))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(rect.adjusted(-grow, -grow, grow, grow), radius + grow, radius + grow)
        # felle rand
        c = QColor(color)
        c.setAlpha(min(255, strength + 60))
        p.setPen(QPen(c, 1.4))
        p.drawRoundedRect(rect.adjusted(-0.5, -0.5, 0.5, 0.5), radius, radius)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(BG))
        # zachte blauwe lichtval bovenin en een gloed rechtsonder
        for cx, cy, r, a in ((self.width() * 0.5, -self.height() * 0.15, self.width() * 0.7, 70),
                             (self.width() * 0.95, self.height() * 1.05, self.width() * 0.35, 40)):
            g = QRadialGradient(QPointF(cx, cy), r)
            c = QColor(ACCENT)
            c.setAlpha(a)
            g.setColorAt(0, c)
            c2 = QColor(ACCENT)
            c2.setAlpha(0)
            g.setColorAt(1, c2)
            p.fillRect(self.rect(), QBrush(g))
        # actief tabblad
        if self.tabwidget is not None:
            bar = self.tabwidget.tabBar()
            r = bar.tabRect(bar.currentIndex())
            if r.isValid():
                tl = bar.mapTo(self, r.topLeft())
                rect = QRectF(tl.x() + 1, tl.y() + 1, r.width() - 8, r.height() + 4)
                self._halo(p, rect, QColor(ACCENT_LIGHT), 16, 150, 10)
        for w, color, size, strength, radius in self.items:
            if not w.isVisible() or w.window() is not self.window():
                continue
            tl = w.mapTo(self, w.rect().topLeft())
            rect = QRectF(tl.x(), tl.y(), w.width(), w.height())
            if w.inherits("QGroupBox"):
                rect.adjust(0, 16, 0, 0)  # titel staat boven het kader
            self._halo(p, rect, color, size, strength, radius)
        p.end()


def glow(widget, color=ACCENT, radius=26, strength=150, corner=12):
    """Neon-glow om een widget. Via het venster-achtergrond als dat er is."""
    root = GlowRoot.current
    if root is not None:
        root.add(widget, color, max(8, radius * 0.7), strength, corner)
        return None
    eff = QGraphicsDropShadowEffect(widget)
    c = QColor(color)
    c.setAlpha(strength)
    eff.setColor(c)
    eff.setBlurRadius(radius)
    eff.setOffset(0, 0)
    widget.setGraphicsEffect(eff)
    return eff


# ------------------------------------------------------------------ iconen

def _pm(size):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 32.0, size / 32.0)  # tekenen op een 32×32 raster
    return pm, p


def _pen(color, w=2.2):
    pen = QPen(QColor(color), w)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    return pen


def _rainbow_ring(p, r=11, w=5):
    g = QConicalGradient(16, 16, 90)
    for i, c in enumerate(("#FF2D55", "#FF9F0A", "#FFE500", "#30D158", "#0A84FF", "#BF5AF2", "#FF2D55")):
        g.setColorAt(i / 6, QColor(c))
    p.setPen(QPen(QBrush(g), w))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QPointF(16, 16), r, r)


def _fan(p, color):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    for i in range(4):
        p.save()
        p.translate(16, 16)
        p.rotate(i * 90 + 20)
        path = QPainterPath()
        path.moveTo(0, 0)
        path.cubicTo(2, -6, 9, -12, 12, -7)
        path.cubicTo(13, -3, 6, -1, 0, 0)
        p.drawPath(path)
        p.restore()
    p.setBrush(QColor(BG))
    p.drawEllipse(QPointF(16, 16), 2.6, 2.6)


def _thermo(p, color):
    p.setPen(_pen("#D6E6FF", 1.8))
    p.setBrush(QColor("#0A1A35"))
    path = QPainterPath()
    path.addRoundedRect(QRectF(13, 3, 6, 19), 3, 3)
    p.drawPath(path)
    p.drawEllipse(QPointF(16, 24), 5, 5)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(QPointF(16, 24), 3.4, 3.4)
    p.drawRoundedRect(QRectF(14.6, 11, 2.8, 12), 1.4, 1.4)


def make_icon(name, color=ACCENT_LIGHT, size=48):
    pm, p = _pm(size)
    c = QColor(color)
    if name == "home":
        p.setPen(_pen(color, 2.4))
        p.setBrush(Qt.NoBrush)
        p.drawPolyline(QPolygonF([QPointF(4, 16), QPointF(16, 5), QPointF(28, 16)]))
        p.drawPolyline(QPolygonF([QPointF(8, 13), QPointF(8, 27), QPointF(24, 27), QPointF(24, 13)]))
        p.drawRect(QRectF(13.5, 18, 5, 9))
    elif name == "chart":
        p.setPen(_pen(color, 2.2))
        p.drawPolyline(QPolygonF([QPointF(4, 4), QPointF(4, 28), QPointF(29, 28)]))
        p.drawPolyline(QPolygonF([QPointF(7, 22), QPointF(13, 14), QPointF(18, 19), QPointF(27, 7)]))
        p.drawPolyline(QPolygonF([QPointF(22, 7), QPointF(27, 7), QPointF(27, 12)]))
    elif name == "rainbow":
        _rainbow_ring(p)
    elif name == "link":
        p.setPen(_pen(color, 3))
        p.setBrush(Qt.NoBrush)
        for dx in (0, 9):
            p.save()
            p.translate(7 + dx, 21 - dx)
            p.rotate(-45)
            p.drawRoundedRect(QRectF(-7, -4, 14, 8), 4, 4)
            p.restore()
    elif name == "refresh":
        p.setPen(_pen(color, 2.4))
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(6, 6, 20, 20), 100 * 16, 290 * 16)
        p.drawPolyline(QPolygonF([QPointF(6, 5), QPointF(12, 7), QPointF(9, 12)]))
    elif name == "gear":
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.translate(16, 16)
        for i in range(8):
            p.save()
            p.rotate(i * 45)
            p.drawRoundedRect(QRectF(-3, -14, 6, 7), 1.5, 1.5)
            p.restore()
        p.drawEllipse(QPointF(0, 0), 10, 10)
        p.setBrush(QColor(BG))
        p.drawEllipse(QPointF(0, 0), 4, 4)
    elif name == "chip":
        p.setPen(_pen(color, 1.8))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(8, 8, 16, 16), 2, 2)
        p.drawRect(QRectF(12.5, 12.5, 7, 7))
        for k in (11, 16, 21):
            for a, b in (((k, 3), (k, 8)), ((k, 24), (k, 29)), ((3, k), (8, k)), ((24, k), (29, k))):
                p.drawLine(QPointF(*a), QPointF(*b))
    elif name == "gpu":
        p.setPen(_pen(color, 1.8))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(3, 9, 26, 14), 2, 2)
        p.drawEllipse(QPointF(11, 16), 4.5, 4.5)
        p.drawEllipse(QPointF(22, 16), 4.5, 4.5)
        p.drawLine(QPointF(6, 23), QPointF(6, 27))
        p.drawLine(QPointF(6, 27), QPointF(18, 27))
    elif name == "ram":
        p.setPen(_pen("#9BE36B", 1.6))
        p.setBrush(QColor("#1D3A1C"))
        p.drawRoundedRect(QRectF(3, 10, 26, 12), 1.5, 1.5)
        p.setBrush(QColor("#E3C34F"))
        p.setPen(Qt.NoPen)
        for i in range(5):
            p.drawRect(QRectF(5.5 + i * 4.6, 12.5, 3, 5))
        p.setBrush(QColor("#E3C34F"))
        for i in range(9):
            p.drawRect(QRectF(4.5 + i * 2.7, 22, 1.4, 3))
    elif name == "monitor":
        p.setPen(_pen(color, 1.8))
        p.setBrush(QColor("#0D3E7A"))
        p.drawRoundedRect(QRectF(4, 6, 24, 16), 2, 2)
        p.drawLine(QPointF(16, 22), QPointF(16, 26))
        p.drawLine(QPointF(10, 27), QPointF(22, 27))
    elif name == "leds":
        p.setPen(_pen(color, 1.6))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(3, 8, 26, 16), 2, 2)
        p.setPen(Qt.NoPen)
        for i, col in enumerate(("#4FC3FF", "#4FC3FF", "#4FC3FF", "#4FC3FF")):
            p.setBrush(QColor(col))
            p.drawRect(QRectF(6 + i * 5.5, 12, 3.5, 3.5))
            p.drawRect(QRectF(6 + i * 5.5, 17, 3.5, 3.5))
    elif name == "fan":
        _fan(p, color)
    elif name == "thermo_cold":
        _thermo(p, "#5AA9FF")
    elif name == "thermo_hot":
        _thermo(p, ORANGE)
    elif name == "sparkle":
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        for cx, cy, r in ((13, 17, 9), (25, 7, 4.5), (25, 25, 3.5)):
            path = QPainterPath()
            path.moveTo(cx, cy - r)
            path.quadTo(cx, cy, cx + r, cy)
            path.quadTo(cx, cy, cx, cy + r)
            path.quadTo(cx, cy, cx - r, cy)
            path.quadTo(cx, cy, cx, cy - r)
            p.drawPath(path)
    elif name == "info":
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(ACCENT))
        p.drawEllipse(QPointF(16, 16), 13, 13)
        p.setBrush(QColor("white"))
        p.drawEllipse(QPointF(16, 9.5), 2, 2)
        p.drawRoundedRect(QRectF(14.3, 13, 3.4, 11), 1.5, 1.5)
    elif name == "check":
        p.setPen(_pen(color, 3))
        p.drawPolyline(QPolygonF([QPointF(6, 17), QPointF(13, 24), QPointF(27, 8)]))
    elif name == "signal":
        p.setPen(_pen(color, 2))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(16, 16), 2.5, 2.5)
        for r in (7, 12):
            p.drawArc(QRectF(16 - r, 16 - r, 2 * r, 2 * r), -40 * 16, 80 * 16)
            p.drawArc(QRectF(16 - r, 16 - r, 2 * r, 2 * r), 140 * 16, 80 * 16)
    elif name == "screen":
        p.setPen(_pen(color, 1.8))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(3, 6, 26, 17), 2, 2)
        p.drawPolyline(QPolygonF([QPointF(7, 18), QPointF(12, 13), QPointF(16, 16), QPointF(22, 10), QPointF(25, 12)]))
        p.drawLine(QPointF(11, 27), QPointF(21, 27))
    elif name == "flame":
        g = QLinearGradient(16, 4, 16, 28)
        g.setColorAt(0, QColor("#FFD000"))
        g.setColorAt(1, QColor("#FF3B00"))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(g))
        path = QPainterPath()
        path.moveTo(16, 3)
        path.cubicTo(26, 13, 25, 21, 21, 25)
        path.cubicTo(18, 29, 13, 29, 10, 25)
        path.cubicTo(7, 21, 8, 15, 12, 11)
        path.cubicTo(12, 15, 14, 16, 16, 15)
        path.cubicTo(15, 10, 15, 7, 16, 3)
        p.drawPath(path)
    elif name == "breath":
        for r, a in ((12, 70), (8, 150), (4.5, 255)):
            col = QColor(color)
            col.setAlpha(a)
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawEllipse(QPointF(16, 16), r, r)
    elif name == "dot":
        halo = QColor(color)
        halo.setAlpha(70)
        p.setPen(Qt.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QPointF(16, 16), 14, 14)
        p.setBrush(c)
        p.drawEllipse(QPointF(16, 16), 10, 10)
    elif name == "off":
        p.setPen(_pen(MUTED, 2.4))
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(7, 8, 18, 18), 125 * 16, 290 * 16)
        p.drawLine(QPointF(16, 4), QPointF(16, 15))
    elif name == "static":
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(QRectF(6, 6, 20, 20), 5, 5)
    elif name == "comet":
        g = QLinearGradient(4, 26, 26, 6)
        g.setColorAt(0, QColor(0, 0, 0, 0))
        g.setColorAt(1, QColor(color))
        p.setPen(QPen(QBrush(g), 5, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(5, 27), QPointF(22, 10))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("white"))
        p.drawEllipse(QPointF(23, 9), 4, 4)
    elif name == "twinkle":
        p.setPen(Qt.NoPen)
        for (x, y, r), col in zip(((9, 10, 3), (22, 8, 2), (20, 21, 4), (8, 23, 2)),
                                  ("#FFFFFF", ACCENT_LIGHT, "#FFFFFF", ACCENT_LIGHT)):
            p.setBrush(QColor(col))
            p.drawEllipse(QPointF(x, y), r, r)
    elif name == "chip_hw":
        p.setPen(_pen(color, 1.8))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(6, 6, 20, 20), 3, 3)
        p.setFont(p.font())
        p.drawText(QRectF(6, 6, 20, 20), Qt.AlignCenter, "HW")
    p.end()
    return QIcon(pm)


EFFECT_ICONS = {
    "Niet aansturen": "off", "Uit": "off", "Statisch": "static", "Ademen": "breath",
    "Puls (2 kleuren)": "breath", "Kleurwissel": "rainbow", "Regenboog": "rainbow",
    "Regenboog-golf": "rainbow", "Komeet": "comet", "Fonkelen": "twinkle", "Vuur": "flame",
    "Temperatuur": "thermo_hot", "Hardware-modus": "chip_hw", "Zoals apparaat": "fan",
}
DEVICE_ICONS = {"MOTHERBOARD": "chip", "GPU": "gpu", "DRAM": "ram", "LEDSTRIP": "leds",
                "COOLER": "fan", "FAN": "fan"}

_cache = {}


def icon(name, color=ACCENT_LIGHT):
    key = (name, color)
    if key not in _cache:
        _cache[key] = make_icon(name, color)
    return _cache[key]


# ------------------------------------------------------------------ widgets

class Stripes(QWidget):
    """Schuine strepen als decoratie (rechtsboven blauw, rechtsonder oranje)."""

    def __init__(self, color=ACCENT, count=5, w=150, h=44, parent=None):
        super().__init__(parent)
        self.color, self.count = QColor(color), count
        self.setFixedSize(w, h)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        h, step, bw = self.height(), self.width() / (self.count + 1.5), self.width() / (self.count + 1.5) * 0.55
        for i in range(self.count):
            x = i * step + h * 0.35
            col = QColor(self.color)
            col.setAlpha(110 + int(145 * i / max(1, self.count - 1)))
            p.setBrush(col)
            p.setPen(Qt.NoPen)
            p.drawPolygon(QPolygonF([QPointF(x + h * 0.5, 0), QPointF(x + h * 0.5 + bw, 0),
                                     QPointF(x + bw, h), QPointF(x, h)]))
        p.end()


class Section(QFrame):
    """Paneel met kopregel (icoon + titel) en een inhoud-gebied."""

    def __init__(self, title, icon_name, parent=None):
        super().__init__(parent)
        self.setObjectName("section")
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        head = QFrame()
        head.setObjectName("sectionHead")
        head.setSizePolicy(head.sizePolicy().horizontalPolicy(), QSizePolicy.Fixed)
        hl = QHBoxLayout(head)
        hl.setContentsMargins(12, 8, 12, 8)
        ic = QLabel()
        ic.setPixmap(icon(icon_name).pixmap(QSize(22, 22)))
        tl = QLabel(title)
        f = tl.font()
        f.setPointSizeF(11)
        f.setBold(True)
        tl.setFont(f)
        hl.addWidget(ic)
        hl.addWidget(tl, 1)
        v.addWidget(head)
        self.body = QWidget()
        v.addWidget(self.body, 1)


class InfoBox(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("info")
        h = QHBoxLayout(self)
        h.setContentsMargins(12, 10, 12, 10)
        ic = QLabel()
        ic.setPixmap(icon("info").pixmap(QSize(26, 26)))
        ic.setAlignment(Qt.AlignTop)
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setObjectName("muted")
        h.addWidget(ic)
        h.addWidget(self.text, 1)

    def setText(self, t):
        self.text.setText(t)
        self.setVisible(bool(t))


class StatusItem(QWidget):
    def __init__(self, icon_name, parent=None):
        super().__init__(parent)
        h = QHBoxLayout(self)
        h.setContentsMargins(10, 4, 10, 4)
        ic = QLabel()
        ic.setPixmap(icon(icon_name).pixmap(QSize(20, 20)))
        self.label = QLabel()
        h.addWidget(ic)
        h.addWidget(self.label)

    def setText(self, t):
        self.label.setText(t)


def vsep():
    s = QFrame()
    s.setFrameShape(QFrame.VLine)
    s.setStyleSheet("color: #2A4E7E;")
    return s


def gradient_pixmap(stops, color_fn, width=640, height=46):
    """Kleurbalk met streepjes en temperatuurlabels eronder."""
    st = sorted(stops, key=lambda s: s[0])
    lo, hi = st[0][0] - 8, st[-1][0] + 8
    pm = QPixmap(width, height)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    bar_h = 24
    for x in range(width):
        temp = lo + (hi - lo) * x / (width - 1)
        p.setPen(QColor(*color_fn(temp, st)))
        p.drawLine(x, 0, x, bar_h)
    f = p.font()
    f.setPointSizeF(10)
    f.setBold(True)
    p.setFont(f)
    for t, _c in st:
        x = int((t - lo) / (hi - lo) * (width - 1))
        p.setPen(QPen(QColor(255, 255, 255, 120), 1))
        p.drawLine(x, 0, x, bar_h)
        p.setPen(QColor(TEXT))
        p.drawText(QRectF(x - 30, bar_h + 2, 60, height - bar_h - 2), Qt.AlignCenter, f"{t}°")
    p.end()
    return pm


class GradientBar(QWidget):
    """Temperatuurbalk die de volle breedte gebruikt en meeschaalt."""

    def __init__(self, color_fn, parent=None):
        super().__init__(parent)
        self.color_fn = color_fn
        self.stops = []
        self.setMinimumHeight(48)

    def set_stops(self, stops):
        self.stops = [list(s) for s in stops]
        self.update()

    def paintEvent(self, _):
        if not self.stops:
            return
        pm = gradient_pixmap(self.stops, self.color_fn, max(50, self.width()), self.height())
        p = QPainter(self)
        p.drawPixmap(0, 0, pm)
        p.end()


def status_dot(color):
    return icon("dot", color).pixmap(QSize(26, 26))


def text_glow(label, color=ACCENT_LIGHT, radius=18):
    """Gloeiende tekst (voor titels)."""
    eff = QGraphicsDropShadowEffect(label)
    eff.setColor(QColor(color))
    eff.setBlurRadius(radius)
    eff.setOffset(0, 0)
    label.setGraphicsEffect(eff)


__all__ = ["QSS", "GlowRoot", "text_glow", "stylesheet", "GradientBar", "glow", "icon", "EFFECT_ICONS", "DEVICE_ICONS", "Stripes", "Section", "InfoBox",
           "StatusItem", "vsep", "gradient_pixmap", "status_dot", "ACCENT", "ORANGE", "GREEN", "MUTED"]
