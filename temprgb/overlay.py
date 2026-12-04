"""Doorzichtige, klik-door overlay die altijd bovenop ligt.

Werkt boven spellen in (randloos) venstermodus. Exclusief fullscreen laat
Windows geen andere vensters over het spel tekenen; zet het spel dan op
'Borderless' / 'Venster volledig scherm' (geen merkbaar verschil in FPS op Win11).
"""
import os

from PySide6.QtCore import Qt, QTimer, QRectF
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QGuiApplication
from PySide6.QtWidgets import QWidget

if os.name == "nt":
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                    ctypes.c_int, ctypes.c_int, ctypes.c_uint]
    GWL_EXSTYLE = -20
    WS_EX_LAYERED = 0x00080000
    WS_EX_TRANSPARENT = 0x00000020
    WS_EX_TOOLWINDOW = 0x00000080
    WS_EX_NOACTIVATE = 0x08000000
    HWND_TOPMOST = wintypes.HWND(-1)
    SWP_FLAGS = 0x0001 | 0x0002 | 0x0010  # NOSIZE | NOMOVE | NOACTIVATE


class Overlay(QWidget):
    def __init__(self, cfg, row_provider):
        super().__init__(None)
        self.cfg = cfg                 # cfg["overlay"]
        self.rows_fn = row_provider    # -> list[(label, value_text, kleur_of_None)]
        self.rows = []
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                            | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.top_timer = QTimer(self)
        self.top_timer.timeout.connect(self._force_topmost)
        self.top_timer.start(2000)
        self.apply_settings()

    # ---------- instellingen ----------
    def apply_settings(self):
        c = self.cfg
        self.font = QFont(c.get("font_family", "Consolas"), int(c.get("font_size", 11)))
        self.font.setBold(True)
        self.timer.start(max(100, int(c.get("update_ms", 500))))
        self.refresh()

    # ---------- inhoud ----------
    def refresh(self):
        try:
            self.rows = self.rows_fn()
        except Exception as e:
            self.rows = [("fout", str(e)[:40], "#FF5050")]
        self._resize_and_place()
        self.update()

    def _resize_and_place(self):
        fm = QFontMetrics(self.font)
        pad, gap = 8, 14
        lw = max([fm.horizontalAdvance(r[0]) for r in self.rows] + [0])
        vw = max([fm.horizontalAdvance(r[1]) for r in self.rows] + [0])
        w = pad * 2 + lw + gap + vw
        h = pad * 2 + fm.height() * max(1, len(self.rows))
        if not self.rows:
            w = h = 1
        self._lw, self._pad, self._gap = lw, pad, gap
        screens = QGuiApplication.screens()
        idx = min(int(self.cfg.get("screen", 0)), len(screens) - 1)
        geo = screens[max(0, idx)].geometry()
        ox, oy = int(self.cfg.get("offset_x", 12)), int(self.cfg.get("offset_y", 12))
        corner = self.cfg.get("corner", "linksboven")
        x = geo.left() + ox if "links" in corner else geo.right() - w - ox + 1
        y = geo.top() + oy if "boven" in corner else geo.bottom() - h - oy + 1
        if (self.width(), self.height()) != (w, h):
            self.resize(w, h)
        if (self.x(), self.y()) != (x, y):
            self.move(x, y)

    def paintEvent(self, _):
        if not self.rows:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        bg = QColor(self.cfg.get("bg_color", "#000000"))
        bg.setAlpha(int(255 * int(self.cfg.get("bg_opacity", 55)) / 100))
        p.setBrush(bg)
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(self.rect()), 6, 6)
        p.setFont(self.font)
        fm = QFontMetrics(self.font)
        lab_col = QColor(self.cfg.get("label_color", "#7FB4FF"))
        txt_col = QColor(self.cfg.get("text_color", "#E6F1FF"))
        shadow = QColor(0, 0, 0, 200)
        y = self._pad + fm.ascent()
        for label, value, color in self.rows:
            for dx, col, x, text in ((1, shadow, self._pad, label),
                                     (1, shadow, self._pad + self._lw + self._gap, value)):
                p.setPen(col)
                p.drawText(x + dx, y + dx, text)
            p.setPen(lab_col)
            p.drawText(self._pad, y, label)
            p.setPen(QColor(color) if color else txt_col)
            p.drawText(self._pad + self._lw + self._gap, y, value)
            y += fm.height()
        p.end()

    # ---------- Windows: klik-door en altijd bovenop ----------
    def showEvent(self, e):
        super().showEvent(e)
        if os.name == "nt":
            hwnd = int(self.winId())
            st = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
            user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE,
                                  st | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)
            self._force_topmost()

    def _force_topmost(self):
        if os.name == "nt" and self.isVisible():
            user32.SetWindowPos(int(self.winId()), HWND_TOPMOST, 0, 0, 0, 0, SWP_FLAGS)
