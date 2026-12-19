"""Static while idle. Only redraw at 24 fps during short interactions."""
import math
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget


class Orb(QWidget):
    clicked = Signal()

    def __init__(self, size=144, floating=False):
        flags = (Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint) if floating else Qt.Widget
        super().__init__(None, flags)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(size, size)
        self.floating = floating
        self.audio_state = "idle"
        self.setCursor(Qt.PointingHandCursor)
        self.motion = True
        self.error = False
        self.angle = 0
        self._drag = None
        self.timer = QTimer(self, interval=42)
        self.timer.timeout.connect(self.tick)
        self.stopper = QTimer(self, singleShot=True, interval=1050)
        self.stopper.timeout.connect(self.rest)

    def pulse(self, error=False):
        self.error = error
        self.stopper.start()
        if self.motion and self.isVisible():
            self.timer.start()
        self.update()

    def rest(self):
        self.timer.stop()
        self.error = False
        self.angle = 0
        self.update()

    def tick(self):
        self.angle = (self.angle + 6) % 360
        self.update()

    def hideEvent(self, event):
        self.rest()
        super().hideEvent(event)

    def mousePressEvent(self, event):
        self.start = event.globalPosition().toPoint()
        self._drag = self.start - self.pos()

    def mouseMoveEvent(self, event):
        if self.floating and self._drag is not None:
            self.move(event.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, event):
        if self._drag is not None and (event.globalPosition().toPoint() - self.start).manhattanLength() < 6:
            self.clicked.emit()
        self._drag = None

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(self.width()/160, self.height()/160)
        p.translate(80, 80)
        colors = {"listening": "#70ff95", "armed": "#ffc15c", "speaking": "#74baff",
                  "decoding": "#cc9cff", "error": "#ff8077"}
        accent = QColor("#ff8077" if self.error else colors.get(self.audio_state, "#66f3ec"))
        blue = QColor("#4591ff")
        glow = QRadialGradient(0, 0, 80)
        for pos, color in [(0, "#3a88aa"), (.38, "#113451"), (.72, "#0c1d30"), (1, "#000b192b")]:
            glow.setColorAt(pos, QColor(color))
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QPointF(), 80, 80)
        p.setBrush(Qt.NoBrush)
        p.rotate(self.angle)
        for i in range(72):
            p.setPen(QPen(accent if i % 6 == 0 else QColor("#305577"), 1.4))
            p.drawLine(0, -69, 0, -63 if i % 6 == 0 else -66)
            p.rotate(5)
        for r, width, count, length, start, color in [
            (59, 1, 1, 360, 0, QColor("#315d7b")), (56, 3, 3, 76, 20, blue),
            (50, 2, 4, 61, 0, accent), (42, 1, 2, 156, 14, QColor("#397997")),
            (36, 4, 3, 94, -self.angle*2, accent), (29, 1, 1, 360, 0, blue)]:
            p.setPen(QPen(color, width))
            for i in range(count):
                p.drawArc(QRectF(-r, -r, r*2, r*2), (start+360*i//count)*16, length*16)
        p.setPen(Qt.NoPen)
        radius = 24 + 3 * math.sin(math.radians(self.angle * 3))
        core = QRadialGradient(0, 0, radius)
        core.setColorAt(0, QColor("#ffffff"))
        core.setColorAt(.38, accent)
        core.setColorAt(1, QColor("#0022fafa"))
        p.setBrush(core)
        p.drawEllipse(QPointF(), radius, radius)
        p.end()
