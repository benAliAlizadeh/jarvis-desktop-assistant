"""State-driven ring. All positions are in Qt logical pixels."""
import math

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from .language import tr

STATES = {
    "idle": ("Ready", "آماده", None),
    "armed": ("Wake word on", "منتظر بیدارباش", "#ffc15c"),
    "listening": ("Listening", "در حال شنیدن", "#70f99e"),
    "thinking": ("Thinking", "در حال پردازش", "#c5a0ff"),
    "speaking": ("Speaking", "در حال صحبت", "#74baff"),
    "running": ("Running", "در حال اجرا", "#ffca73"),
    "error": ("Error", "خطا", "#ff847a"),
    "review": ("Check the ring or tray menu", "منوی حلقه یا کنار ساعت را بررسی کن", "#ff9fca"),
    "offline": ("Model offline", "مدل در دسترس نیست", "#a1b7cf"),
    "sleep": ("Asleep", "خواب", "#9da4d2"),
}
ACTIVE = {"listening", "thinking", "speaking", "running"}


def caption(state):
    return tr(*STATES[state][:2])


def locate(screens, primary, prefs, size):
    """Restore fractions of the usable travel, including left-of-primary desktops."""
    target = next((s for s in screens if prefs["ring_screen"] and s.name() == prefs["ring_screen"]), primary)
    rect = target.availableGeometry()
    x, y = max(0, rect.width()-size), max(0, rect.height()-size)
    if prefs["ring_x"] and prefs["ring_y"]:
        return rect.topLeft() + QPoint(round(int(prefs["ring_x"])*x/10000), round(int(prefs["ring_y"])*y/10000))
    return rect.topLeft() + QPoint(max(0, x-20), max(0, y-20))


def anchor(screens, point, size):
    def clamp(screen):
        r = screen.availableGeometry()
        return QPoint(max(r.left(), min(point.x(), r.right()+1-size)),
                      max(r.top(), min(point.y(), r.bottom()+1-size)))

    target = min(screens, key=lambda s: (point-clamp(s)).manhattanLength())
    rect = target.availableGeometry()
    offset = clamp(target)-rect.topLeft()
    return dict(ring_screen=target.name()[:160],
                ring_x=str(round(offset.x()*10000/max(1, rect.width()-size))),
                ring_y=str(round(offset.y()*10000/max(1, rect.height()-size))))


