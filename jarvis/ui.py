"""Bilingual desktop UI. Audio runs in a separate process."""
from .language import tr
import os
import subprocess
from pathlib import Path
from html import escape
from functools import partial

from PySide6.QtCore import QEvent, Qt, QThread, Signal, QTimer, QFileSystemWatcher
from PySide6.QtGui import QFont, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QPlainTextEdit, QButtonGroup, QCheckBox, QComboBox, QCompleter, QFileDialog, QFormLayout,
    QScrollArea, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu,
    QMessageBox, QPushButton, QStackedWidget, QTabWidget, QSystemTrayIcon, QVBoxLayout, QWidget,
)

from . import VERSION, windows, desktop
from .routines import VOLUME, CONTROLS, compile_steps, validate_name, preview
from .commands import Action, ENGINES, Planner, check_shortcut, search, open_name, strip_request
from .orb import Orb
from .console import CommandStage, CommandTile, VoiceCore
from . import personal
from .personal_ui import Personalization
from .dashboard import Dashboard
from .briefing import Briefing
from .live_desk import CAMERAS, LiveDesk
from .plugin_ui import PluginSettings


from .widgets import label, button, line, row, combo, ask
from .organizer import Organizer
from .voice_ui import Voice, input_turn
from .chat_ui import Chat
from .proposals import Proposals
from .language import current


class Inventory(QThread):
    ready = Signal(dict)

    def run(self):
        try:
            self.ready.emit(windows.discover())
        except OSError:
            self.ready.emit({})


from .media_ui import MediaControl


