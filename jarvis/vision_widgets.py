"""Pixel selection, request review and cancellable vision jobs."""
import json

from PySide6.QtCore import Qt, QPoint, QRect, QProcess, QTimer, QObject, Signal
from PySide6.QtGui import QImage, QPainter, QPen, QColor
from PySide6.QtWidgets import QDialog, QWidget, QVBoxLayout, QPlainTextEdit, QCheckBox
import psutil

from . import ROOT, vision
from .language import tr
from .widgets import label, row, button


def hint(message):
    w = label(message, "tiny")
    w.setWordWrap(True)
    return w


def review(parent, title, details, caution, sensitive=False):
    dialog = QDialog(parent)
    dialog.setLayoutDirection(parent.layoutDirection())
    dialog.setWindowTitle(title)
    dialog.resize(640, 410)
    box = QVBoxLayout(dialog)
    box.addWidget(label(title, "hello"))
    text = QPlainTextEdit()
    text.setReadOnly(True)
    text.setPlainText(details)
    box.addWidget(text)
    box.addWidget(hint(caution))
    yes = button(tr("Confirm once", "یک بار تأیید کن"), dialog.accept, "primary")
    yes.setAutoDefault(False)
    no = button(tr("Cancel", "لغو"), dialog.reject)
    no.setDefault(True)
    if sensitive:
        check = QCheckBox(tr("I checked the target and the effect of this action.",
                             "مقصد و اثر این کار را بررسی کردم."))
        box.addWidget(check)
        yes.setEnabled(False)
        check.toggled.connect(yes.setEnabled)
    box.addLayout(row(no, None, yes))
    no.setFocus()
    approved = dialog.exec() == QDialog.Accepted
    text.clear()
    dialog.deleteLater()
    return approved


