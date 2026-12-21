"""Personal settings with a draft preview and an opt-in local render comparison."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QDialog, QFormLayout, QFrame, QGridLayout,
                               QHBoxLayout, QVBoxLayout, QWidget, QSpinBox)

import psutil

from . import personal
from .language import current, tr
from .orb import Orb, STATES, caption
from .widgets import label, button, combo, row, line


def hint(text):
    w = label(text, "tiny")
    w.setWordWrap(True)
    return w


def power_choices():
    return [("normal", tr("Normal", "معمولی")), ("battery", tr("Battery saver", "کم‌مصرف")),
            ("game", tr("Gaming", "بازی"))]


class RenderCheck(QDialog):
    """Measure the same visible preview at three frame limits, without changing the profile."""
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(tr("Compare ring modes", "مقایسهٔ حالت‌های حلقه"))
        self.resize(565, 380)
        self.modes = power_choices()
        self.index = -1
        self.delay = QTimer(self, singleShot=True, interval=4000)
        self.delay.timeout.connect(self.advance)
        self.sample = Orb(136)
        self.sample.setCursor(Qt.ArrowCursor)
        self.sample.set_state("thinking")
        self.process = psutil.Process()
        layout = QVBoxLayout(self)
        self.title = label(tr("Ring performance", "عملکرد حلقه"), "hello")
        layout.addWidget(self.title)
        layout.addWidget(hint(tr(
            "Three 4-second samples of a simulated busy ring. CPU is relative to one logical core. "
            "RAM is the current Jarvis process RSS. Other activity can affect both. No voice or model is started.",
            "سه نمونهٔ ۴ ثانیه‌ای از یک حلقهٔ آزمایشی فعال. مصرف پردازنده نسبت به یک هستهٔ منطقی و رم برای فرایند "
            "جارویس است. کارهای هم‌زمان روی اعداد اثر می‌گذارند. میکروفن و مدل به کار نمی‌افتند.")))
        layout.addWidget(self.sample, 0, Qt.AlignCenter)
        table = QGridLayout()
        for i, text in enumerate([tr("Mode", "حالت"), "CPU", "RAM", tr("Repaints", "بازترسیم")]):
            table.addWidget(label(text, "tiny"), 0, i, Qt.AlignCenter)
        self.cells = []
        for j, (_, name) in enumerate(self.modes, 1):
            table.addWidget(label(name), j, 0, Qt.AlignCenter)
            cells = [label("—", "aiState") for _ in range(3)]
            self.cells.append(cells)
            for i, cell in enumerate(cells, 1):
                cell.setLayoutDirection(Qt.LeftToRight)
                table.addWidget(cell, j, i, Qt.AlignCenter)
        layout.addLayout(table)
        layout.addLayout(row(None, button(tr("Close", "بستن"), self.reject)))
        self.finished.connect(self.delay.stop)

    def showEvent(self, event):
        super().showEvent(event)
        if self.index == -1:
            for cells in self.cells:
                for cell in cells:
                    cell.setText("—")
            self.advance()

    def hideEvent(self, event):
        self.delay.stop()
        self.sample.set_state("idle")
        if 0 <= self.index < len(self.modes):
            self.index = -1
        super().hideEvent(event)

    def advance(self):
        if not self.isVisible() or self.isMinimized() or self.index >= len(self.modes):
            return
        try:
            if self.index >= 0:
                cpu = self.process.cpu_percent(None)
                ram = self.process.memory_info().rss / 1048576
                results = [f"{cpu:.1f}%", f"{ram:.1f} MiB", str(self.sample.frames - self.before)]
                for cell, value in zip(self.cells[self.index], results):
                    cell.setText(value)
            self.index += 1
            if self.index == len(self.modes):
                self.sample.set_state("idle")
                self.title.setText(tr("Comparison complete", "مقایسه تمام شد"))
                return
            mode, name = self.modes[self.index]
            self.title.setText(f"{self.index+1} / 3   •   {name}")
            self.sample.apply({**personal.DEFAULTS, "motion": "yes", "power_mode": mode})
            self.sample.set_state("thinking")
            self.before = self.sample.frames
            self.process.cpu_percent(None)
            self.delay.start()
        except (OSError, psutil.Error):
            self.sample.set_state("idle")
            self.title.setText(tr("Measurement unavailable", "اندازه‌گیری ممکن نیست"))


class Personalization:
    def settings_tab(self, text):
        area = QWidget()
        self.settings_tabs.addTab(area, text)
        box = QVBoxLayout(area)
        box.setContentsMargins(18, 15, 18, 15)
        box.setSpacing(10)
        return box

    def personal_settings(self, prefs):
        tab = self.settings_tab(tr("Personality", "شخصیت"))
        self.assistant_name = line(tr("Jarvis by default", "پیش‌فرض جارویس"))
        self.assistant_name.setMaxLength(24)
        self.assistant_name.setText(prefs["assistant_name"])
        self.address_style = combo([("friendly", tr("Friendly", "صمیمی")), ("formal", tr("Formal", "رسمی")),
                                    ("brief", tr("Brief", "کوتاه"))])
        self.address_style.setCurrentIndex(self.address_style.findData(prefs["address_style"]))
        self.humor = QCheckBox(tr("Light humor in casual replies", "شوخی ملایم در پاسخ‌های روزمره"))
        self.humor.setChecked(prefs["humor"] == "yes")
        self.welcome = line(tr("Optional • Hi {name}, I'm {assistant}", "اختیاری • سلام {name}، من {assistant} هستم"))
        self.welcome.setMaxLength(80)
        self.welcome.setText(prefs["welcome"])
        self.start_view = combo([("assistant", tr("Assistant", "دستیار")), ("dashboard", tr("Dashboard", "داشبورد")),
                                 ("ring", tr("Floating ring", "حلقهٔ شناور")), ("hidden", tr("Tray only", "فقط کنار ساعت")),
                                 ("on-wake", tr("Ring on wake only", "نمایش حلقه فقط هنگام فراخوانی"))])
        self.start_view.setCurrentIndex(self.start_view.findData(prefs["start_view"]))
        form = QFormLayout()
        form.setVerticalSpacing(10)
        form.addRow(tr("Assistant name", "نام دستیار"), self.assistant_name)
        form.addRow(tr("Reply style", "لحن پاسخ"), self.address_style)
        form.addRow(tr("Greeting", "خوشامدگویی"), self.welcome)
        form.addRow(tr("Start in", "شروع برنامه"), self.start_view)
        tab.addLayout(form)
        tab.addWidget(self.humor)
        self.hello_preview = label("", "answer")
        self.hello_preview.setWordWrap(True)
        tab.addWidget(label(tr("Greeting preview", "پیش‌نمایش خوشامدگویی"), "tiny"))
        tab.addWidget(self.hello_preview)
        tab.addStretch()
        tab.addWidget(hint(tr(
            "Use {name} for your title or name and {assistant} for the assistant. A custom greeting replaces the default. "
            "Use a comma after a custom name in commands. The wake words are “Jarvis” and “Hey Jarvis”.",
            "در خوشامدگویی، {name} برای لقب یا نام شما و {assistant} برای نام دستیار است. متن دلخواه جای سلام پیش‌فرض را می‌گیرد. "
            "بعد از نام دلخواه در فرمان ویرگول بگذار. عبارت‌های بیدارباش «Jarvis» و «Hey Jarvis» هستند.")))
        tab.addWidget(hint(tr(
            "Regular local chat uses the assistant name and style. Your name and greeting stay in your profile.",
            "گفت‌وگوی عادی محلی از نام دستیار و لحن استفاده می‌کند. اسم کاربر و خوشامدگویی در پروفایل می‌مانند.")))
        for field in (self.name, self.title, self.assistant_name, self.welcome):
            field.textChanged.connect(self.preview_greeting)
        self.address_style.currentIndexChanged.connect(self.preview_greeting)
        self.humor.toggled.connect(self.preview_greeting)
        self.preview_greeting()
        self.ring_settings(prefs)

    def persona_draft(self):
        return dict(assistant_name=self.assistant_name.text().strip(), address_style=self.address_style.currentData(),
                    humor="yes" if self.humor.isChecked() else "no", welcome=self.welcome.text().strip(),
                    start_view=self.start_view.currentData())

    def preview_greeting(self, *_):
        draft = self.persona_draft()
        draft.update(name=self.name.text().strip(), title=self.title.text().strip())
        self.hello_preview.setText(personal.welcome(draft, current() == "fa", home=True)[:160])

    def ring_settings(self, prefs):
        tab = self.settings_tab(tr("Ring and power", "حلقه و مصرف"))
        grid = QHBoxLayout()
        grid.setSpacing(22)
        view = QFrame(objectName="box")
        view.setMinimumWidth(220)
        column = QVBoxLayout(view)
        column.setContentsMargins(16, 12, 16, 12)
        self.preview_ring = Orb()
        self.preview_ring.setCursor(Qt.ArrowCursor)
        self.preview_state = combo([(key, caption(key)) for key in STATES])
        column.addWidget(label(tr("Preview only", "فقط پیش‌نمایش"), "tiny"))
        column.addWidget(self.preview_ring, 1, Qt.AlignCenter)
        column.addWidget(self.preview_state)
        grid.addWidget(view)
        controls = QVBoxLayout()
        grid.addLayout(controls, 1)
        self.ring_color = prefs["ring_color"]
        self.color_btn = button("", self.choose_color)
        self.color_btn.setLayoutDirection(Qt.LeftToRight)
        self.ring_size = QSpinBox()
        self.ring_size.setRange(64, 180)
        self.ring_size.setSuffix(" px")
        self.ring_size.setValue(int(prefs["ring_size"]))
        self.ring_opacity = QSpinBox()
        self.ring_opacity.setRange(35, 100)
        self.ring_opacity.setSuffix(" %")
        self.ring_opacity.setValue(int(prefs["ring_opacity"]))
        self.power = combo(power_choices())
        self.power.setCurrentIndex(self.power.findData(prefs["power_mode"]))
        self.motion = QCheckBox(tr("Animate during activity", "حرکت حلقه هنگام فعالیت"))
        self.motion.setChecked(prefs["motion"] == "yes")
        self.reset_position = QCheckBox(tr("Reset position on save", "بازنشانی جای حلقه موقع ذخیره"))
        form = QFormLayout()
        form.setVerticalSpacing(9)
        form.addRow(tr("Idle color", "رنگ آماده"), self.color_btn)
        form.addRow(tr("Floating size", "اندازهٔ شناور"), self.ring_size)
        form.addRow(tr("Opacity", "شفافیت"), self.ring_opacity)
        form.addRow(tr("Mode", "حالت"), self.power)
        controls.addLayout(form)
        controls.addWidget(self.motion)
        controls.addWidget(self.reset_position)
        controls.addStretch()
        controls.addLayout(row(button(tr("Compare modes", "مقایسهٔ مصرف"), self.compare_power, "alert"),
                               button(tr("Defaults", "پیش‌فرض"), self.ring_defaults)))
        tab.addLayout(grid, 1)
        tab.addWidget(hint(tr(
            "Drag the floating ring to save its position. Active motion runs at up to 24 fps, 8 in Battery saver and zero in Gaming. "
            "Hidden rings stop animating. Microphone permissions never change with the power mode.",
            "برای ذخیرهٔ جای حلقهٔ شناور، آن را بکش. حرکت در حالت معمولی تا ۲۴ فریم در ثانیه، کم‌مصرف ۸ و بازی صفر است. "
            "حلقهٔ پنهان حرکت نمی‌کند. تغییر حالت مصرف روی مجوز میکروفن اثری ندارد.")))
        for field in (self.power, self.preview_state):
            field.currentIndexChanged.connect(self.update_preview)
        for field in (self.ring_size, self.ring_opacity):
            field.valueChanged.connect(self.update_preview)
        self.motion.toggled.connect(self.update_preview)
        self.update_preview()

    def ring_draft(self):
        return dict(ring_size=str(self.ring_size.value()), ring_opacity=str(self.ring_opacity.value()),
                    ring_color=self.ring_color, power_mode=self.power.currentData(),
                    motion="yes" if self.motion.isChecked() else "no")

    def choose_color(self):
        picked = QColorDialog.getColor(QColor(self.ring_color), self, tr("Idle ring color", "رنگ حلقه در حالت آماده"))
        if picked.isValid():
            self.ring_color = picked.name()
            self.update_preview()

    def update_preview(self, *_):
        self.preview_ring.apply(self.ring_draft(), preview=True)
        self.preview_ring.set_state(self.preview_state.currentData())
        self.color_btn.setText(self.ring_color.upper())
        self.color_btn.setStyleSheet("border-left: 18px solid " + self.ring_color)

    def ring_defaults(self):
        self.ring_color = personal.DEFAULTS["ring_color"]
        self.ring_size.setValue(88)
        self.ring_opacity.setValue(100)
        self.motion.setChecked(True)
        self.reset_position.setChecked(True)
        self.power.setCurrentIndex(0)
        self.preview_state.setCurrentIndex(0)
        self.update_preview()

    def compare_power(self):
        original = self.preview_ring.state
        self.preview_ring.set_state("idle")
        try:
            dialog = RenderCheck(self)
            dialog.exec()
            dialog.deleteLater()
        finally:
            self.preview_ring.set_state(original)