class Window(QWidget, MediaControl, Organizer, Voice, Chat, Proposals, Dashboard, Personalization, PluginSettings):
    def __init__(self, memory, scan=True, demo=False):
        super().__init__()
        self.memory = memory
        self.asleep = self.exiting = self.transient_mode = False
        self.media_job = None
        self.briefing_panel = None
        self.live_desk = None
        self.demo = demo
        self.native = os.name == "nt" and not demo and scan
        self.planner = Planner(memory)
        self.worker = None
        self.setObjectName("surface")
        self.setWindowTitle(f"JARVIS   /   {VERSION}")
        self.setLayoutDirection(Qt.RightToLeft if current() == "fa" else Qt.LeftToRight)
        self.resize(1080, 720)
        self.setMinimumSize(720, 500)
        frame = QHBoxLayout(self)
        frame.setContentsMargins(0, 0, 0, 0)
        frame.setSpacing(0)
        self.sidebar = QFrame(objectName="sidebar")
        self.sidebar.setFixedWidth(158)
        rail = QVBoxLayout(self.sidebar)
        rail.setContentsMargins(12, 24, 12, 16)
        rail.setSpacing(3)
        self.brand = label("JARVIS", "brand")
        rail.addWidget(self.brand)
        self.nav = QButtonGroup(self)
        self.compact_nav = QComboBox()
        self.compact_nav.setAccessibleName(tr("Navigation", "مسیرهای برنامه"))
        sections = (
            (tr("Workspace", "میز کار"), [(0, tr("Assistant", "دستیار")), (8, tr("Overview", "نمای کلی")),
                                          (5, tr("Notes & reminders", "یادداشت و یادآور"))]),
            (tr("Commands", "فرمان‌ها"), [(1, tr("Shortcuts", "میانبرها")), (3, tr("Routines", "روال‌ها"))]),
            (tr("Preferences", "ترجیحات"), [(2, tr("All settings", "همهٔ تنظیمات")), (6, tr("Voice & wake", "صدا و بیدارباش")),
                                          (4, tr("Windows", "ویندوز")), (7, tr("Local AI", "هوش محلی"))]))
        for heading, items in sections:
            rail.addSpacing(13)
            rail.addWidget(label(heading, "navGroup"))
            for index, title in items:
                b = button(title, partial(self.go, index), "nav")
                b.setCheckable(True)
                self.nav.addButton(b, index)
                rail.addWidget(b)
                if index in (4, 6, 7):
                    b.hide()
                self.compact_nav.addItem(heading + "  /  " + title, index)
        rail.addStretch()
        rail.addWidget(label("v" + VERSION, "tiny"))
        frame.addWidget(self.sidebar)
        layout = QVBoxLayout()
        layout.setContentsMargins(20, 16, 20, 12)
        layout.setSpacing(10)
        frame.addLayout(layout, 1)
        layout.addWidget(self.compact_nav)
        self.compact_nav.activated.connect(lambda i: self.go(self.compact_nav.itemData(i)))
        self.pages = QStackedWidget()
        layout.addWidget(self.pages, 1)
        self.home_page()
        self.shortcut_page()
        self.settings_page()
        self.routine_page()
        self.system_page()
        self.stop_button = button(tr("Stop routine • Esc", "توقف روال • Esc"), self.stop_flow, "danger")
        self.stop_button.hide()
        layout.addWidget(self.stop_button)
        QShortcut(QKeySequence("Escape"), self, activated=self.stop_current)
        self.status = label("", "tiny")
        self.status.setWordWrap(True)
        self.state_badge = label("", "aiState")
        self.activity_ring = Orb(32)
        self.activity_ring.setCursor(Qt.ArrowCursor)
        self.activity_ring.hide()
        layout.addLayout(row(self.status, None, self.activity_ring, self.state_badge))
        self.mini = Orb(88, True)
        self.mini.setToolTip(tr("Click to restore. Drag to move.", "برای بازگشت کلیک کن. برای جابه‌جایی بکش."))
        self.mini.clicked.connect(self.show_main)
        self.icon = QIcon(self.orb.grab())
        self.setWindowIcon(self.icon)
        self.tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(self.icon, self)
            self.tray.setToolTip("Jarvis")
            menu = QMenu(self)
            menu.addAction(tr("Open Jarvis", "باز کردن جارویس"), self.show_main)
            menu.addAction(tr("Floating ring", "حلقهٔ شناور"), self.show_mini)
            menu.addAction(tr("Ring on wake only", "حلقه فقط هنگام فراخوانی"), self.wait_for_call)
            menu.addAction(tr("Hide", "مخفی کردن"), self.hide_all)
            menu.addAction(tr("Stop current task", "توقف کار فعلی"), self.emergency_stop)
            menu.addSeparator()
            menu.addAction(tr("Quit", "خروج"), self.close)
            self.tray.setContextMenu(menu)
            self.tray.activated.connect(self.tray_click)
            self.tray.show()
        self.hide_button.setVisible(self.tray is not None)
        QShortcut(QKeySequence("Ctrl+L"), self, activated=lambda: self.go(0))
        self.organizer(layout)
        self.voice_page(layout)
        self.chat_page()
        self.dashboard_page()
        if self.tray:
            self.tray.messageClicked.connect(self.open_inbox)
        self.apply_prefs()
        self.refresh_list()
        self.go(0)
        if self.native:
            self.watch_menu()
        if scan:
            self.scan()

    def eventFilter(self, obj, event):
        return self.voice_event(obj, event)

    def page(self):
        widget = QWidget()
        scroll = QScrollArea()
        scroll.setObjectName("pageScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(widget)
        self.pages.addWidget(scroll)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 4, 0, 4)
        layout.setSpacing(12)
        return layout

    def home_page(self):
        page = self.page()
        page.addLayout(row(label(tr("Command desk", "میز فرمان"), "consoleTitle"), None,
                           button(tr("Settings", "تنظیمات"), lambda: self.go(2), "quiet")))
        card = CommandStage()
        inner = QHBoxLayout(card)
        inner.setContentsMargins(24, 10, 20, 10)
        self.orb = VoiceCore(128)
        self.orb.clicked.connect(self.show_mini)
        self.orb.setToolTip(tr("Floating mode", "حالت شناور"))
        info = QVBoxLayout()
        info.addStretch()
        self.console_state = label("", "consoleState")
        info.addWidget(self.console_state)
        self.greeting = label("", "consoleGreeting")
        self.greeting.setWordWrap(True)
        info.addWidget(self.greeting)
        self.answer = label(tr("Type a command or use the microphone.", "فرمانت را بنویس یا با میکروفن بگو."), "answer")
        self.answer.setWordWrap(True)
        self.answer.setAlignment((Qt.AlignRight if current() == "fa" else Qt.AlignLeft) | Qt.AlignAbsolute | Qt.AlignVCenter)
        self.answer.setTextInteractionFlags(Qt.TextSelectableByMouse)
        info.addWidget(self.answer)
        info.addStretch()
        inner.addLayout(info, 1)
        inner.addWidget(self.orb)
        self.chat_card(page, card)
        self.proposal_card()
        self.entry = line(tr("Try “open YouTube”", "مثلاً بنویس «یوتیوب رو باز کن»"))
        self.entry.setObjectName("entry")
        self.entry.setAlignment((Qt.AlignRight if current() == "fa" else Qt.AlignLeft) | Qt.AlignAbsolute)
        self.entry.returnPressed.connect(self.submit)
        run = button(tr("Run", "اجرا"), self.submit, "primary")
        run.setToolTip(tr("Enter runs commands first, then asks the local model if enabled.",
                          "Enter اول فرمان را بررسی می‌کند و سؤال‌ها را به هوش محلیِ فعال می‌فرستد."))
        run.setMinimumSize(92, 32)
        self.rec = button(tr("Record", "ضبط"), self.click_record)
        self.rec.setMinimumHeight(32)
        self.ask_button = button(tr("Ask AI", "از هوش بپرس"), self.ask_model)
        self.ask_button.setToolTip(tr("Conversation only. Use Run to open an app.",
                                      "فقط گفت‌وگو. برای باز کردن برنامه، «اجرا» را بزن."))
        self.entry.textChanged.connect(self.reset_ask_button)
        self.entry.textChanged.connect(self.cancel_suggestion)
        self.reset_ask_button()
        composer = QFrame(objectName="composer")
        compose = QVBoxLayout(composer)
        compose.setContentsMargins(14, 12, 14, 12)
        compose.setSpacing(9)
        compose.addLayout(row(self.entry, self.rec, run))
        self.wake_switch = button("", lambda: self.home_voice_choice("wake"), "voiceSwitch")
        self.auto_switch = button("", lambda: self.home_voice_choice("auto"), "voiceSwitch")
        self.speech_switch = button("", lambda: self.home_voice_choice("speech"), "voiceSwitch")
        for switch in (self.wake_switch, self.auto_switch, self.speech_switch):
            switch.setCheckable(True)
        compose.addLayout(row(self.wake_switch, self.auto_switch, self.speech_switch, None,
                              button(tr("Microphone & model", "میکروفن و مدل"), lambda: self.open_setting(6, 0), "quiet")))
        page.addWidget(composer)

        self.quick_tools = QWidget()
        tray = QHBoxLayout(self.quick_tools)
        tray.setContentsMargins(0, 0, 0, 0)
        tray.setSpacing(10)
        actions = (
            ("cameras", tr("City cameras", "دوربین شهرها"), tr("Explore the live map", "انتخاب روی نقشهٔ زنده"), tr("live cameras", "پخش زنده شهرها")),
            ("brief", tr("My briefing", "گزارش من"), tr("Reminders and system", "یادآورها و وضعیت سیستم"), tr("my briefing", "گزارش من")),
            ("weather", tr("City weather", "هوای شهرها"), tr("Istanbul · Helsinki · Tokyo", "استانبول، هلسینکی، توکیو"), tr("world weather", "هوای شهرها رو بگو")),
        )
        for kind, title, detail, command in actions:
            tile = CommandTile(kind, title, detail, lambda checked=False, cmd=command: self.submit(reviewed=self.planner.plan(cmd)))
            tray.addWidget(tile, 1)
        page.addWidget(self.quick_tools)
        self.more_tools = button(tr("More actions", "ابزارهای بیشتر"), lambda: None)
        self.more_tools.setCheckable(True)
        self.home_ai = button(tr("Local chat", "گفت‌وگوی محلی"), self.open_home_ai, "quiet")
        page.addLayout(row(self.more_tools, None, self.home_ai))
        self.home_tools = QWidget()
        tools = QVBoxLayout(self.home_tools)
        tools.setContentsMargins(0, 2, 0, 2)
        page.addWidget(self.home_tools)
        self.home_tools.hide()
        self.more_tools.toggled.connect(self.home_tools.setVisible)
        self.samples = QWidget()
        sample_box = QVBoxLayout(self.samples)
        sample_box.setContentsMargins(0, 0, 0, 0)
        sample_box.addWidget(label(tr("Choose a sample and press Enter", "یک نمونه رو انتخاب کن و بعد Enter بزن"), "tiny"))
        examples = ((tr("Open a site", "باز کردن سایت"), tr("Open ChatGPT", "چت جی پی تی رو باز کن")),
                    (tr("Search YouTube", "جست‌وجو در یوتیوب"), tr("Search YouTube for Python tutorials", "توی یوتیوب آموزش پایتون پیدا کن")),
                    (tr("Teach an alias", "یاد دادن دستور"), tr("When I say music, open Spotify", "هر وقت گفتم موزیک، اسپاتیفای رو باز کن")))
        sample_box.addLayout(row(*(button(title, partial(self.example, cmd)) for title, cmd in examples), None))
        tools.addWidget(self.samples)
        self.suggest_btn = button(tr("Suggest action", "پیشنهاد فرمان"), self.suggest_command)
        self.suggest_btn.setToolTip(tr("Ask for one supported action. Review it before running.",
                                       "پیشنهاد یک فرمان مجاز برای بررسی پیش از اجرا"))
        self.summary_btn = button(tr("Summarize", "خلاصهٔ گفتگو"), self.summarize)
        self.note_btn = button(tr("Ask with note", "پرسش با یادداشت"), self.ask_with_note)
        tools.addLayout(row(button(tr("New reminder", "یادآور جدید"), lambda: self.draft("remind me")),
                           button(tr("Notes", "یادداشت‌ها"), lambda: self.open_book(1)), None,
                           self.ask_button, self.suggest_btn, self.note_btn, self.summary_btn))
        self.hide_button = button(tr("Hide to tray", "کنار ساعت"), self.hide_all)
        self.benchmark = None
        self.vision_dialog = None
        self.vision_btn = button(tr("Vision", "بینایی"), self.open_vision, "alert")
        self.vision_btn.setEnabled(not self.demo)
        self.online_dialog = None
        self.online_btn = button(tr("Online AI", "هوش آنلاین"), self.open_online)
        self.online_btn.setEnabled(not self.demo)
        tools.addLayout(row(button(tr("Floating ring", "حلقهٔ شناور"), self.show_mini), self.hide_button, self.vision_btn, self.online_btn, None,
                           button(tr("Add shortcut  +", "افزودن میانبر  +"), lambda: self.go(1))))
        page.addStretch()
        def switch_view(index):
            self.quick_tools.setVisible(index == 0)
            page.setStretch(page.indexOf(self.cards), 1 if index == 1 else 0)
            page.setStretch(page.count() - 1, 0 if index == 1 else 1)
        self.cards.currentChanged.connect(switch_view)
        switch_view(0)

    def home_voice_choice(self, feature):
        if feature == "speech" and self.audio_ready:
            self.choose_speech("voice" if self.speech_mode.currentData() == "off" else "off")
        elif feature == "wake" and self.v_wake.isEnabled():
            self.v_wake.click()
        elif feature == "auto" and self.audio_ready and self.v_auto.isEnabled():
            self.v_auto.click()
        else:
            self.open_setting(6, 0)
            self.v_note.setText(self.sound_info.text())
        self.sync_home_voice()

    def open_home_ai(self):
        self.go(7)
        if self.chat_enabled and self.ai.offline and not self.ai.operation:
            self.refresh_ai()

    def sync_home_voice(self, *_):
        wake, automatic = self.v_wake.isChecked(), self.v_auto.isChecked()
        speech = self.speech_mode.currentData() != "off"
        for control, name, active in ((self.wake_switch, tr("Wake word", "بیدارباش"), wake),
                                      (self.auto_switch, tr("Auto-run", "اجرای خودکار"), automatic),
                                      (self.speech_switch, tr("Spoken replies", "پاسخ صوتی"), speech)):
            control.setChecked(active)
            control.setText(name + " · " + (tr("On", "روشن") if active else tr("Off", "خاموش")))

    def workspace_ready(self):
        if self.asleep or self.demo or self.online_dialog is not None or self.vision_dialog is not None:
            return False
        if (self.active or self.question or
                (self.audio and (self.op != "wake" or self.phase not in ("armed", "loading")))):
            self.status.setText(tr("Finish the current task first.", "ابتدا کار فعلی را تمام کن."))
            return False
        if self.op == "wake":
            self.abort_job()
            self.set_phase("idle")
        self.later_wake.stop()
        return True

    def open_performance(self):
        if self.ai.operation or self.worker and self.worker.isRunning():
            self.status.setText(tr("Finish indexing or the current model request first.", "صبر کن تا اسکن یا درخواست مدل تمام شود."))
            return
        if self.benchmark is not None or not self.workspace_ready():
            return
        from .performance_ui import PerformanceDialog
        try:
            self.benchmark = PerformanceDialog(self)
            self.benchmark.exec()
        finally:
            if self.benchmark is not None:
                self.benchmark.stop()
                self.benchmark.deleteLater()
                self.benchmark = None
            if not self.exiting:
                self.maybe_resume()

    def open_vision(self):
        if not self.workspace_ready():
            return
        from .vision_ui import VisionDialog
        try:
            self.vision_dialog = VisionDialog(self)
            self.vision_dialog.exec()
        finally:
            if self.vision_dialog is not None:
                self.vision_dialog.shutdown()
                self.vision_dialog.deleteLater()
                self.vision_dialog = None
            self.maybe_resume()

    def emergency_stop(self):
        if self.benchmark is not None:
            self.benchmark.stop()
        elif self.vision_dialog is not None:
            self.vision_dialog.stop()
        elif self.online_dialog is not None:
            self.online_dialog.stop()
        else:
            self.stop_current()

    def open_online(self):
        if not self.workspace_ready():
            return
        import sqlite3
        from .cloud_api import Blocked
        from .cloud_budget import Budget
        from .cloud_ui import CloudDialog
        budget = None
        try:
            path = self.memory.path.with_name("online.sqlite3") if self.memory.path else ":memory:"
            budget = Budget(path)
            self.online_dialog = CloudDialog(self, budget)
            self.online_dialog.exec()
        except (sqlite3.Error, OSError, ValueError, TypeError, Blocked):
            self.status.setText(tr("Cannot open online settings.", "تنظیمات آنلاین در دسترس نیست."))
        finally:
            if self.online_dialog is not None:
                self.online_dialog.shutdown()
                self.online_dialog.deleteLater()
                self.online_dialog = None
            if budget is not None:
                budget.close()
            self.maybe_resume()

    def open_book(self, tab):
        self.go(5)
        self.book.setCurrentIndex(tab)

    def shortcut_page(self):
        page = self.page()
        self.count = label("", "tiny")
        self.rescan = button(tr("Scan apps", "اسکن برنامه‌ها"), self.scan)
        page.addLayout(row(label(tr("My shortcuts", "میانبرهای من"), "hello"), None, self.rescan))
        self.alias = line(tr("Shortcut name, e.g. music", "نام دلخواه، مثلاً موزیک"))
        self.alias.setMaxLength(80)
        self.kind = combo([("command", tr("Built-in command", "فرمان آماده")), ("alias", tr("App or service", "نام برنامه یا سرویس")), ("web", tr("Website", "سایت")),
                           ("exe", tr("Executable", "فایل اجرایی")), ("folder", tr("Folder", "پوشه"))])
        self.kind.setCurrentIndex(self.kind.findData("alias"))
        page.addLayout(row(self.alias, self.kind))
        self.target = line(tr("Target name, e.g. Spotify", "نام مقصد، مثلاً Spotify"))
        self.suggestions = QCompleter([], self)
        self.suggestions.setCaseSensitivity(Qt.CaseInsensitive)
        self.suggestions.setFilterMode(Qt.MatchContains)
        self.browse = button(tr("Browse…", "انتخاب…"), self.pick)
        from .commands import PERSONAL_COMMANDS, device_action
        self.command_target = combo([(phrase, device_action(phrase).label) for phrase in PERSONAL_COMMANDS])
        page.addLayout(row(self.target, self.command_target, self.browse, button(tr("Save", "ذخیره"), self.save_shortcut, "primary")))
        self.kind.currentIndexChanged.connect(self.change_kind)
        self.change_kind()
        page.addWidget(self.count)
        self.listing = QListWidget()
        self.listing.itemClicked.connect(self.load_shortcut)
        page.addWidget(self.listing, 1)
        page.addLayout(row(button(tr("Reset form", "پاک کردن فرم"), self.clear_form), None,
                           button(tr("Delete selected shortcut", "حذف میانبر انتخابی"), self.remove_shortcut, "danger")))

    def routine_page(self):
        layout = self.page()
        self.flow_name = line(tr("Command, e.g. work mode", "نام فرمان، مثلاً برو سر کار"))
        self.flow_name.setMaxLength(60)
        self.saved_flows = combo([("", tr("New routine", "روال جدید"))])
        self.saved_flows.currentIndexChanged.connect(self.load_flow)
        layout.addLayout(row(self.flow_name, self.saved_flows))
        layout.addWidget(label(tr("One command per line or wait 1–60 seconds. Steps run from top to bottom.", "هر خط یک فرمان یا مکث ۱ تا ۶۰ ثانیه • ترتیب اجرا از بالا به پایین"), "tiny"))
        self.body = QPlainTextEdit()
        opts = self.body.document().defaultTextOption()
        opts.setTextDirection(self.layoutDirection())
        opts.setAlignment((Qt.AlignRight if current() == "fa" else Qt.AlignLeft) | Qt.AlignAbsolute)
        self.body.document().setDefaultTextOption(opts)
        self.body.setPlaceholderText(tr("Open Chrome\nwait 2\nOpen Telegram\nOpen VS Code", "کروم رو باز کن\nمکث ۲\nتلگرام رو باز کن\nVS Code رو باز کن"))
        layout.addWidget(self.body, 2)
        self.history = QListWidget()
        self.history.setMinimumHeight(70)
        self.history.addItem(tr("Step results for this session will appear here.", "نتیجهٔ هر گام در همین نشست اینجا دیده می‌شود."))
        layout.addLayout(row(button(tr("Save", "ذخیره"), self.save_flow, "primary"),
                             button(tr("Preview and run", "پیش‌نمایش و اجرا"), self.run_editor),
                             None, button(tr("Delete", "حذف"), self.remove_flow, "danger")))
        layout.addWidget(self.history, 1)
        self.step_timer = QTimer(self, singleShot=True)
        self.step_timer.timeout.connect(self.tick_flow)
        self.active = False
        self.reload_flows()

    def reload_flows(self, selected=""):
        self.saved_flows.blockSignals(True)
        self.saved_flows.clear()
        self.saved_flows.addItem(tr("New routine", "روال جدید"), "")
        for name in self.memory.routines():
            self.saved_flows.addItem(name, name)
        self.saved_flows.setCurrentIndex(max(0, self.saved_flows.findData(selected)))
        self.saved_flows.blockSignals(False)
        self.load_flow()

    def load_flow(self):
        name = self.saved_flows.currentData()
        self.flow_name.setText(name or "")
        self.body.setPlainText("\n".join(self.memory.routines().get(name, [])))

    def lines(self):
        return [x.strip() for x in self.body.toPlainText().splitlines() if x.strip()]

    def save_flow(self):
        try:
            name = validate_name(self.flow_name.text(), self.planner)
            lines = self.lines()
            compile_steps(lines, self.planner)
        except ValueError as exc:
            QMessageBox.warning(self, tr("Check routine", "بررسی روال"), str(exc))
            return
        if name in self.memory.routines() and not ask(self, tr("Replace", "جایگزینی"), tr(f"Replace routine “{name}”?", f"روال «{name}» جایگزین بشه؟")):
            return
        self.memory.save_routine(name, lines)
        self.reload_flows(name)
        self.history.addItem(tr(f"Saved “{name}”. Enter its name in Assistant to run it.", f"«{name}» ذخیره شد. برای اجرا اسمش رو در صفحهٔ دستیار وارد کن."))
        self.history.scrollToBottom()

    def remove_flow(self):
        name = self.saved_flows.currentData()
        if name and ask(self, tr("Delete", "حذف"), tr(f"Delete routine “{name}”?", f"روال «{name}» حذف بشه؟")):
            self.memory.remove_routine(name)
            self.reload_flows()

    def run_editor(self):
        self.start_flow(self.lines())

    def start_flow(self, lines, source=None):
        if self.asleep:
            return
        if self.question:
            self.cancel_chat()
        if self.active or (self.worker and self.worker.isRunning()):
            self.go(3)
            self.history.addItem(tr("Wait for the current scan or routine to finish.", "تا پایان اسکن یا اجرای فعلی صبر کن."))
            return
        try:
            steps = compile_steps(lines, self.planner)
        except ValueError as exc:
            QMessageBox.warning(self, tr("Check routine", "بررسی روال"), str(exc))
            return
        if any(s.action and s.action.kind in VOLUME for s in steps) and not self.allowed():
            return
        if not ask(self, tr("Run routine • Esc to stop", "اجرای روال • برای توقف Esc بزن"), preview(steps)):
            return
        self.go(3)
        self.steps = steps
        self.flow_source = source
        self.position = 0
        self.active = True
        self.sync_state()
        self.stop_button.show()
        self.history.clear()
        self.step_timer.start(100)

    def stop_flow(self, reason=None):
        reason = reason or tr("Stopped", "متوقف شد")
        if not self.active:
            return
        self.step_timer.stop()
        self.stop_button.hide()
        self.active = False
        self.sync_state()
        self.history.addItem(reason)
        self.history.scrollToBottom()
        self.say(reason)

    def stop_current(self):
        if self.media_job:
            self.cancel_media()
            self.maybe_resume()
        elif self.question:
            self.cancel_chat()
        elif self.proposal:
            self.dismiss_proposal()
        elif self.op == "speak" and not self.active:
            self.stop_playback()
        elif (self.audio or self.pending_review) and not self.active:
            self.abort_job()
            self.set_phase("idle")
            self.maybe_resume()
        else:
            self.stop_flow()

    def tick_flow(self):
        if not self.active:
            return
        if self.position >= len(self.steps):
            if self.flow_source:
                self.memory.record(self.flow_source)
            self.stop_flow(tr("Routine complete.", "روال تمام شد."))
            return
        step = self.steps[self.position]
        self.position += 1
        self.stop_button.setText(tr(f"Stop routine   {self.position} / {len(self.steps)}    Esc", f"توقف روال   {self.position} / {len(self.steps)}    Esc"))
        try:
            if not step.action:
                report = step.text
            else:
                act = step.action
                prefs = self.memory.settings()
                if prefs["confirm"] == "yes":
                    if not ask(self, tr("Confirm step", "تأیید این گام"), f"{act.label}\n{act.target}") or not self.active:
                        self.stop_flow(tr("Cancelled.", "لغو شد."))
                        return
                if act.kind in VOLUME:
                    if not self.allowed():
                        self.stop_flow(tr("System controls are disabled.", "مجوز کنترل سیستم غیرفعال است."))
                        return
                    if not self.demo:
                        desktop.control(act.kind)
                    report = act.label
                elif not self.demo and desktop.focus(act):
                    report = tr("Window found • ", "پنجره پیدا شد • ") + act.label
                    self.planner.last = act
                else:
                    result = self.dispatch(act, prefs["browser"])
                    if result.kind == "offer_web":
                        raise OSError(tr("Could not launch app. Select the website separately.", "برنامه باز نشد. نسخهٔ وب را جداگانه انتخاب کن."))
                    report = tr("Request sent • ", "درخواست ارسال شد • ") + result.label
                    if result.kind != "search":
                        self.planner.last = result
        except (OSError, ValueError) as exc:
            self.stop_flow(tr(f"Error in step {self.position} • {exc}", f"خطا در گام {self.position} • {exc}"))
            self.flash("error")
            return
        self.history.addItem(f"{self.position}  /  {report}")
        self.history.scrollToBottom()
        self.step_timer.start(step.seconds * 1000 if step.seconds else 600)

    def system_page(self):
        page = self.page()
        page.addWidget(label(tr("Windows permissions", "دسترسی‌های ویندوز"), "hello"))
        prefs = self.memory.settings()
        self.controls = QCheckBox(tr("Volume, window closing and shutdown", "کنترل صدا، بستن پنجره و خاموش کردن سیستم"))
        self.controls.setChecked(prefs["controls"] == "yes")
        self.keys = QCheckBox(tr("Global show and stop shortcuts", "میانبرهای سراسری برای نمایش و توقف"))
        self.keys.setChecked(prefs["hotkeys"] == "yes")
        self.auto = QCheckBox(tr("Start Jarvis when I sign in", "اجرای جارویس هنگام ورود به ویندوز"))
        self.auto.setChecked(self.native and desktop.startup_enabled())
        for field, hint in [
                (self.controls, tr("Closing a window and shutting down require separate confirmation and cannot be routine steps.", "بستن پنجره و خاموشی همیشه تأیید جداگانه می‌خواهند و در روال مجاز نیستند.")),
                (self.keys, tr("Show with Ctrl+Alt+J and stop a routine with Ctrl+Alt+K.", "نمایش پنجره با Ctrl+Alt+J و توقف روال با Ctrl+Alt+K")),
                (self.auto, tr("This setting applies to the current Windows account.", "این تنظیم فقط برای حساب فعلی ویندوز ذخیره می‌شود."))]:
            field.setEnabled(self.native)
            page.addWidget(field)
            page.addWidget(label(hint, "tiny"))
        page.addStretch()
        self.performance_btn = button(tr("Performance", "آزمون عملکرد"), self.open_performance, "alert")
        self.performance_btn.setEnabled(not self.demo)
        page.addLayout(row(button(tr("Save permissions", "ذخیرهٔ دسترسی‌ها"), self.save_system, "primary"), None,
                           self.performance_btn, button(tr("System status", "وضعیت سیستم"), self.show_stats)))
        self.hotkeys = desktop.Hotkeys(self.show_main, self.emergency_stop)
        if self.native:
            QApplication.instance().installNativeEventFilter(self.hotkeys)
            if self.keys.isChecked():
                try:
                    self.hotkeys.enable()
                except OSError as exc:
                    self.keys.setChecked(False)
                    self.memory.save(hotkeys="no")
                    QMessageBox.warning(self, tr("Hotkeys", "میانبرها"), str(exc))

    def save_system(self):
        if not self.native:
            return
        try:
            if self.keys.isChecked():
                self.hotkeys.enable()
            else:
                self.hotkeys.disable()
            if self.auto.isChecked() != desktop.startup_enabled():
                desktop.startup(self.auto.isChecked())
        except OSError as exc:
            self.hotkeys.disable()
            self.keys.setChecked(False)
            self.memory.save(hotkeys="no")
            self.auto.setChecked(desktop.startup_enabled())
            QMessageBox.warning(self, tr("Windows", "ویندوز"), str(exc))
            return
        self.memory.save(controls="yes" if self.controls.isChecked() else "no",
                         hotkeys="yes" if self.keys.isChecked() else "no")
        self.go(0)
        self.say(tr("Permissions saved.", "دسترسی‌ها ذخیره شدند."))

    def show_stats(self):
        self.go(0)
        self.say(desktop.stats())

    def allowed(self):
        if self.demo or self.memory.settings()["controls"] == "yes":
            return True
        self.go(4)
        QMessageBox.information(self, tr("Permissions", "دسترسی"), tr("Enable and save system controls first.", "اول کنترل سیستم رو فعال و ذخیره کن."))
        return False

    def run_control(self, action):
        if not self.allowed():
            return
        if self.demo:
            self.say(tr("Simulation • ", "شبیه‌سازی • ") + action.label)
            return
        expected = None
        try:
            if action.kind == "close":
                expected = desktop.lookup(action.target)
                if not expected:
                    self.say(tr("No matching window found.", "پنجرهٔ قابل تشخیص پیدا نشد."), True)
                    return
                target = desktop.describe_window(expected)
                if not ask(self, tr("Close one window", "بستن یک پنجره"), tr(f"Close this window?\n{target}\n{action.target}", f"این پنجره بسته بشه؟\n{target}\n{action.target}")):
                    return
            elif action.kind == "shutdown":
                if not ask(self, tr("Shut down now", "خاموشی فوری"), tr("Have you saved your files? Shut down Windows now?", "فایل‌ها رو ذخیره کردی؟ ویندوز همین الان خاموش بشه؟")):
                    return
            elif self.memory.settings()["confirm"] == "yes" and not ask(self, tr("Volume control", "کنترل صدا"), action.label):
                return
            desktop.control(action.kind, action.target, expected)
            self.say(tr("Request sent • ", "درخواست ارسال شد • ") + action.label)
            self.flash("running")
            self.entry.clear()
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            self.say(str(exc), True)

    def dispatch(self, action, browser):
        return action if self.demo else windows.launch(action, browser)

    def watch_menu(self):
        self.watcher = QFileSystemWatcher(self)
        self.rescan_timer = QTimer(self, singleShot=True, interval=1800)
        self.rescan_timer.timeout.connect(self.scan)
        self.watcher.directoryChanged.connect(lambda _: self.rescan_timer.start())
        self.sync_watch()

    def sync_watch(self):
        if self.native:
            directories = set()
            for root in windows.menu_roots():
                if root.is_dir():
                    directories.add(str(root))
                    directories.update(str(p) for p in root.rglob("*") if p.is_dir())
            missing = directories - set(self.watcher.directories())
            if missing:
                self.watcher.addPaths(sorted(missing))

    def settings_page(self):
        shell = self.page()
        finder = QComboBox()
        finder.setObjectName("settingsFinder")
        finder.setEditable(True)
        finder.setInsertPolicy(QComboBox.NoInsert)
        finder.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        finder.setMinimumContentsLength(22)
        for title, destination in (
            (tr("Profile and language", "پروفایل و زبان"), (2, 0)),
            (tr("Browser and search engine", "مرورگر و موتور جست‌وجو"), (2, 0)),
            (tr("Personality and startup view", "شخصیت و نمای آغازین"), (2, 1)),
            (tr("Ring appearance", "ظاهر حلقه"), (2, 2)),
            (tr("Music and YouTube playback", "موسیقی و پخش از یوتیوب"), (2, 4)),
            (tr("Plugins", "افزونه‌ها"), (2, 3)),
            (tr("Microphone and recognition language", "میکروفن و زبان گفتار"), (6, 0)),
            (tr("Wake word and hands-free commands", "بیدارباش و فرمان بی‌دست"), (6, 1)),
            (tr("Enroll Persian wake words", "ثبت تلفظ فارسی"), (6, 2)),
            (tr("Test speech recognition", "آزمون تشخیص صدا"), (6, 3)),
            (tr("Spoken replies", "پخش پاسخ صوتی"), (6, 4)),
            (tr("Correct a word", "اصلاح یک کلمه"), (6, 5)),
            (tr("Review misheard commands", "مرور اشتباه‌های شنیدن"), (6, 6)),
            (tr("Start with Windows and permissions", "اجرای خودکار هنگام ورود به ویندوز و دسترسی‌ها"), (4, 0)),
            (tr("Local AI models", "مدل‌های هوش محلی"), (7, 0))):
            finder.addItem(title, destination)
        finder.completer().setFilterMode(Qt.MatchContains)
        finder.completer().setCompletionMode(QCompleter.PopupCompletion)
        finder.setCurrentIndex(-1)
        finder.lineEdit().setPlaceholderText(tr("Find a setting…", "پیدا کردن تنظیمات…"))
        finder.setAccessibleName(finder.lineEdit().placeholderText())
        def jump(index):
            if index < 0:
                return
            self.open_setting(*finder.itemData(index))
            finder.setCurrentIndex(-1)
        finder.activated.connect(jump)
        self.settings_heading = label("", "hello")
        self.settings_back = button(tr("All settings", "همهٔ تنظیمات"), lambda: self.go(2))
        shell.addLayout(row(self.settings_heading, self.settings_back, None, finder))
        self.settings_tabs = QTabWidget()
        self.settings_tabs.tabBar().hide()
        shell.addWidget(self.settings_tabs, 1)
        page = self.settings_tab(tr("General", "عمومی"))
        prefs = self.memory.settings()
        self.lang = combo([("en", "English"), ("fa", "فارسی")])
        self.lang.setCurrentIndex(self.lang.findData(current()))
        self.name = line(tr("Optional • saved in this local profile", "اختیاری، فقط در پروفایل این کاربر"))
        self.title = line(tr("Leave blank to use your name", "اگر خالی باشه با اسمت صدات می‌کنم"))
        for field, code in [(self.name, "name"), (self.title, "title")]:
            field.setMaxLength(30)
            field.setText(prefs[code])
        self.browser = combo([("chrome", tr("Chrome, otherwise system default", "کروم، در صورت نبود مرورگر پیش‌فرض")),
                              ("system", tr("Windows default", "مرورگر پیش‌فرض ویندوز"))])
        self.engine = combo([(k, v[0]) for k, v in ENGINES.items() if k not in ("youtube", "soundcloud")])
        for field, code in [(self.browser, "browser"), (self.engine, "engine")]:
            field.setCurrentIndex(max(0, field.findData(prefs[code])))
        form = QFormLayout()
        form.setVerticalSpacing(9)
        form.setHorizontalSpacing(16)
        form.addRow(tr("My name", "اسم من"), self.name)
        form.addRow(tr("Address me as", "نحوهٔ خطاب"), self.title)
        form.addRow(tr("Language (restart)", "زبان (اجرای بعدی)"), self.lang)
        page.addWidget(label(tr("Profile and language", "پروفایل و زبان"), "aiState"))
        page.addLayout(form)
        self.confirm = QCheckBox(tr("Confirm every launch and search", "قبل از هر اجرا یا جست‌وجو از من تأیید بگیر"))
        self.confirm.setChecked(prefs["confirm"] == "yes")
        page.addWidget(label(tr("Opening apps and websites", "اجرای برنامه‌ها و باز کردن سایت‌ها"), "aiState"))
        destinations = QFormLayout()
        destinations.addRow(tr("Browser", "مرورگر"), self.browser)
        destinations.addRow(tr("Search engine", "موتور جست‌وجو"), self.engine)
        page.addLayout(destinations)
        page.addWidget(self.confirm)
        page.addStretch()
        self.personal_settings(prefs)
        self.plugin_settings()
        self.music_settings()
        self.settings_home = self.settings_tabs.count()
        home = self.settings_tab(tr("Settings", "تنظیمات"))
        for group, links in (
            (tr("Voice and commands", "صدا و فرمان‌ها"), (
                (tr("Wake word and automatic actions", "بیدارباش و اجرای خودکار"), 6, 1),
                (tr("Microphone, language and model", "میکروفن، زبان و مدل"), 6, 0),
                (tr("Spoken replies", "پاسخ صوتی"), 6, 4),
                (tr("Fix a misheard command", "اصلاح فرمان اشتباه‌شنیده"), 6, 6))),
            (tr("Your Jarvis", "جارویس من"), (
                (tr("Profile, language and browser", "پروفایل، زبان و مرورگر"), 2, 0),
                (tr("Greeting and startup view", "خوشامد و نمای آغازین"), 2, 1),
                (tr("Floating ring", "حلقهٔ شناور"), 2, 2),
                (tr("Music and video", "موسیقی و ویدیو"), 2, 4))),
            (tr("System and integrations", "سیستم و اتصال‌ها"), (
                (tr("Windows and startup", "ویندوز و شروع خودکار"), 4, 0),
                (tr("Local AI", "هوش محلی"), 7, 0),
                (tr("Plugins", "افزونه‌ها"), 2, 3)))):
            home.addWidget(label(group, "aiState"))
            grid = QGridLayout()
            for i, (text, dest, section) in enumerate(links):
                grid.addWidget(button(text, partial(self.open_setting, dest, section)), i // 2, i % 2)
            home.addLayout(grid)
        home.addStretch()
        self.settings_save = button(tr("Save settings", "ذخیرهٔ تنظیمات"), self.save_prefs, "primary")
        self.settings_tabs.currentChanged.connect(self.settings_selected)
        self.prefs_message = label("", "tiny")
        self.prefs_message.setWordWrap(True)
        shell.addLayout(row(self.settings_save, self.prefs_message, None))
        self.settings_tabs.setCurrentIndex(self.settings_home)

    def open_setting(self, page, section):
        self.go(page)
        if page == 2:
            self.settings_tabs.setCurrentIndex(section)
        elif page == 6:
            self.voice_section.setCurrentIndex(section)
            if section == 0:
                self.load_input_devices()

    def settings_selected(self, index):
        self.settings_heading.setText(self.settings_tabs.tabText(index))
        self.settings_back.setVisible(index != self.settings_home)
        for widget in (self.settings_save, self.prefs_message):
            widget.setVisible(index in (0, 1, 2))

    def save_prefs(self):
        extra = {**self.persona_draft(), **self.ring_draft()}
        if not all(personal.valid(k, v) for k, v in extra.items()):
            self.prefs_message.setText(tr("Use letters, digits, spaces or hyphens for the name and one line for the greeting.",
                                          "برای نام دستیار از حروف، عدد، فاصله و خط تیره استفاده کن. خوشامدگویی تک‌خطی باشد."))
            self.settings_tabs.setCurrentIndex(1)
            return
        self.prefs_message.clear()
        if self.reset_position.isChecked():
            extra.update(ring_screen="", ring_x="", ring_y="")
            self.reset_position.setChecked(False)
        self.memory.save(language=self.lang.currentData(), name=self.name.text().strip(), title=self.title.text().strip(),
                         browser=self.browser.currentData(), engine=self.engine.currentData(),
                         **extra,
                         confirm="yes" if self.confirm.isChecked() else "no")
        self.apply_prefs()
        if self.lang.currentData() != current():
            self.prefs_message.setText(tr("Reopen Jarvis to change language.", "برای تغییر زبان جارویس را دوباره باز کن."))
        else:
            self.prefs_message.setText(tr("Settings saved.", "تنظیمات ذخیره شد."))

    def scan(self):
        if self.worker and self.worker.isRunning():
            return
        self.rescan.setEnabled(False)
        self.status.setText(tr("Scanning Start menu…", "در حال خواندن منوی شروع…"))
        if self.worker:
            self.worker.deleteLater()
        self.worker = Inventory(self)
        self.worker.ready.connect(self.indexed)
        self.worker.finished.connect(lambda: self.rescan.setEnabled(True))
        self.worker.start()

    def indexed(self, apps):
        if self.native:
            self.sync_watch()
        self.planner.apps = apps
        self.refresh_voice_targets()
        self.invalidate_voice()
        self.suggestions.model().setStringList(sorted(app.label for app in apps.values()))
        self.status.setText(tr(f"{len(apps)} apps indexed", f"{len(apps)} برنامه شناسایی شد") if apps else tr("No apps indexed", "فهرست برنامه‌ها خالی است"))

    def go(self, index):
        if hasattr(self, "diagnostic") and index != self.pages.currentIndex():
            self.diagnostic.clear()
            self.invalidate_voice()
        if self.asleep:
            index = 8
        if index != 0:
            self.cancel_suggestion()
        self.pages.setCurrentIndex(index)
        if index == 2:
            self.settings_tabs.setCurrentIndex(self.settings_home)
        self.nav.button(2 if index in (4, 6, 7) else index).setChecked(True)
        self.state_badge.setVisible(index != 0)
        self.compact_nav.setCurrentIndex(self.compact_nav.findData(index))
        if index == 8:
            self.refresh_dashboard()
        if index == 5:
            self.refresh_book()
        if index == 0:
            self.entry.setFocus()
        self.sync_state()

    def change_kind(self):
        kind = self.kind.currentData()
        self.target.clear()
        self.target.setCompleter(self.suggestions if kind == "alias" else None)
        self.command_target.setVisible(kind == "command")
        self.target.setVisible(kind != "command")
        self.target.setPlaceholderText({"command": "", "alias": tr("Target name, e.g. Spotify", "نام مقصد، مثلاً Spotify"), "web": "https://example.com",
                                        "exe": tr("Path to .exe", "مسیر فایل exe"), "folder": tr("Folder path", "مسیر پوشه")}[kind])
        self.browse.setVisible(kind in ("exe", "folder"))

    def pick(self):
        if self.kind.currentData() == "exe":
            path = QFileDialog.getOpenFileName(self, tr("Select application", "انتخاب برنامه"), "", "Programs (*.exe)")[0]
        else:
            path = QFileDialog.getExistingDirectory(self, tr("Select folder", "انتخاب پوشه"))
        if path:
            self.target.setText(str(Path(path)))

    def clear_form(self):
        self.alias.clear()
        self.target.clear()
        self.listing.clearSelection()
        self.listing.setCurrentRow(-1)

    def refresh_list(self):
        self.refresh_voice_targets()
        self.invalidate_voice()
        self.listing.clear()
        for name, (kind, value) in self.memory.shortcuts().items():
            item = QListWidgetItem(name + "    ←    " + value)
            item.setData(Qt.UserRole, (name, kind, value))
            self.listing.addItem(item)
        self.count.setText(tr(f"{self.listing.count()} shortcuts • Click one to edit.", f"{self.listing.count()} میانبر ذخیره شده • برای ویرایش روی یک مورد کلیک کن."))

    def load_shortcut(self, item):
        name, kind, target = item.data(Qt.UserRole)
        self.alias.setText(name)
        self.kind.setCurrentIndex(self.kind.findData(kind))
        if kind == "command":
            self.command_target.setCurrentIndex(self.command_target.findData(target))
        else:
            self.target.setText(target)

    def save_shortcut(self, taught=False):
        try:
            kind = self.kind.currentData()
            value = self.command_target.currentData() if kind == "command" else self.target.text()
            name, kind, target = check_shortcut(self.alias.text(), kind, value)
            if name in self.memory.routines():
                raise ValueError(tr("This name belongs to a routine.", "این نام برای روال استفاده شده."))
            if kind in ("exe", "folder") and not (Path(target).is_file() if kind == "exe" else Path(target).is_dir()):
                raise ValueError(tr("Path not found on this device.", "مسیر روی این دستگاه پیدا نشد."))
            if kind == "alias":
                action = self.planner.resolve(target)
                if action.kind in ("info", "unknown", "suggest"):
                    raise ValueError(tr("Unknown target. Enter an exact app name, web address or file path.", "مقصد شناخته نشد. نام دقیق برنامه، لینک یا مسیر فایل را ثبت کن."))
                dest = target
                records = self.memory.shortcuts()
                while dest in records and records[dest][0] == "alias":
                    dest = records[dest][1]
                    if dest == name:
                        raise ValueError(tr("This change creates a cycle.", "این تغییر یک حلقه می‌سازد."))
            if taught or name in self.memory.shortcuts() or self.planner.resolve(name).kind not in ("unknown", "suggest"):
                if not ask(self, tr("Save or replace shortcut", "ثبت یا جایگزینی میانبر"), tr(f"Use this target for “{name}”?\n{target}", f"«{name}» از این به بعد به این مقصد بره؟\n{target}")):
                    return
            self.memory.put(name, kind, target)
        except ValueError as e:
            QMessageBox.warning(self, tr("Shortcut", "میانبر"), str(e))
            return
        self.clear_form()
        self.refresh_list()
        self.go(0)
        self.say(tr(f"Saved shortcut “{name}”.", f"میانبر «{name}» ذخیره شد."))

    def remove_shortcut(self):
        item = self.listing.currentItem()
        if item:
            name = item.data(Qt.UserRole)[0]
            if ask(self, tr("Delete shortcut", "حذف میانبر"), tr(f"Delete shortcut “{name}”?", f"میانبر «{name}» حذف بشه؟")):
                self.memory.delete(name)
                self.clear_form()
                self.refresh_list()

    def example(self, text):
        self.entry.setText(text)
        self.entry.setFocus()

    def display_answer(self, text, error=False):
        self.dismiss_proposal()
        self.cards.setCurrentIndex(0)
        self.update_controls()
        self.answer.setObjectName("bad" if error else "answer")
        self.answer.style().unpolish(self.answer)
        self.answer.style().polish(self.answer)
        self.answer.setText(text[:105] + ("…" if len(text) > 105 else ""))
        self.answer.setToolTip("<p>" + escape(text) + "</p>" if len(text) > 105 else "")

    def say(self, text, error=False):
        self.display_answer(text, error)
        if error:
            self.flash("error")
        else:
            self.state_timer.stop()
            self.sync_state()
            for orb in (self.orb, self.mini, self.dash_ring):
                orb.pulse()
            self.voice_reply(text)

    @input_turn
    def submit(self, *, reviewed=None):
        if self.proposal:
            self.reject.setFocus()
            return
        if self.question and not self.entry.text().strip():
            return
        if self.active:
            self.say(tr("Stop or finish the current routine first.", "ابتدا اجرای روال را تمام یا متوقف کن."))
            return
        action = reviewed or self.planner.plan(self.entry.text())
        if self.chat_enabled and action.kind == "unknown" and not (self.worker and self.worker.isRunning()):
            text = strip_request(self.entry.text(), self.memory.settings())
            if open_name(text) == text:
                if self.question:
                    self.ai_notice(tr("Wait or press Esc to stop.", "صبر کن یا با Esc پاسخ را متوقف کن."))
                else:
                    self.ask_model()
                return
        if self.question:
            self.cancel_chat()
        if action.kind == "live_camera":
            if (action.target != "close" and self.memory.settings()["confirm"] == "yes"
                    and not ask(self, tr("Open city cameras?", "دوربین شهرها باز شود؟"), action.label)):
                return
            if not reviewed or self.entry.text().strip() == action.label:
                self.entry.clear()
            self.city_camera(action, self.memory.settings()["browser"])
            return
        if action.kind == "briefing":
            if not reviewed or self.entry.text().strip() == action.label:
                self.entry.clear()
            self.say(self.show_briefing(action))
            return
        if action.kind in ("media", "proxy", "youtube_play"):
            if self.media_job:
                return
            prefs = self.memory.settings()
            confirm = prefs["confirm"] == "yes" or (action.kind == "proxy" and (not reviewed or prefs["controls"] != "yes"))
            if not confirm or ask(self, tr("Confirm command", "تأیید فرمان"), action.label):
                self.entry.clear()
                if action.kind == "youtube_play":
                    self.play_video(action, self.memory.settings()["browser"], self.voice_turn)
                else:
                    self.start_device_action(action, self.voice_turn)
            return
        if action.kind == "plugin":
            self.run_plugin(action.label)
            return
        if action.kind == "proposal":
            self.offer(action.label, self.entry.text().strip(), self.voice_turn)
            return
        if action.kind == "about":
            self.show_introduction(self.entry.text().strip(), action.label)
            return
        if self.worker and self.worker.isRunning() and action.kind in ("web", "unknown", "suggest", "teach"):
            self.say(tr("Still scanning. Press Enter again after indexing finishes.", "هنوز دارم برنامه‌ها رو پیدا می‌کنم. بعد از پایان اسکن دوباره Enter بزن."))
            return
        self.entry.selectAll()
        if action.kind in ("info", "status") and self.phase == "review":
            self.entry.clear()
        if action.kind == "reminder":
            self.draft(action.label)
            return
        if action.kind == "inbox":
            self.open_inbox()
            return
        if action.kind == "routine":
            self.start_flow(self.memory.routines()[action.label], action)
            return
        if action.kind == "status":
            self.show_stats()
            return
        if action.kind in CONTROLS:
            self.run_control(action)
            return
        if action.kind == "info":
            self.say(action.label)
            return
        if action.kind == "teach":
            self.go(1)
            self.kind.setCurrentIndex(self.kind.findData("alias"))
            self.alias.setText(action.label)
            self.target.setText(action.target)
            self.save_shortcut(taught=True)
            return
        if action.kind == "suggest":
            if not ask(self, tr("Suggestion", "پیشنهاد"), tr(f"Did you mean “{action.label}”?", f"منظورت «{action.label}» بود؟")):
                return
            suggestion = action.label
            action = self.planner.resolve(suggestion)
            if action.kind in ("proxy", "media"):
                self.entry.setText(suggestion)
                self.set_phase("review")
                return
            if action.kind in ("suggest", "info"):
                self.say(tr("Shortcut target not found.", "مقصد میانبر پیدا نشد."), True)
                return
        prefs = self.memory.settings()
        if action.kind == "unknown":
            if not ask(self, tr("Unknown target", "مقصد ناشناخته"), tr(f"No match for “{action.label}”. Search the web?", f"«{action.label}» رو نشناختم. توی وب جست‌وجو کنم؟")):
                self.say(tr("No action taken. You can add a target in Shortcuts.", "کاری انجام ندادم. می‌تونی از بخش میانبرها مقصد رو تعریف کنی."))
                return
            action = search(action.label, prefs["engine"])
        elif prefs["confirm"] == "yes":
            if not ask(self, tr("Confirm launch", "اجازهٔ اجرا"), f"{action.label}\n{action.target}"):
                return
        self.launch_reviewed(action, prefs)

    def close_live_desk(self):
        if self.live_desk:
            self.live_desk.close()
            self.live_desk = None

    def city_camera(self, action, browser, spoken=False):
        try:
            if action.target == "close":
                self.close_live_desk()
                message = tr("City cameras closed", "دوربین‌های شهر بسته شدند")
            else:
                if not self.demo:
                    if self.live_desk is None:
                        self.live_desk = LiveDesk(current())
                    self.live_desk.show(action.target, lambda url: windows.open_url(url, browser))
                names = [tr(CAMERAS[k][1], CAMERAS[k][0]) for k in action.target.split(",") if k in CAMERAS]
                message = (tr("Camera requested", "درخواست نمایش دوربین") + " · " + "، ".join(names)
                           if names else tr("City cameras", "دوربین شهرها"))
        except OSError as exc:
            self.media_result(str(exc), False, spoken)
            return
        self.media_result(message, True, spoken)

    def show_briefing(self, action, spoken=False):
        panel = self.briefing_panel
        fa = not action.label.isascii()
        if action.target == "close":
            if panel and panel.isVisible():
                panel.hide()
                return "گزارش بسته شد." if fa else "Briefing closed."
            return "گزارش بازی نداری." if fa else "There is no open briefing."
        if panel is None:
            self.briefing_panel = panel = Briefing(self)
        if action.target == "weather":
            return panel.weather(fa, lambda text: self.voice_reply(text, from_voice=spoken), online=not self.demo)
        return panel.present(self.memory, fa, action.target == "details")

    def open_action(self, action, browser):
        if not self.demo and desktop.focus(action):
            return action, True
        return self.dispatch(action, browser), False

    def launch_reviewed(self, action, prefs):
        try:
            result, focused = self.open_action(action, prefs["browser"])
            if result.kind == "offer_web":
                if not ask(self, tr("App failed to open", "برنامه باز نشد"), tr(f"Open the website?\n{result.target}", f"نسخهٔ وب باز بشه؟\n{result.target}")):
                    return
                result = self.dispatch(Action("web", result.label, result.target), prefs["browser"])
        except (OSError, ValueError) as e:
            self.say(str(e), True)
            return
        if result.kind != "search":
            self.planner.last = result
            self.memory.record(result)
        self.entry.clear()
        prefix = tr("Window found • ", "پنجره پیدا شد • ") if focused else tr("Request sent • ", "درخواست ارسال شد • ")
        self.say(prefix + result.label)
        self.flash("running")

    def tray_click(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.show_main()

    def hideEvent(self, event):
        self.cancel_suggestion()
        super().hideEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "sidebar"):
            wide = self.width() >= 980 and self.height() >= 610
            self.sidebar.setVisible(wide)
            self.compact_nav.setVisible(not wide)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange and hasattr(self, "dash_ring"):
            for orb in (self.orb, self.dash_ring, self.preview_ring, self.activity_ring):
                orb.refresh()

    def wait_for_call(self):
        self.hide_all()
        self.transient_mode = not self.isVisible()

    def leave_transient(self):
        self.transient_mode = False
        self.ring_rest.stop()
        self.ring_fade.stop()
        self.mini.setWindowOpacity(1)

    def hide_all(self):
        self.leave_transient()
        if not self.tray or not QSystemTrayIcon.isSystemTrayAvailable():
            self.show_main()
            return
        self.invalidate_voice()
        self.hide()
        self.mini.hide()

    def show_main(self):
        self.leave_transient()
        self.invalidate_voice()
        self.mini.hide()
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self.go(0)

    def show_mini(self):
        self.leave_transient()
        self.invalidate_voice()
        self.place_ring()
        self.mini.show()
        self.mini.pulse()
        self.hide()

    def closeEvent(self, event):
        self.exiting = True
        self.close_live_desk()
        if self.briefing_panel:
            self.briefing_panel.close()
        self.state_timer.stop()
        self.screen_timer.stop()
        if self.benchmark is not None:
            self.benchmark.reject()
        if self.vision_dialog is not None:
            self.vision_dialog.shutdown()
            self.vision_dialog.reject()
        if self.online_dialog is not None:
            self.online_dialog.reject()
        self.ai.cancel()
        self.services["studio"].set_token("")
        self.close_voice()
        self.due_timer.stop()
        self.prune_timer.stop()
        self.stop_flow()
        if self.native:
            self.hotkeys.disable()
            QApplication.instance().removeNativeEventFilter(self.hotkeys)
            self.rescan_timer.stop()
        if self.worker and self.worker.isRunning():
            self.worker.wait()
        if self.tray:
            self.tray.hide()
        self.mini.close()
        event.accept()
        QApplication.quit()


def configure(app):
    # Changing the global style repolishes every existing Qt widget, including
    # closed windows awaiting disposal when several tests share one application.
    if app.property("jarvisThemeApplied"):
        return
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI" if os.name == "nt" else "DejaVu Sans"))
    app.setStyleSheet(Path(__file__).with_name("theme.qss").read_text(encoding="utf-8"))
    app.setProperty("jarvisThemeApplied", True)