class Canvas(QWidget):
    picked = Signal(QPoint)
    cropped = Signal(QRect)

    def __init__(self, selecting=False, *, crop_enabled=False):
        super().__init__()
        self.selecting = selecting
        self.crop_enabled = crop_enabled
        self.setMinimumSize(160, 110)
        self.image = QImage()
        self.begin = self.end = self.mark = None
        self.setCursor(Qt.CrossCursor if selecting or crop_enabled else Qt.ArrowCursor)

    def show_image(self, image):
        self.image = image
        self.begin = self.end = self.mark = None
        self.update()

    def frame(self):
        if self.image.isNull():
            return QRect()
        size = self.image.size().scaled(self.size(), Qt.KeepAspectRatio)
        return QRect((self.width() - size.width()) // 2, (self.height() - size.height()) // 2,
                     size.width(), size.height())

    def pixel(self, local):
        box = self.frame()
        if box.isEmpty():
            return None
        x = min(box.width()-1, max(0, local.x() - box.left()))
        y = min(box.height()-1, max(0, local.y() - box.top()))
        return QPoint(x*self.image.width() // box.width(), y*self.image.height() // box.height())

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#070f1a"))
        if self.image.isNull():
            painter.setPen(QColor("#93aec5"))
            painter.drawText(self.rect(), Qt.AlignCenter, tr("No image selected", "تصویری انتخاب نشده"))
            return
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        frame = self.frame()
        painter.drawImage(frame, self.image)
        if self.selecting or self.begin is not None:
            painter.fillRect(frame, QColor(0, 12, 24, 100))
            if self.begin is not None:
                area = self.selection_box(self.end)
                painter.save()
                painter.setClipRect(area)
                painter.drawImage(frame, self.image)
                painter.restore()
                painter.setPen(QPen(QColor("#60eedc"), 2))
                painter.drawRect(area.adjusted(0, 0, -1, -1))
            else:
                top = QRect(0, 0, self.width(), 46)
                painter.fillRect(top, QColor("#102139"))
                painter.setPen(QColor("#6cede0"))
                painter.drawText(top, Qt.AlignCenter, tr("Drag to select a region   •   Esc to cancel",
                                                         "برای انتخاب ناحیه بکش   •   لغو با Esc"))
        elif self.mark is not None:
            p = frame.topLeft() + QPoint(self.mark.x()*frame.width() // self.image.width(),
                                          self.mark.y()*frame.height() // self.image.height())
            for color, width in (("#071728", 5), ("#5effdc", 2)):
                painter.setPen(QPen(QColor(color), width))
                painter.drawEllipse(p, 9, 9)
                painter.drawLine(p.x()-14, p.y(), p.x()+14, p.y())
                painter.drawLine(p.x(), p.y()-14, p.x(), p.y()+14)

    def mousePressEvent(self, event):
        p = event.position().toPoint()
        if event.button() == Qt.LeftButton and self.frame().contains(p):
            if self.selecting or self.crop_enabled:
                self.begin = self.end = p
            else:
                self.picked.emit(self.pixel(p))
            self.update()

    def mouseMoveEvent(self, event):
        if self.begin is not None:
            self.end = event.position().toPoint()
            self.update()

    def selection_box(self, stop):
        # Normalize points before constructing the inclusive QRect, including reverse drags.
        start = self.begin
        return QRect(QPoint(min(start.x(), stop.x()), min(start.y(), stop.y())),
                     QPoint(max(start.x(), stop.x()), max(start.y(), stop.y()))).intersected(self.frame())

    def mouseReleaseEvent(self, event):
        if self.begin is None or event.button() != Qt.LeftButton:
            return
        box = self.selection_box(event.position().toPoint())
        self.begin = self.end = None
        self.update()
        if min(box.width(), box.height()) < 2:
            return
        # Cover the full last preview pixel, even on a downscaled high-DPI capture.
        frame = self.frame()
        x, y = box.right() + 1 - frame.left(), box.bottom() + 1 - frame.top()
        stop = QPoint((x * self.image.width() - 1) // frame.width(),
                      (y * self.image.height() - 1) // frame.height())
        area = QRect(self.pixel(box.topLeft()), stop)
        if area.width() >= 8 and area.height() >= 8:
            self.cropped.emit(area)


class Region(QDialog):
    def __init__(self, parent, image, screen):
        super().__init__(parent, Qt.Dialog | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setScreen(screen)
        self.setGeometry(screen.geometry())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.canvas = Canvas(True)
        layout.addWidget(self.canvas)
        self.canvas.show_image(image)
        self.selection = QImage()
        self.canvas.cropped.connect(self.choose)

    def choose(self, rect):
        self.selection = self.canvas.image.copy(rect)
        self.accept()


def terminal_pixels(gray):
    """Convert a single terminal pane to dark text on white without extra packages."""
    w, h = gray.width(), gray.height()
    # Sample original pixels, excluding row padding. The background dominates a terminal.
    data = gray.constBits()
    stride = gray.bytesPerLine()
    sample = sorted(data[y*stride+x] for y in range(0, h, max(1, h//64))
                    for x in range(0, w, max(1, w//64)))
    background = sample[len(sample)//2]
    dark = background < 128
    contrast = sample[-1] - background if dark else background - sample[0]
    # Keep thin anti-aliased strokes and punctuation while rejecting background noise.
    margin = min(48, max(1, contrast//3))
    if dark:
        table = bytes(0 if i >= background + margin else 255 for i in range(256))
    else:
        table = bytes(0 if i <= background - margin else 255 for i in range(256))
    for factor in (3, 2):
        if w*h*factor**2 <= vision.MAX_PIXELS:
            gray = gray.scaled(w*factor, h*factor, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            break
    return gray, bytes(gray.constBits()).translate(table)


def ocr_data(image, language):
    code = language == "code"
    if image.isNull() or (not code and language not in vision.LANGUAGES):
        raise ValueError
    if min(image.width(), image.height()) < 8 or image.width()*image.height() > vision.MAX_PIXELS:
        raise ValueError
    if code:
        gray, pixels = terminal_pixels(image.convertToFormat(QImage.Format_Grayscale8))
    else:
        if image.width() < 640 and image.height() < 200:
            image = image.scaled(image.size()*2, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        gray = image.convertToFormat(QImage.Format_Grayscale8)
        pixels = bytes(gray.constBits())
    return (dict(job="ocr", language="eng" if code else language, code=code,
                 width=gray.width(), height=gray.height(), stride=gray.bytesPerLine()), pixels)


class Worker(QObject):
    done = Signal(str, bytes)
    error = Signal(str, int)

    def __init__(self, parent):
        super().__init__(parent)
        self.proc = None
        self.task = ""
        self.buffer = bytearray()
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self.timeout)

    def start(self, options, data=b""):
        self.cancel()
        self.task = options["job"]
        if not vision.WORKER.is_file():
            self.error.emit(self.task, 2)
            return
        proc = self.proc = QProcess(self)
        proc.setWorkingDirectory(str(ROOT))
        proc.setStandardErrorFile(QProcess.nullDevice())
        proc.readyReadStandardOutput.connect(self.read)
        proc.finished.connect(self.finish)
        proc.errorOccurred.connect(self.problem)
        proc.start(str(vision.WORKER), ["-m", "jarvis.vision_worker"])
        if proc is self.proc:
            proc.write(json.dumps(options).encode("utf-8") + b"\n" + data)
            proc.closeWriteChannel()
            self.timer.start({"photo": 14000, "web": 35000, "ocr": 45000}[self.task])

    def drain(self):
        self.buffer.extend(bytes(self.proc.readAllStandardOutput()))
        if len(self.buffer) > (vision.MAX_PHOTO if self.task == "photo" else 4*vision.MAX_TEXT):
            self.fail(1)

    def read(self):
        if self.proc is not None and self.sender() is self.proc:
            self.drain()

    def problem(self, error):
        if self.proc is not None and self.sender() is self.proc:
            self.fail(1)

    def timeout(self):
        if self.proc is not None:
            self.fail(3)

    def fail(self, code):
        mode = self.task
        self.cancel()
        self.error.emit(mode, code)

    def finish(self, code, status):
        if self.proc is None or self.sender() is not self.proc:
            return
        self.drain()
        if self.proc is None:
            return
        if code or status != QProcess.NormalExit:
            self.fail(code or 1)
            return
        data, mode = bytes(self.buffer), self.task
        self.cancel()
        self.done.emit(mode, data)

    def cancel(self):
        self.timer.stop()
        self.buffer.clear()
        proc, self.proc = self.proc, None
        if proc is None:
            return
        if proc.state() != QProcess.NotRunning:
            if self.task == "web" and proc.processId():
                try:
                    children = psutil.Process(proc.processId()).children(recursive=True)
                except psutil.Error:
                    children = []
                for child in reversed(children):
                    try:
                        child.kill()
                    except psutil.Error:
                        pass
            proc.kill()
            proc.waitForFinished(1200)
        proc.deleteLater()