class Orb(QWidget):
    clicked = Signal()
    dropped = Signal()

    def __init__(self, size=144, floating=False):
        flags = (Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint) if floating else Qt.Widget
        super().__init__(None, flags)
        if floating:
            self.setWindowFlag(Qt.WindowDoesNotAcceptFocus)
            self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(size, size)
        self.floating = floating
        self.setCursor(Qt.PointingHandCursor)
        self.state, self.accent = "idle", "#66f3ec"
        self.setAccessibleName(caption(self.state))
        self.motion, self.power, self.alpha = True, "normal", 1.0
        self.angle = 0
        self.frames = 0
        self._drag = None
        self.timer = QTimer(self, interval=42)
        self.timer.timeout.connect(self.tick)
        self.stopper = QTimer(self, singleShot=True, interval=1050)
        self.stopper.timeout.connect(self.rest)

    def apply(self, prefs, *, preview=False):
        self.accent = prefs["ring_color"]
        self.motion = prefs["motion"] == "yes"
        self.power = prefs["power_mode"]
        if self.floating or preview:
            self.setFixedSize(int(prefs["ring_size"]), int(prefs["ring_size"]))
            self.alpha = int(prefs["ring_opacity"]) / 100
        self.timer.setInterval(125 if self.power == "battery" else 42)
        self.refresh()

    def set_state(self, state):
        if state != self.state:
            self.state = state
            self.setAccessibleName(caption(state))
            self.stopper.stop()
            self.angle = 0
            self.refresh()

    def can_animate(self):
        return self.motion and self.power != "game" and self.isVisible() and not self.window().isMinimized()

    def refresh(self):
        if not self.can_animate():
            self.stopper.stop()
            self.timer.stop()
            self.angle = 0
        elif self.state in ACTIVE or self.stopper.isActive():
            if not self.timer.isActive():
                self.timer.start()
        else:
            self.timer.stop()
        if self.isVisible():
            self.update()

    def pulse(self):
        if self.can_animate() and self.state == "idle":
            self.stopper.start()
            self.refresh()

    def rest(self):
        self.stopper.stop()
        self.angle = 0
        self.refresh()

    def tick(self):
        if not self.can_animate():
            self.refresh()
            return
        self.angle = (self.angle + (16 if self.power == "battery" else 6)) % 360
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def hideEvent(self, event):
        self.timer.stop()
        self.stopper.stop()
        self.angle = 0
        self._drag = None
        super().hideEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.start = event.globalPosition().toPoint()
            self._drag = self.start - self.pos()
            self._moved = False

    def mouseMoveEvent(self, event):
        if self.floating and self._drag is not None:
            point = event.globalPosition().toPoint()
            if self._moved or (point - self.start).manhattanLength() >= 6:
                self._moved = True
                self.move(point - self._drag)

    def mouseReleaseEvent(self, event):
        if self._drag is None or event.button() != Qt.LeftButton:
            return
        distance = (event.globalPosition().toPoint()-self.start).manhattanLength()
        self._drag = None
        if self._moved:
            self.dropped.emit()
        elif distance < 6:
            self.clicked.emit()

    def paintEvent(self, event):
        self.frames += 1
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(self.width()/160, self.height()/160)
        p.translate(80, 80)
        p.setOpacity(self.alpha)
        state = self.state
        accent = QColor(STATES[state][2] or self.accent)
        angle = self.angle
        glow = QRadialGradient(0, 0, 79)
        edge = QColor(accent)
        edge.setAlpha(45)
        glow.setColorAt(0, accent.darker(420))
        glow.setColorAt(.67, QColor("#0c213a"))
        glow.setColorAt(.83, edge)
        glow.setColorAt(1, QColor(0, 0, 0, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QPointF(), 79, 79)
        p.setBrush(Qt.NoBrush)
        p.save()
        p.rotate(angle)
        for i in range(60):
            p.setPen(QPen(accent if i % 5 == 0 else QColor("#41617c"), 1.4))
            p.drawLine(0, -71, 0, -65 if i % 5 == 0 else -68)
            p.rotate(6)
        for r, width, count, length, start, color in (
                (61, 1, 1, 360, 0, QColor("#375270")), (56, 3, 3, 88, 20, QColor("#5388ed")),
                (49, 2, 4, 64, 0, accent), (42, 1, 2, 156, 14, QColor("#487891")),
                (36, 3, 3, 92, -angle*2, accent)):
            p.setPen(QPen(color, width, Qt.SolidLine, Qt.RoundCap))
            for i in range(count):
                p.drawArc(QRectF(-r, -r, r*2, r*2), (start+360*i//count)*16, length*16)
        p.restore()
        p.setPen(QPen(accent, 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        if state in ("listening", "speaking"):
            for i in range(-3, 4):
                h = 4 + (15-abs(i)*3)*(1+math.cos(math.radians(angle*3 + i*67)))/2
                if state == "speaking":
                    h = 3 + (14-abs(i)*3)*(1+math.sin(math.radians(angle*4 + abs(i)*110)))/2
                p.drawLine(QPointF(i*6, -h), QPointF(i*6, h))
            if state == "speaking":
                p.drawArc(QRectF(-26, -26, 52, 52), -28*16, 56*16)
        elif state == "thinking":
            p.setPen(Qt.NoPen)
            p.setBrush(accent)
            for i in range(-1, 2):
                r = 3.6+1.5*math.cos(math.radians(angle*2+i*90))
                p.drawEllipse(QPointF(i*13, 0), r, r)
        elif state == "running":
            for x in (-10, 4):
                p.drawLine(x, -11, x+10, 0)
                p.drawLine(x+10, 0, x, 11)
        elif state == "sleep":
            moon = QPainterPath()
            moon.addEllipse(QPointF(), 18, 18)
            cut = QPainterPath()
            cut.addEllipse(QPointF(9, -7), 16, 16)
            p.fillPath(moon.subtracted(cut), accent)
        elif state == "offline":
            p.drawEllipse(QPointF(), 16, 16)
            p.drawLine(-16, 16, 16, -16)
        elif state == "error":
            p.drawLine(0, -15, 0, 4)
            p.drawPoint(0, 13)
        elif state == "review":
            p.drawText(QRectF(-18, -16, 36, 32), Qt.AlignCenter, "?")
        elif state == "armed":
            p.drawEllipse(QPointF(), 6, 6)
            for start in (-40, 140):
                p.drawArc(QRectF(-18, -18, 36, 36), 16*start, 80*16)
        else:
            p.setPen(Qt.NoPen)
            radius = 25 + 3*math.sin(math.radians(angle*3))
            core = QRadialGradient(0, 0, radius)
            core.setColorAt(0, QColor("#ffffff"))
            core.setColorAt(.38, accent)
            core.setColorAt(1, QColor(0, 0, 0, 0))
            p.setBrush(core)
            p.drawEllipse(QPointF(), radius, radius)
        p.end()
