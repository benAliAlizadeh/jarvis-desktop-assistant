"""Dashboard and visible activity. No polling of the network, microphone or foreground applications."""
from html import escape
from PySide6.QtCore import QPropertyAnimation, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QSystemTrayIcon, QVBoxLayout

from .language import current, tr
from .orb import Orb, STATES, anchor, caption, locate
from .personal import assistant, welcome
from .widgets import button, label, row


class Dashboard:
    def dashboard_page(self):
        page = self.page()
        self.dash_name = label("", "brand")
        self.dash_mode = label("", "tiny")
        self.personalize_btn = button(tr("Personalize", "شخصی‌سازی"), self.personalize)
        page.addLayout(row(self.dash_name, None, self.dash_mode, self.personalize_btn))
        hero = QFrame(objectName="hero")
        bar = QHBoxLayout(hero)
        bar.setContentsMargins(22, 14, 22, 14)
        bar.setSpacing(24)
        self.dash_ring = Orb(170)
        self.dash_ring.clicked.connect(self.show_mini)
        self.dash_ring.setToolTip(tr("Open floating ring", "نمایش حلقهٔ شناور"))
        bar.addWidget(self.dash_ring)
        info = QVBoxLayout()
        self.dash_welcome = label("", "dashWelcome")
        self.dash_welcome.setWordWrap(True)
        self.dash_state = label("", "aiState")
        self.dash_hint = label("", "tiny")
        self.dash_hint.setWordWrap(True)
        info.addStretch()
        for field in (self.dash_state, self.dash_welcome, self.dash_hint):
            info.addWidget(field)
        info.addSpacing(10)
        self.sleep_btn = button("", self.toggle_sleep)
        self.dash_ask = button(tr("Open assistant", "رفتن به دستیار"), lambda: self.go(0), "primary")
        info.addLayout(row(self.dash_ask, self.sleep_btn, None))
        info.addStretch()
        bar.addLayout(info, 1)
        page.addWidget(hero, 1)
        page.addWidget(label(tr("On this device", "روی این دستگاه"), "aiState"))
        metrics = QHBoxLayout()
        metrics.setSpacing(12)
        self.dash_counts = []
        self.dash_links = []
        for name, slot in ((tr("Reminders", "یادآورها"), self.open_inbox),
                           (tr("Shortcuts", "میانبرها"), lambda: self.go(1)),
                           (tr("Routines", "روال‌ها"), lambda: self.go(3))):
            tile = QFrame(objectName="box")
            box = QVBoxLayout(tile)
            box.setContentsMargins(12, 10, 12, 10)
            number = label("0", "dashValue")
            link = button(name, slot)
            self.dash_links.append(link)
            detail = label("", "tiny")
            self.dash_counts.append((number, detail))
            box.addLayout(row(number, None, link))
            box.addWidget(detail)
            metrics.addWidget(tile, 1)
        page.addLayout(metrics)
        self.dash_model = button("", lambda: self.go(7))
        self.dash_voice = button("", lambda: self.go(6))
        self.dash_float = button(tr("Floating ring", "حلقهٔ شناور"), self.show_mini, "alert")
        self.dash_hide = button(tr("Hide", "مخفی"), self.hide_all)
        self.dash_hide.setVisible(self.tray is not None)
        page.addLayout(row(self.dash_model, self.dash_voice, None, self.dash_float, self.dash_hide))
        self.dash_links.extend((self.dash_ask, self.dash_model, self.dash_voice))
        self.ring_rest = QTimer(self, interval=900, singleShot=True)
        self.ring_rest.timeout.connect(self.rest_transient)
        self.ring_fade = QPropertyAnimation(self.mini, b"windowOpacity", self)
        self.ring_fade.setDuration(180)
        self.ring_fade.finished.connect(self.mini.hide)
        self.state_timer = QTimer(self, singleShot=True)
        self.state_timer.timeout.connect(self.sync_state)
        self.flash_state = ""
        self.sleep_action = None
        if self.tray:
            menu = self.tray.contextMenu()
            self.sleep_action = menu.addAction("", self.toggle_sleep)
            menu.addAction(tr("Dashboard", "داشبورد"), self.open_dashboard)
        self.mini.dropped.connect(self.remember_ring)
        app = QApplication.instance()
        self.screen_timer = QTimer(self, singleShot=True, interval=100)
        self.screen_timer.timeout.connect(self.place_ring)
        for screen in app.screens():
            self.bind_screen(screen)
        app.screenAdded.connect(self.bind_screen)
        app.screenRemoved.connect(self.display_changed)
        app.primaryScreenChanged.connect(self.display_changed)

    def personalize(self):
        if self.asleep:
            return
        self.open_setting(2, 1)

    def open_dashboard(self):
        self.show_main()
        self.go(8)

    def refresh_dashboard(self):
        if not hasattr(self, "dash_counts"):
            return
        records = self.memory.reminders()
        due = sum(bool(r[4]) for r in records)
        upcoming = min((r[5] or r[2] for r in records if not r[4] and (r[5] or r[2])), default="")
        next_time = "\u2066" + upcoming.replace("T", " ")[:16] + "\u2069"
        detail = (tr(f"{due} due now", f"{due} موعد رسیده") if due else
                  tr("Next   ", "بعدی   ") + next_time if upcoming else tr("No upcoming alerts", "یادآوری در پیش نیست"))
        values = [(len(records), detail),
                  (len(self.memory.shortcuts()), tr("Saved locally", "ذخیره‌شده روی دستگاه")),
                  (len(self.memory.routines()), tr("Multi-step tasks", "کارهای چندمرحله‌ای"))]
        for (number, sub), (count, text) in zip(self.dash_counts, values):
            number.setText(str(count))
            sub.setText(text)
        self.sync_state()

    def sync_state(self):
        if not hasattr(self, "state_timer") or self.exiting:
            return
        if self.asleep:
            state = "sleep"
        elif self.pending_review:
            state = "review"
        elif self.phase in ("testing", "listening", "finishing"):
            state = "listening"
        elif self.phase == "speaking":
            state = "speaking"
        elif self.phase == "synthesis" and self.state_timer.isActive() and self.flash_state == "running":
            state = "running"
        elif (self.phase in ("loading", "devices", "synthesis", "decoding") or self.question
              or self.ai.operation in ("chat", "intent")):
            state = "thinking"
        elif self.active or self.media_job:
            state = "running"
        elif self.state_timer.isActive():
            state = self.flash_state
        elif self.phase == "armed":
            state = "armed"
        elif self.pages.currentIndex() == 7 and self.chat_enabled and self.ai.offline:
            state = "offline"
        else:
            state = "idle"
        if self.transient_mode:
            if self.asleep or not self.v_wake.isChecked():
                self.ring_rest.stop()
                self.ring_fade.stop()
                self.mini.hide()
            elif self.op == "wake" and self.phase == "listening":
                self.ring_rest.stop()
                self.ring_fade.stop()
                self.mini.setWindowOpacity(1)
                if not self.mini.isVisible():
                    self.place_ring()
                    self.mini.show()
            elif self.mini.isVisible():
                busy = (self.media_job or self.phase in ("decoding", "speaking", "synthesis") or self.pending_review
                        or self.background_chat is not None or self.caption_clock.isActive())
                if busy:
                    self.ring_rest.stop()
                    self.ring_fade.stop()
                    self.mini.setWindowOpacity(1)
                elif not self.ring_rest.isActive() and self.ring_fade.state() != QPropertyAnimation.Running:
                    self.ring_rest.start()
        changed = getattr(self, "activity", None) != state
        self.activity = state
        self.activity_ring.setVisible(state != "idle" and self.pages.currentIndex() != 8 and
                                      (self.pages.currentIndex() != 0 or self.cards.currentIndex() != 0))
        for orb in (self.orb, self.mini, self.dash_ring, self.activity_ring):
            orb.set_state(state)
        title = caption(state)
        self.console_state.setText("●   " + (tr("Say Jarvis", "بگو «جارویس»") if state == "armed" else title))
        if self.chat_enabled and self.ai.offline:
            chat_status = tr("Reconnect local chat", "اتصال مجدد گفت‌وگو")
        elif self.chat_enabled:
            chat_status = tr("Local chat", "گفت‌وگوی محلی") + " · " + self.provider.currentText()
        else:
            chat_status = tr("Set up local chat", "تنظیم گفت‌وگوی محلی")
        self.home_ai.setText(chat_status)
        accent = STATES[state][2] or "#73e4dc"
        for field in (self.dash_state, self.state_badge):
            field.setText("●   " + title)
            field.setStyleSheet("color: " + accent)
        transcript = self.heard_label.text()
        detail = transcript or self.passive_answer or tr("Click to restore. Drag to move.", "برای بازگشت کلیک کن. برای جابه‌جایی بکش.")
        self.mini.setToolTip("<p>" + escape(title) + "<br>" + escape(detail) + "</p>")
        if self.tray:
            if changed:
                self.tray.setIcon(QIcon(self.activity_ring.grab()))
            self.tray.setToolTip("Jarvis • " + title + "\n" + (transcript or self.passive_answer or self.voice_status.text())[:90])
        sleep_text = tr("Wake up", "بیدار شو") if self.asleep else tr("Sleep", "خواب")
        self.sleep_btn.setText(sleep_text)
        self.dash_ask.setVisible(not self.asleep)
        self.sleep_btn.setStyleSheet("background: #68e1d3; color: #09232c;" if self.asleep else "")
        self.sleep_btn.setEnabled(not self.active and not self.question)
        if self.sleep_action:
            self.sleep_action.setText(sleep_text)
        if self.asleep:
            tip = tr("Commands and microphone paused. Reminders stay active. Wake detection stays off after resume.",
                     "فرمان‌ها و میکروفن متوقف‌اند. یادآورها فعال‌اند. بعد از بیدار شدن، بیدارباش صوتی خاموش می‌ماند.")
        elif self.active or self.question:
            tip = tr("Finish the current task or press Esc before sleeping.", "برای خواب، کار فعلی را تمام کن یا Esc بزن.")
        else:
            tip = (tr("Open the assistant to type, or hold F8 to speak. Sleep pauses commands and voice.",
                      "برای تایپ به دستیار برو یا برای صحبت F8 را نگه دار. خواب فرمان‌ها و صدا را متوقف می‌کند.")
                   if self.audio_ready else
                   tr("Open the assistant to type. Set up voice from the Voice tab to talk with F8.",
                      "برای تایپ به دستیار برو. برای صحبت با F8، راه‌اندازی را در بخش صدا بررسی کن."))
        self.dash_hint.setText(tip)
        self.dash_model.setText(tr("Local AI", "هوش محلی") + "   •   " +
                                (tr("Off", "خاموش") if not self.chat_enabled else
                                 tr("Offline", "قطع") if self.ai.offline else self.provider.currentText()))
        self.dash_model.setToolTip(self.model if self.chat_enabled else "")
        self.dash_voice.setText(tr("Mic on", "میکروفن روشن") if self.phase in ("armed", "testing", "listening", "finishing")
                                else tr("Starting mic", "آماده‌سازی میکروفن") if self.phase == "loading" else
                                tr("Mic off", "میکروفن خاموش"))
        self.dash_voice.setToolTip(self.voice_status.text())

    def flash(self, state):
        self.flash_state = state
        self.state_timer.start(2600 if state == "error" else 850)
        self.sync_state()

    def toggle_sleep(self):
        if self.briefing_panel:
            self.briefing_panel.hide()
        if self.background_chat is not None:
            self.cancel_chat()
        if (QApplication.activeModalWidget() or self.active or self.question or self.online_dialog or self.vision_dialog):
            self.status.setText(tr("Finish the current task before switching modes.", "اول کار جاری را تمام کن."))
            return
        self.asleep = not self.asleep
        self.state_timer.stop()
        if self.asleep:
            self.v_wake.setChecked(False)
            self.v_auto.setChecked(False)
            self.persist_voice()
            self.abort_job()
            self.dismiss_proposal()
        self.set_phase("idle")
        self.speech_mode.setEnabled(not self.asleep)
        self.refresh_playback()
        for control in self.dash_links + [self.personalize_btn, self.alert]:
            control.setEnabled(not self.asleep)
        for index in range(8):
            self.nav.button(index).setEnabled(not self.asleep)
        self.go(8)

    def apply_prefs(self):
        prefs = self.memory.settings()
        fa = current() == "fa"
        text = welcome(prefs, fa, home=True)
        for field in (self.greeting, self.dash_welcome):
            field.setText(text if len(text) <= 100 else text[:99] + "…")
            field.setToolTip("<p>" + escape(text) + "</p>" if len(text) > 100 else "")
        self.dash_name.setText(assistant(prefs, fa))
        self.dash_mode.setText(tr("Power   •   ", "مصرف   •   ") + self.power.currentText())
        for orb in (self.orb, self.mini, self.dash_ring, self.activity_ring):
            orb.apply(prefs)
        self.place_ring()
        self.refresh_dashboard()

    def bind_screen(self, screen):
        screen.availableGeometryChanged.connect(self.display_changed)
        screen.geometryChanged.connect(self.display_changed)
        screen.logicalDotsPerInchChanged.connect(self.display_changed)
        self.display_changed()

    def display_changed(self, *_):
        if not self.exiting and self.mini.isVisible():
            self.screen_timer.start()

    def place_ring(self):
        screens = QApplication.screens()
        if self.exiting or not screens:
            return
        prefs = self.memory.settings()
        fallback = QApplication.primaryScreen() if prefs["ring_screen"] else self.screen()
        self.mini.move(locate(screens, fallback or screens[0], prefs, self.mini.width()))

    def remember_ring(self):
        screens = QApplication.screens()
        if screens and not self.exiting:
            self.memory.save(**anchor(screens, self.mini.pos(), self.mini.width()))
            self.place_ring()

    def rest_transient(self):
        if not self.transient_mode or not self.mini.isVisible():
            return
        if self.mini.motion and self.mini.power != "game":
            self.ring_fade.setStartValue(1.0)
            self.ring_fade.setEndValue(0.0)
            self.ring_fade.start()
        else:
            self.mini.hide()

    def present(self, *, open_window=False):
        mode = "assistant" if self.demo or open_window else self.memory.settings()["start_view"]
        self.restore_voice()
        if mode == "on-wake" and not self.v_wake.isChecked():
            mode = "assistant"
        if mode == "ring":
            self.show_mini()
        elif mode == "on-wake":
            self.wait_for_call()
        elif mode == "hidden" and self.tray and QSystemTrayIcon.isSystemTrayAvailable():
            self.hide_all()
        else:
            self.go(8 if mode == "dashboard" else 0)
            self.show()
