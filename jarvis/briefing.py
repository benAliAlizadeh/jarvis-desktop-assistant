"""A short report drawn from this Windows session and the local reminder book."""
from datetime import datetime

import psutil
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QDialog, QVBoxLayout

from .widgets import button, label, row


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
        layout.addLayout(row(None, self.dismiss))
        self.timeout = QTimer(self, singleShot=True, interval=30000)
        self.timeout.timeout.connect(self.hide)

    def present(self, memory, fa, detailed):
        self.setLayoutDirection(Qt.RightToLeft if fa else Qt.LeftToRight)
        self.setWindowTitle("گزارش من" if fa else "My briefing")
        self.heading.setText(self.windowTitle())
        self.time.setText(datetime.now().strftime("%H:%M"))
        self.next_title.setText("یادآور بعدی" if fa else "Next reminder")
        self.system_title.setText("وضعیت لپ‌تاپ" if fa else "System")
        self.dismiss.setText("بستن" if fa else "Close")
        reminder, system = snapshot(memory, fa, detailed)
        self.next_item.setText(reminder)
        self.system.setText(system)
        self.adjustSize()
        ring = self.parentWidget().mini
        screen = ring.screen().availableGeometry()
        point = ring.frameGeometry() if ring.isVisible() else screen
        self.move(max(screen.left(), min(point.right() - self.width(), screen.right() - self.width())),
                  max(screen.top(), point.bottom() - self.height() - (ring.height() + 12 if ring.isVisible() else 18)))
        self.show()
        self.timeout.start()
        return self.next_title.text() + " · " + reminder + ". " + system
