"""A short report drawn from this Windows session and the local reminder book."""
from datetime import datetime
import json
import math

import psutil
from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import QDialog, QVBoxLayout

from .widgets import button, label, row
from .live_desk import CAMERAS

WEATHER_CITIES = ("istanbul", "helsinki", "tokyo")


def weather_summary(payload, fa):
    readings = json.loads(payload)
    if not isinstance(readings, list) or len(readings) != len(WEATHER_CITIES):
        raise ValueError("Missing city readings")
    lines = []
    for code, reading in zip(WEATHER_CITIES, readings):
        city = CAMERAS[code]
        current = reading["current"]
        value = current["temperature_2m"]
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError("Invalid temperature")
        stamp = datetime.fromisoformat(current["time"]).strftime("%Y-%m-%d %H:%M")
        lines.append((city[0 if fa else 1], f"{value:g}", stamp))
    degree = "درجه" if fa else "degrees Celsius"
    spoken = ". ".join(f"{name} {value} {degree}" for name, value, _ in lines)
    display = "\n".join(f"{name}   {value} °C   ·   {stamp} UTC" for name, value, stamp in lines)
    return display, spoken


def snapshot(memory, fa, detailed):
    ram = psutil.virtual_memory()
    cpu = round(psutil.cpu_percent())
    battery = psutil.sensors_battery()
    records = memory.reminders()
    next_item = next((r for r in records if r[4] or r[5] or r[2]), None)
    reminder = "یادآوری در پیش نیست." if fa else "No upcoming reminders."
    if next_item:
        _, title, due, _, pending, snooze = next_item
        when = (pending or snooze or due).replace("T", " ")[:16]
        reminder = f"{title} · {when}"
    system = f"رم {ram.percent:g}٪" if fa else f"Memory {ram.percent:g}%"
    if battery is not None:
        percent = round(battery.percent)
        system += f" · باتری {percent}٪" if fa else f" · Battery {percent}%"
    if detailed:
        free = ram.available / 1024**3
        system += (f" · پردازنده {cpu}٪ · رم آزاد {free:.1f} گیگابایت" if fa else
                   f" · CPU {cpu}% · {free:.1f} GB of memory available")
    return reminder, system


class Briefing(QDialog):
    def __init__(self, owner):
        super().__init__(owner, Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.resize(365, 200)
        layout = QVBoxLayout(self)
        self.heading, self.time = label("", "aiState"), label("", "tiny")
        layout.addLayout(row(self.heading, None, self.time))
        self.next_title, self.next_item = label("", "tiny"), label("")
        self.system_title, self.system = label("", "tiny"), label("")
        for field in (self.next_title, self.next_item, self.system_title, self.system):
            field.setWordWrap(True)
            layout.addWidget(field)
        self.dismiss = button("", self.hide)
        self.weather_button = button("", self.open_weather)
        layout.addLayout(row(self.weather_button, None, self.dismiss))
        self.timeout = QTimer(self, singleShot=True, interval=30000)
        self.timeout.timeout.connect(self.hide)
        self.network = self.reply = None

    def prepare(self, fa, title):
        self.cancel_weather()
        self.setLayoutDirection(Qt.RightToLeft if fa else Qt.LeftToRight)
        self.setWindowTitle(title)
        self.heading.setText(self.windowTitle())
        self.time.setText(datetime.now().strftime("%H:%M"))
        self.dismiss.setText("بستن" if fa else "Close")

    def position_and_show(self):
        self.adjustSize()
        ring = self.parentWidget().mini
        screen = ring.screen().availableGeometry()
        point = ring.frameGeometry() if ring.isVisible() else screen
        self.move(max(screen.left(), min(point.right() - self.width(), screen.right() - self.width())),
                  max(screen.top(), point.bottom() - self.height() - (ring.height() + 12 if ring.isVisible() else 18)))
        self.show()
        self.timeout.start()

    def present(self, memory, fa, detailed):
        self.prepare(fa, "گزارش من" if fa else "My briefing")
        self.weather_button.setText("هوای شهرها · آنلاین" if fa else "City weather · online")
        self.weather_button.show()
        self.next_title.setText("یادآور بعدی" if fa else "Next reminder")
        self.system_title.setText("وضعیت لپ‌تاپ" if fa else "System")
        reminder, system = snapshot(memory, fa, detailed)
        self.next_item.setText(reminder)
        self.system.setTextFormat(Qt.PlainText)
        self.system.setText(system)
        self.position_and_show()
        return self.next_title.text() + " · " + reminder + ". " + system

    def cancel_weather(self):
        reply, self.reply = self.reply, None
        if reply is not None:
            reply.abort()

    def hideEvent(self, event):
        self.cancel_weather()
        super().hideEvent(event)

    def open_weather(self):
        owner = self.parentWidget()
        fa = self.layoutDirection() == Qt.RightToLeft
        owner.show_briefing(owner.planner.plan("گزارش آب و هوای شهرها" if fa else "city weather report"))

    def weather(self, fa, announce, *, online):
        self.prepare(fa, "آب‌وهوای شهرها" if fa else "World weather")
        self.weather_button.hide()
        self.next_title.setText("دمای هوا" if fa else "Air temperature")
        message = "در حال دریافت آب‌وهوا…" if fa else "Getting weather…"
        if not online:
            message = "آب‌وهوا در حالت نمایشی غیرفعال است." if fa else "Weather is offline in demo mode."
        self.next_item.setText(message)
        self.system_title.setText("منبع" if fa else "Source")
        self.system.setTextFormat(Qt.RichText)
        self.system.setText('<a href="https://open-meteo.com/">Open-Meteo</a> · CC BY 4.0')
        self.system.setOpenExternalLinks(True)
        self.position_and_show()
        if not online:
            return message
        if self.network is None:
            self.network = QNetworkAccessManager(self)
        latitudes, longitudes = zip(*(CAMERAS[code][5] for code in WEATHER_CITIES))
        coordinates = "latitude=" + ",".join(map(str, latitudes)) + "&longitude=" + ",".join(map(str, longitudes))
        req = QNetworkRequest(QUrl("https://api.open-meteo.com/v1/forecast?" + coordinates + "&current=temperature_2m&timezone=GMT"))
        req.setTransferTimeout(10000)
        job = self.reply = self.network.get(req)
        limit = 16384
        job.setReadBufferSize(limit + 1)
        watchdog = QTimer(job, interval=12000, singleShot=True)
        watchdog.timeout.connect(job.abort)
        job.readyRead.connect(lambda: job.abort() if job.bytesAvailable() > limit else None)

        def finish():
            job.deleteLater()
            if self.reply is not job:
                return
            self.reply = None
            watchdog.stop()
            text = "گزارش آب‌وهوا در دسترس نیست." if fa else "Weather is unavailable."
            display = text
            if job.error() == QNetworkReply.NoError:
                try:
                    display, text = weather_summary(bytes(job.read(limit)), fa)
                except (KeyError, TypeError, ValueError):
                    pass
            self.next_item.setText(display)
            self.position_and_show()
            announce(text)
        job.finished.connect(finish)
        watchdog.start()
        return message
