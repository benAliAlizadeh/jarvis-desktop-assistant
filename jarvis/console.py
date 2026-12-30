"""Native artwork and controls for the command desk."""
from functools import lru_cache
import json
from math import cos, pi, radians, sin
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from .orb import Orb, STATES
from .widgets import label


class CommandStage(QFrame):
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        shape = QPainterPath()
        shape.addRoundedRect(rect, 18, 18)
        p.setClipPath(shape)
        gradient = QLinearGradient(0, 0, self.width(), self.height())
        gradient.setColorAt(0, QColor("#20243f"))
        gradient.setColorAt(.54, QColor("#192636"))
        gradient.setColorAt(1, QColor("#102b2f"))
        p.fillPath(shape, gradient)
        rtl = self.layoutDirection() == Qt.RightToLeft
        p.save()
        if not rtl:
            p.translate(self.width(), 0)
            p.scale(-1, 1)
        width = min(self.width() * .52, 400)
        h = self.height()
        for band in range(8):
            curve = QPainterPath()
            curve.moveTo(0, h * .77 + band * 3)
            curve.cubicTo(width * .27, h * .72 - band * 4, width * .5, h * .20 + band * 4, width, h * .65 + band * 2)
            p.setPen(QPen(QColor(122, 170, 204, 31 - band * 2), 1))
            p.drawPath(curve)
        p.restore()
        p.setPen(QPen(QColor("#384856"), 1))
        p.drawPath(shape)
        p.end()


class VoiceCore(Orb):
    """Use the same activity, motion and power settings as the floating ring."""
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(self.width() / 2, self.height() / 2)
        r = self.width() * .31
        color = QColor(STATES[self.state][2] or self.accent)
        glow = QRadialGradient(QPointF(0, 0), r * 1.58)
        for pos, alpha in ((0, 40), (.55, 46), (1, 0)):
            glow.setColorAt(pos, QColor(color.red(), color.green(), color.blue(), alpha))
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QPointF(), r * 1.58, r * 1.58)
        p.setBrush(Qt.NoBrush)
        tilt = radians(-25)
        phase = radians(self.angle)
        for belt in range(30):
            lat = (belt - 14.5) * pi / 32
            path = QPainterPath()
            for step in range(61):
                lon = step * pi / 30
                radial = r * (1 + .11 * sin(3 * lon + phase + 2.7 * lat) * cos(lat))
                x = radial * cos(lat) * cos(lon)
                y = radial * (.83 * sin(lat) + .33 * cos(lat) * sin(lon))
                point = QPointF(x * cos(tilt) - y * sin(tilt), x * sin(tilt) + y * cos(tilt))
                if step:
                    path.lineTo(point)
                else:
                    path.moveTo(point)
            ink = QColor.fromRgbF(.54, .57, .98, .63) if belt < 13 else QColor(color)
            ink.setAlpha(100 + int(90 * cos(lat)))
            p.setPen(QPen(ink, .95))
            p.drawPath(path)
        p.end()


@lru_cache(maxsize=1)
def globe_points():
    rows = json.loads(Path(__file__).with_name("globe_land.json").read_text(encoding="utf-8"))
    north = radians(40)
    points = []
    for lat, longitudes in rows.items():
        phi = radians(int(lat))
        for lon in longitudes:
            delta = radians(lon - 73)
            parallel = cos(phi) * cos(delta)
            if sin(north) * sin(phi) + cos(north) * parallel > 0:
                points.append(QPointF(cos(phi) * sin(delta), sin(north) * parallel - cos(north) * sin(phi)))
    return points


class ToolGlyph(QWidget):
    def __init__(self, kind):
        super().__init__()
        self.kind = kind
        self.setFixedSize(48, 48)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(24, 24)
        if self.kind == "cameras":
            p.setPen(QPen(QColor("#6dabae"), 1))
            p.drawEllipse(QPointF(), 19, 19)
            p.scale(18, 18)
            p.setPen(QPen(QColor("#7ce1d6"), .048))
            p.drawPoints(globe_points())
        elif self.kind == "weather":
            p.setPen(QPen(QColor("#f0bc79"), 1.5))
            p.drawEllipse(QPointF(5, -5), 8, 8)
            for i in range(6):
                a = i * pi / 3
                p.drawLine(QPointF(5 + 12*cos(a), -5 + 12*sin(a)), QPointF(5 + 15*cos(a), -5 + 15*sin(a)))
            cloud = QPainterPath(QPointF(-12, 9))
            cloud.cubicTo(-21, 9, -20, -2, -12, -3)
            cloud.cubicTo(-9, -12, 2, -11, 6, -3)
            cloud.cubicTo(17, -4, 19, 9, 8, 9)
            cloud.closeSubpath()
            p.setBrush(QColor("#253443"))
            p.setPen(QPen(QColor("#b6cfe4"), 1.7))
            p.drawPath(cloud)
        else:
            p.setPen(Qt.NoPen)
            for i, height in enumerate((9, 15, 13, 23, 31)):
                p.setBrush(QColor("#ae9ee9" if i < 4 else "#ded3ff"))
                p.drawRoundedRect(QRectF(-16 + i*7, 14-height, 4, height), 1.7, 1.7)
        p.end()


class CommandTile(QPushButton):
    def __init__(self, kind, title, detail, action):
        super().__init__()
        self.setObjectName("commandTile")
        self.setAccessibleName(title)
        self.setAccessibleDescription(detail)
        self.setCursor(Qt.PointingHandCursor)
        self.clicked.connect(action)
        box = QVBoxLayout(self)
        box.setContentsMargins(14, 8, 14, 12)
        box.setSpacing(2)
        top = QHBoxLayout()
        top.addWidget(ToolGlyph(kind))
        top.addStretch()
        box.addLayout(top)
        for text, style in ((title, "tileTitle"), (detail, "tileDetail")):
            field = label(text, style)
            field.setWordWrap(True)
            field.setAttribute(Qt.WA_TransparentForMouseEvents)
            box.addWidget(field)
