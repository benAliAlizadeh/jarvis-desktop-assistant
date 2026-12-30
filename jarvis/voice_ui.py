"""Local speech, input review, and permission-aware wake sessions."""
import json
from collections import deque
from functools import wraps
from time import monotonic, perf_counter

from PySide6.QtCore import Qt, QEvent, QProcess, QTimer
from PySide6.QtGui import QAction, QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFormLayout, QPlainTextEdit, QSpinBox,
    QLabel, QTabWidget, QVBoxLayout, QWidget,
)

from . import ROOT, voice_config as config
from .audio_duck import PlaybackDucker
from .voice_review import VoiceReview
from .language import current, tr
from .widgets import ask, button, combo, label, row
from .chat import chat_body
from .commands import key


def input_turn(method):
    """Keep the origin while a submission clears the entry or opens a dialog."""
    @wraps(method)
    def route(self, *args, **kwargs):
        if self.asleep:
            return
        previous = self.voice_turn
        self.voice_turn = previous or bool(self.spoken_draft and self.spoken_draft == self.entry.text())
        try:
            return method(self, *args, **kwargs)
        finally:
            self.voice_turn = previous
    return route


def sound_hint(step):
    return {
        "engine": tr("Could not synthesize speech. Check the selected voice in Voice → Speech.",
                     "ساخت صدا ناموفق بود. موتور گفتار را در «صدا ← پاسخ صوتی» بررسی کن."),
        "output": tr("Check the speakers, refresh devices and test the selected output.",
                     "بلندگو را بررسی کن. در «صدا» دستگاه‌ها را تازه کن و خروجی را تست کن."),
        "start": tr("Check the voice installation with Setup-Voice.bat.", "نصب صدا را با Setup-Voice.bat بررسی کن."),
        "driver": tr("Check the audio driver and reconnect your mic.", "اتصال میکروفن و درایور صدا را بررسی کن."),
        "input": tr("Refresh devices and select an available microphone.", "«بررسی دستگاه‌ها» را بزن و یک میکروفن در دسترس انتخاب کن."),
        "open": tr("Check desktop microphone access in Windows or try a different input.",
                   "مجوز میکروفن برای برنامه‌های دسکتاپ ویندوز را بررسی کن یا ورودی دیگری را امتحان کن."),
        "wake": tr("Check the wake model with Setup-Voice.bat.", "مدل بیدارباش را با Setup-Voice.bat بررسی کن."),
        "stream": tr("Mic stopped responding. Try another input in Voice.", "میکروفن پاسخ نداد. در بخش صدا ورودی دیگری را امتحان کن."),
        "decode": tr("Check your Whisper model and language.", "مدل و زبان تشخیص گفتار را بررسی کن."),
    }.get(step, tr("Check the audio device and Setup-Voice.bat.", "دستگاه صدا و نصب Setup-Voice.bat را بررسی کن."))


class Wave(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(86, 27)
        self.samples = deque([0] * 21, maxlen=21)

    def push(self, value):
        if value is None:
            self.samples = deque([0] * 21, maxlen=21)
        else:
            self.samples.append(min(100, max(0, int(value))))
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        for i, value in enumerate(self.samples):
            y = 1 + int(value ** 0.5)
            painter.setPen(QPen(QColor("#5fe4cc" if value else "#34566e"), 2))
            painter.drawLine(3 + 4*i, 13-y, 3 + 4*i, 13+y)
        painter.end()


def option(widget, value):
    index = widget.findData(value)
    if index >= 0:
        widget.setCurrentIndex(index)


def device_box():
    field = QComboBox()
    field.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    field.setMinimumContentsLength(18)
    field.setMinimumWidth(215)
    return field


def choices(widget, items, previous):
    widget.clear()
    widget.addItem(tr("System default", "پیش‌فرض سیستم"), "")
    for _, text in items:
        widget.addItem(text, text)
    if previous and widget.findData(previous) < 0:
        widget.addItem(tr("Unavailable • ", "در دسترس نیست • ") + previous, previous)
    option(widget, previous)


class HandsFree:
    def handsfree_settings(self, tab):
        page = tab(tr("Wake word and automatic actions", "بیدارباش و اجرای خودکار"))
        self.voice_serial = 0
        self.parked = self.turn_context = self.pending_review = self.background_chat = None
        self.wake_failures = 0
        self.passive_answer = ""
        self.samples_in_progress = []
        prefs = self.voice_prefs
        def stored_list(name):
            try:
                value = json.loads(prefs.get(name, "[]"))
                return value if isinstance(value, list) else []
            except ValueError:
                return []
        self.patterns = stored_list("voice_patterns")
        self.phrase_patterns = stored_list("voice_phrase_patterns")
        self.grants = stored_list("voice_grants")
        self.official = QCheckBox(tr("Always use the official YouTube website for voice", "برای فرمان صوتی همیشه وب رسمی یوتیوب را باز کن"))
        self.official.setChecked(prefs.get("voice_official", "no") == "yes")
        self.playback_ducker = PlaybackDucker()
        self.duck_audio = QCheckBox(tr("Lower playback while listening to a wake command",
                                       "کم کردن صدای موسیقی و ویدیو هنگام شنیدن فرمان"))
        self.duck_audio.setChecked(prefs.get("voice_duck", "yes") == "yes")
        self.show_heard = QCheckBox(tr("Briefly show what Jarvis heard", "متنی را که جارویس شنیده چند ثانیه نشان بده"))
        self.show_heard.setChecked(prefs.get("voice_captions") == "yes")
        self.heard_label = QLabel(self.mini, Qt.ToolTip | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput)
        self.heard_label.setObjectName("ringCard")
        self.heard_label.setLayoutDirection(self.layoutDirection())
        self.heard_label.setAttribute(Qt.WA_ShowWithoutActivating)
        self.heard_label.setTextFormat(Qt.PlainText)
        self.heard_label.setWordWrap(True)
        self.heard_label.setMargin(8)
        self.caption_clock = QTimer(self, singleShot=True, interval=5000)
        self.caption_clock.timeout.connect(self.clear_caption)
        self.allow_questions = QCheckBox(tr("Answer spoken questions with the enabled local model",
                                            "پاسخ به پرسش صوتی با مدل محلی فعال"))
        self.allow_questions.setChecked(prefs.get("voice_questions") == "yes")
        self.remember_voice = QCheckBox(tr("Restore these listening and execution permissions at startup",
                                           "مجوزهای فعلی شنیدن و اجرا را هنگام شروع جارویس بازیابی کن"))
        self.remember_voice.setChecked(prefs.get("voice_remember") == "yes")
        page.addWidget(self.v_wake)
        page.addWidget(self.v_auto)
        page.addWidget(self.duck_audio)
        page.addWidget(self.show_heard)
        page.addWidget(self.remember_voice)
        advanced = QWidget()
        options = QVBoxLayout(advanced)
        options.setContentsMargins(0, 0, 0, 0)
        self.advanced_wake = QCheckBox(tr("Advanced wake settings", "تنظیمات پیشرفتهٔ بیدارباش"))
        self.advanced_wake.toggled.connect(advanced.setVisible)
        advanced.hide()
        page.addWidget(self.advanced_wake)
        page.addWidget(advanced)
        threshold = QFormLayout()
        threshold.addRow(tr("Wake threshold", "آستانهٔ بیدارباش"), self.v_threshold)
        options.addLayout(threshold)
        options.addWidget(self.official)
        options.addWidget(self.allow_questions)
        self.target_choice = QComboBox()
        self.target_choice.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        options.addLayout(row(self.target_choice, button(tr("Allow target", "اجازه به مقصد"), self.allow_target),
                           button(tr("Revoke", "لغو مجوز"), self.revoke_target)))
        self.refresh_voice_targets()
        self.remember_voice.clicked.connect(self.persist_voice)
        for box, name in ((self.official, "voice_official"), (self.duck_audio, "voice_duck"), (self.show_heard, "voice_captions"),
                          (self.allow_questions, "voice_questions")):
            box.clicked.connect(lambda enabled, k=name: self.save_voice_choice(k, enabled))
        page.addStretch()
        pattern = tab(tr("Persian wake • experimental", "بیدارباش فارسی · آزمایشی"))
        self.pattern_word = combo([("word", "جارویس"), ("phrase", "هی جارویس")])
        self.pattern_word.currentIndexChanged.connect(self.change_pattern_word)
        pattern.addWidget(self.pattern_word)
        note = label(tr("Choose a pronunciation. In a quiet room press Sample, wait for Listening and say the selected words. Repeat three times. Only derived patterns are saved on this device.",
                        "تلفظ را انتخاب کن. در سکوت «نمونه» را بزن، تا «در حال شنیدن» صبر کن و عبارت انتخابی را بگو. سه بار تکرار کن. فقط ویژگی‌های تلفظ روی دستگاه ذخیره می‌شوند."))
        note.setWordWrap(True)
        pattern.addWidget(note)
        pattern.addLayout(row(button(tr("Sample", "نمونه"), lambda: self.voice_experiment("enroll")),
                              button(tr("Test word", "آزمون واژه"), lambda: self.voice_experiment("verify")),
                              button(tr("Delete patterns", "پاک کردن الگوها"), self.delete_patterns)))
        self.pattern_status = label("", "tiny")
        pattern.addWidget(self.pattern_status)
        pattern.addStretch()
        diag = tab(tr("Diagnostics", "تشخیص محلی"))
        diag.addWidget(self.sound_info)
        diag.addWidget(button(tr("Record one command without executing", "ضبط یک فرمان بدون اجرا"),
                              lambda: self.voice_experiment("diagnostic")))
        diag.addWidget(button(tr("Test one wake and command without executing", "آزمون یک بیدارباش و فرمان بدون اجرا"),
                              lambda: self.voice_experiment("wake_test")))
        self.diagnostic = QPlainTextEdit(readOnly=True)
        diag.addWidget(self.diagnostic)
        self.review_clock = QTimer(self, singleShot=True, interval=12000)
        self.review_clock.timeout.connect(self.expire_voice_review)
        self.review_action = QAction(self)
        self.review_action.triggered.connect(self.accept_voice_review)
        self.review_action.setVisible(False)
        self.mini.setContextMenuPolicy(Qt.ActionsContextMenu)
        self.mini.addAction(self.review_action)
        if self.tray:
            self.tray.contextMenu().addAction(self.review_action)

    def refresh_voice_targets(self):
        self.target_choice.clear()
        targets = sorted({(key(a.label), a.kind, a.target) for a in self.planner.apps.values()
                          if a.kind in ("exe", "store") and key(a.label) in self.planner.apps})
        targets.extend((name, "shortcut-exe", target) for name, (kind, target) in self.memory.shortcuts().items()
                       if kind == "exe")
        for item in self.grants:
            if isinstance(item, list) and len(item) == 3 and all(isinstance(s, str) for s in item):
                if tuple(item) not in targets:
                    targets.append(tuple(item))
        for name, kind, target in targets:
            granted = [name, kind, target] in self.grants
            self.target_choice.addItem(("✓ " if granted else "") + name + "  •  " + target,
                                       [name, kind, target])

    def allow_target(self):
        item = self.target_choice.currentData()
        if item and item not in self.grants and ask(self, tr("Allow this exact target?", "این مقصد دقیق مجاز باشد؟"),
                                                     item[0] + "\n" + item[2]):
            self.grants.append(item)
            self.save_grants()

    def revoke_target(self):
        item = self.target_choice.currentData()
        if item in self.grants:
            self.grants.remove(item)
            self.save_grants()

    def save_grants(self):
        self.memory.save(voice_grants=json.dumps(self.grants))
        self.refresh_voice_targets()
        self.invalidate_voice()

    def save_voice_choice(self, name, enabled):
        self.memory.save(**{name: "yes" if enabled else "no"})
        self.invalidate_voice()

    def persist_voice(self):
        if self.closing_audio or self.demo:
            return
        remember = self.remember_voice.isChecked()
        self.memory.save(voice_remember="yes" if remember else "no",
                         voice_wake="yes" if remember and self.v_wake.isChecked() else "no",
                         voice_auto="yes" if remember and self.v_auto.isChecked() else "no")

    def restore_voice(self):
        if self.demo or not self.remember_voice.isChecked():
            return
        self.v_auto.setChecked(self.audio_ready and self.voice_prefs.get("voice_auto") == "yes")
        self.v_wake.setChecked(self.v_wake.isEnabled() and self.voice_prefs.get("voice_wake") == "yes")
        self.maybe_resume()

    def voice_experiment(self, op):
        if self.asleep or self.question or not self.audio_ready or (self.audio and self.phase != "armed"):
            self.v_note.setText(tr("Finish the current task and check voice setup first.", "اول کار فعلی و راه‌اندازی صدا را بررسی کن."))
            return
        refs = self.phrase_patterns if self.pattern_word.currentData() == "phrase" else self.patterns
        if op == "verify" and len(refs) != 3:
            self.pattern_status.setText(tr("Record three samples first.", "اول سه نمونه بگیر."))
            return
        if op == "wake_test" and not self.v_wake.isEnabled():
            self.diagnostic.setPlainText(tr("Install Hey Jarvis or enroll a Persian wake word first.",
                                            "ابتدا Hey Jarvis را نصب کن یا واژهٔ فارسی را ثبت کن."))
            return
        if op == "enroll" and not self.samples_in_progress and not ask(self, tr("Save local patterns?", "الگو روی دستگاه ذخیره شود؟"),
                tr("After three samples save derived pronunciation features to your profile. Delete them here at any time.",
                   "بعد از سه نمونه ویژگی‌های تلفظ در پروفایل ذخیره شوند؟ هر زمان از همین‌جا می‌توانی پاکشان کنی.")):
            return
        self.abort_job()
        self.diagnostic.clear()
        self.launch_audio(dict(op=op, mic=self.v_mic.currentData(), model=self.v_model.currentData(),
                               lang=self.v_lang.currentData(), references=refs if op == "verify" else self.samples_in_progress,
                               patterns=self.patterns if op == "wake_test" else [], english=config.installed("wake"),
                               phrase_patterns=self.phrase_patterns if op == "wake_test" else [],
                               sensitivity=self.v_threshold.value(),
                               pause_ms=int(self.v_pause.currentData()) if op in ("wake_test", "diagnostic") else 640))

    def leave_voice_experiment(self, *_):
        self.diagnostic.clear()
        if self.op in ("enroll", "verify", "diagnostic", "wake_test"):
            self.abort_job()
            self.set_phase("idle")
            self.maybe_resume()

    def delete_patterns(self):
        self.abort_job()
        self.samples_in_progress.clear()
        self.patterns = []
        self.phrase_patterns = []
        self.memory.save(voice_patterns="[]", voice_phrase_patterns="[]")
        self.pattern_status.setText(tr("Patterns deleted.", "الگوها پاک شدند."))
        self.voice_info()
        if not self.v_wake.isEnabled():
            self.v_wake.setChecked(False)
            self.persist_voice()
        self.set_phase("idle")
        self.maybe_resume()

    def change_pattern_word(self, *_):
        self.leave_voice_experiment()
        self.samples_in_progress.clear()
        self.pattern_status.clear()

    def pattern_result(self, op, data):
        if op == "enroll" and data["match"]:
            self.samples_in_progress.append(data["sample"])
            n = len(self.samples_in_progress)
            self.pattern_status.setText(tr(f"{n}/3 matching samples", f"{n}/۳ نمونهٔ سازگار"))
            if n == 3:
                samples, self.samples_in_progress = self.samples_in_progress, []
                encoded = json.dumps(samples, separators=(",", ":"))
                if self.pattern_word.currentData() == "phrase":
                    self.phrase_patterns = samples
                    self.memory.save(voice_phrase_patterns=encoded)
                else:
                    self.patterns = samples
                    self.memory.save(voice_patterns=encoded)
                self.voice_info()
        else:
            self.pattern_status.setText(tr("Match", "مطابق") if data["match"] else tr("No match. Try again.", "مطابق نبود. دوباره بگو."))

    def view_mode(self):
        if self.transient_mode and not self.isVisible():
            return "on-wake"
        if self.isVisible() and self.isMinimized():
            return "minimized"
        return "main" if self.isVisible() else "ring" if self.mini.isVisible() else "tray"

    def voice_context(self):
        prefs = self.memory.settings()
        return dict(view=self.view_mode(), page=self.pages.currentIndex(), draft=self.entry.text(),
                    auto=self.v_auto.isChecked(), confirm=prefs["confirm"], browser=prefs["browser"], controls=prefs["controls"],
                    official=self.official.isChecked(), questions=self.allow_questions.isChecked(),
                    apps=self.planner.apps.copy(), shortcuts=self.memory.shortcuts(), routines=self.memory.routines(),
                    grants=tuple(map(tuple, self.grants)))

    def voice_busy(self):
        return bool(self.media_job or self.active or self.question or self.proposal or self.ai.operation in ("chat", "intent") or self.vision_dialog or
                    self.online_dialog or self.benchmark or QApplication.activeModalWidget() or
                    (self.worker and self.worker.isRunning()))

    def clear_caption(self):
        self.caption_clock.stop()
        self.heard_label.hide()
        self.heard_label.clear()
        self.sync_state()

    def caption_transcript(self, raw):
        if self.show_heard.isChecked() and raw.strip():
            message = tr("Heard • ", "شنیدم • ") + raw.strip()[:145]
            self.ring_message(message)
            if self.isVisible() and self.pages.currentIndex() == 0 and self.cards.currentIndex() == 0:
                self.display_answer(message)

    def ring_message(self, message):
        self.heard_label.setText(message)
        if self.mini.isVisible():
            bounds = self.mini.screen().availableGeometry()
            ring = self.mini.frameGeometry()
            self.heard_label.setMaximumWidth(min(300, bounds.width()))
            self.heard_label.adjustSize()
            x = min(max(ring.center().x() - self.heard_label.width()//2, bounds.left()),
                    bounds.right() - self.heard_label.width() + 1)
            y = ring.bottom() + 5
            if y + self.heard_label.height() > bounds.bottom():
                y = max(bounds.top(), ring.top() - self.heard_label.height() - 5)
            self.heard_label.move(x, y)
            self.heard_label.show()
        self.caption_clock.start()
        self.sync_state()

    def invalidate_voice(self):
        self.cancel_media()
        self.clear_caption()
        if self.background_chat is not None:
            self.cancel_chat()
        if self.op in ("listen", "wake", "enroll", "verify", "diagnostic", "wake_test") or self.pending_review or self.parked:
            self.abort_job()
            self.set_phase("idle")
        self.maybe_resume()

    def expire_voice_review(self):
        self.review_clock.stop()
        was_pending = self.pending_review is not None
        self.pending_review = None
        self.review_action.setVisible(False)
        if was_pending:
            self.set_phase("idle")
        self.maybe_resume()

    def accept_voice_review(self):
        pending = self.pending_review
        self.expire_voice_review()
        if not pending or not self.valid_wake(pending[0]):
            return
        if pending[1].route in ("allowed", "confirm"):
            self.run_spoken(pending[1], pending[0]["browser"])
        else:
            self.show_main()  # Explicit menu click. The user can review/edit their own input here.
            if not self.entry.text().strip():
                self.go(0)
                self.entry.setText(pending[1].text)
                self.spoken_draft = pending[1].text
                self.entry.setFocus()
            self.status.setText(tr("Voice request for manual review • ", "درخواست صوتی برای بررسی دستی • ") + pending[1].text)

    def valid_wake(self, context):
        return (self.v_wake.isChecked() and self.audio is None and not self.asleep and not self.exiting and not self.voice_busy()
                and context == self.voice_context())

    def assess_voice(self, raw):
        try:
            return config.speech_decision(raw, self.planner, self.voice_prefs.get("voice_rules", ""),
                                          self.official.isChecked(), self.grants)
        except ValueError:
            return config.Decision(raw, None, "repeat")

    def background_result(self, raw, context, timing, *, review_only=False):
        if not self.valid_wake(context):
            self.set_phase("idle")
            return
        decision = self.assess_voice(raw)
        if review_only:
            if decision.route == "allowed":
                decision = config.Decision(decision.text, decision.action, "confirm")
            elif decision.route not in ("confirm", "review"):
                self.set_phase("unclear")
                return
        if not self.valid_wake(context):
            self.set_phase("idle")
            return
        self.caption_transcript(raw)
        if decision.route == "question" and self.allow_questions.isChecked() and self.chat_enabled and self.model:
            self.background_chat = self.voice_serial
            self.question = decision.text
            self.ai.start("chat", self.model, chat_body(self.model, self.question, [], current()))
            self.sync_state()
        elif decision.route == "allowed" and context["auto"] and (
                decision.action.kind in ("info", "status") or context["confirm"] == "no"):
            self.run_spoken(decision, context["browser"], timing)
        elif decision.route in ("allowed", "confirm", "review"):
            self.pending_review = (context, decision)
            action = decision.action
            if decision.route == "review":
                title = tr("Review in Jarvis", "بررسی در جارویس")
            elif action.kind in ("web", "chrome_app", "link", "exe", "store", "folder"):
                title = tr("Open", "باز کردن")
            else:
                title = tr("Allow once", "تأیید فرمان")
            self.review_action.setText(title + " " + action.label[:60])
            self.review_action.setToolTip(action.fallback if action.kind == "chrome_app" else action.target or action.label)
            self.review_action.setVisible(True)
            self.review_clock.start()
            self.set_phase("review")
            self.ring_message(tr("Right-click the ring or tray icon • ", "روی حلقه یا آیکن کنار ساعت راست‌کلیک کن • ") +
                              self.review_action.text())
        else:
            self.set_phase("unclear" if decision.text else "idle")
            if decision.text:
                self.ring_message(tr("No matching command. Try saying it again.", "فرمان مشخصی پیدا نشد. دوباره بگو."))

    def run_spoken(self, decision, browser, timing=None):
        action = decision.action
        self.set_phase("idle")
        if action.kind == "live_camera":
            self.city_camera(action, browser, spoken=True)
            return
        if action.kind == "briefing":
            message = self.show_briefing(action, spoken=True)
            if action.target != "weather":
                self.voice_reply(message, from_voice=True)
            return
        if action.kind == "youtube_play":
            self.play_video(action, browser, spoken=True)
            return
        if action.kind in ("media", "proxy"):
            self.start_device_action(action, spoken=True)
            return
        if action.kind == "inbox":
            self.open_inbox()
            return
        if action.kind == "reminder":
            self.show_main()
            self.draft(action.label)
            return
        if action.kind in ("up", "down", "mute"):
            if self.memory.settings()["controls"] != "yes":
                self.ring_message(tr("Enable system controls in Windows settings in Jarvis.",
                                     "در بخش ویندوزِ جارویس، دسترسی «کنترل سیستم» را روشن کن."))
                return
            from . import desktop
            try:
                if not self.demo:
                    desktop.control(action.kind)
            except (ValueError, OSError) as exc:
                self.set_phase("error")
                self.ring_message(str(exc))
                return
            message = action.label
        elif action.kind == "status":
            from .desktop import stats
            message = stats()
        elif action.kind == "info":
            message = action.label
        else:
            try:
                if timing and "endpoint" in timing:
                    delay = round((perf_counter()-timing["endpoint"])*1000)
                    self.diagnostic.setPlaceholderText(tr(
                        f"Last launch (ms) • trailing silence {timing['tail_ms']} • endpoint to launch {delay} • model load {timing['load_ms']} • decode {timing['decode_ms']}",
                        f"آخرین اجرا (میلی‌ثانیه) • سکوت انتهایی {timing['tail_ms']} • از تشخیص سکوت تا اجرا {delay} • بارگیری مدل {timing['load_ms']} • تبدیل {timing['decode_ms']}"))
                result, focused = self.open_action(action, browser)
                if result.kind == "offer_web":
                    self.set_phase("error")
                    self.ring_message(tr("Could not open ", "باز نشد • ") + action.label)
                    return
            except (ValueError, OSError) as exc:
                self.set_phase("error")
                self.ring_message(str(exc))
                return
            if result.kind != "search":
                self.planner.last = result
            prefix = tr("Window found", "پنجره پیدا شد") if focused else tr("Launch requested", "درخواست باز کردن ارسال شد")
            message = prefix + " • " + result.label
        self.flash("running")
        self.ring_message(message)
        if self.isVisible():
            self.display_answer(message)
        self.voice_reply(message, from_voice=True)

    def diagnostic_result(self, data):
        raw = data.get("raw", data.get("text", ""))
        decision = self.assess_voice(raw)
        target = (decision.action.target or decision.action.label) if decision.action else "—"
        reason = {"repeat": tr("Unclear or incomplete", "نامشخص یا ناقص"),
                  "question": tr("Question", "پرسش"), "allowed": tr("Recognized", "مجاز"),
                  "confirm": tr("Exact destination needs approval", "مقصد مشخص نیازمند اجازه است"),
                  "review": tr("Requires review", "نیازمند بازبینی")}[decision.route]
        if data.get("event") != "result":
            reason = tr("Capture or recognition rejected", "رد شدن در ضبط یا تشخیص گفتار")
        elif data.get("review_only"):
            reason = tr("Recognition needs manual review", "نتیجهٔ تشخیص نیاز به تأیید دارد")
        elif decision.route == "allowed" and not self.v_auto.isChecked():
            reason = tr("Automatic execution is off", "مجوز اجرای خودکار خاموش است")
        elif decision.route == "allowed" and self.memory.settings()["confirm"] == "yes":
            reason = tr("Launch confirmation is on", "تأیید عمومی اجرا روشن است")
        timing = data.get("timing", {})
        lang = timing.get("language")
        language_line = [tr("Detected language", "زبان تشخیص‌داده‌شده") + " • " + lang] if lang else []
        self.diagnostic.setPlainText("\n".join([*language_line, tr("Raw", "خام") + " • " + data.get("first_pass", raw), tr("Corrected", "اصلاح‌شده") + " • " + decision.text,
            tr("Target", "مقصد") + " • " + target, reason, self.voice_status.text(),
            tr("Worker start / endpoint / model load / decode (ms)", "شروع پردازش / سکوت انتهایی / بارگذاری مدل / تبدیل (میلی‌ثانیه)")
            + " • " + " / ".join(str(v) for v in (self.process_start_ms, timing.get("tail_ms", "—"),
                                                    timing.get("load_ms", "—"), timing.get("decode_ms", "—")))]))


class Voice(HandsFree):
    def voice_page(self, layout):
        self.audio = None
        self.op = ""
        self.voice_origin = None
        self.phase = ""
        self.audio_step = ""
        self.closing_audio = False
        self.key_held = False
        self.pending_voice = ""
        self.spoken_draft = self.last_reply = ""
        self.voice_turn = self.chat_voice = False
        self.later_wake = QTimer(self, singleShot=True, interval=850)
        self.later_wake.timeout.connect(self.resume_wake)
        self.deadline = QTimer(self, singleShot=True, interval=90000)
        self.deadline.timeout.connect(self.voice_timeout)
        self.startup_clock = QTimer(self, interval=1000)
        self.startup_clock.timeout.connect(self.show_time_left)
        self.voice_prefs = self.memory.settings()
        self.v_devices = {"inputs": [], "outputs": [], "voices": [], "sapi_outputs": []}
        self.devices_loaded = False
        page = self.page()
        head = label(tr("Local voice", "گفتار محلی"), "hello")
        self.refresh_sound = button(tr("Refresh devices", "بررسی دستگاه‌ها"), self.read_devices)
        page.addLayout(row(head, None, self.refresh_sound,
                           button(tr("All settings", "همهٔ تنظیمات"), lambda: self.go(2), "quiet")))
        self.sound_info = label("", "tiny")
        self.sound_info.setWordWrap(True)

        tabs = QTabWidget()
        tabs.tabBar().hide()
        self.voice_section = QComboBox()
        self.voice_section.setAccessibleName(tr("Voice settings section", "بخش تنظیمات صدا"))
        page.addLayout(row(label(tr("Section", "بخش"), "tiny"), self.voice_section, None))
        page.addWidget(tabs, 1)
        self.voice_section.currentIndexChanged.connect(tabs.setCurrentIndex)

        def tab(title):
            widget = QWidget()
            tabs.addTab(widget, title)
            self.voice_section.addItem(title)
            inner = QVBoxLayout(widget)
            inner.setContentsMargins(16, 15, 16, 15)
            inner.setSpacing(10)
            return inner

        inp = tab(tr("Microphone", "میکروفن"))
        self.v_mic = device_box()
        self.v_lang = combo([("fa-en", tr("Persian and English", "فارسی و انگلیسی")), ("fa", "فارسی"), ("en", "English"), ("auto", tr("Auto detect", "تشخیص خودکار"))])
        option(self.v_lang, self.voice_prefs.get("voice_lang", "fa-en"))
        names = {"tinyasr": "Telegram TinyASR", "adaptive": "TinyASR + Whisper Turbo"}
        self.v_model = combo([(model, names.get(model, "Whisper " + model.title() + " • INT8")) for model in config.LISTENING_MODES])
        option(self.v_model, self.voice_prefs.get("voice_model", "small"))
        self.v_pause = combo([(str(ms), tr(f"{ms / 1000:g} seconds", f"{ms / 1000:g} ثانیه")) for ms in config.PAUSE_TIMES])
        option(self.v_pause, self.voice_prefs.get("voice_pause", "960"))
        self.v_threshold = QSpinBox()
        self.v_threshold.setRange(20, 90)
        self.v_threshold.setSuffix(" %")
        self.v_threshold.setValue(self.number("voice_threshold", 55))
        form = QFormLayout()
        self.mic_test = button(tr("Test mic · 3 s", "تست میکروفن · ۳ ثانیه"), self.test_mic)
        self.mic_test.setToolTip(tr("Check levels only. No transcription or saved audio.",
                                    "فقط بررسی سطح ورودی، بدون ذخیرهٔ صدا یا تبدیل به متن."))
        inputs = row(self.v_mic, self.mic_test)
        inputs.setStretch(0, 1)
        form.addRow(tr("Input", "ورودی"), inputs)
        form.addRow(tr("Recognition", "تشخیص گفتار"), self.v_lang)
        inp.addLayout(form)
        preset_row = row()
        self.model_presets = {}
        for model, title in (("adaptive", tr("Fast with verification", "سریع با بازشنوی")),
                             ("tinyasr", tr("Fast · TinyASR", "سریع · TinyASR")),
                             ("large-v3-turbo", tr("Accurate · Whisper Turbo", "دقیق · Whisper Turbo"))):
            preset = button(title, lambda code=model: self.choose_model_preset(code), "voiceSwitch")
            preset.setCheckable(True)
            preset.setEnabled(not self.demo and config.installed(model))
            self.model_presets[model] = preset
            preset_row.addWidget(preset)
        preset_row.addStretch()
        inp.addWidget(label(tr("Listening model", "مدل شنیدن"), "tileTitle"))
        inp.addLayout(preset_row)
        self.current_model = label("", "tiny")
        inp.addWidget(self.current_model)
        advanced_input = QCheckBox(tr("Other models and end-of-command pause", "مدل‌های دیگر و مکث پایان فرمان"))
        advanced_box = QWidget()
        extras = QFormLayout(advanced_box)
        extras.setContentsMargins(0, 0, 0, 0)
        extras.addRow(tr("Model", "مدل"), self.v_model)
        extras.addRow(tr("End pause", "مکث پایان فرمان"), self.v_pause)
        advanced_box.hide()
        advanced_input.toggled.connect(advanced_box.setVisible)
        inp.addWidget(advanced_input)
        inp.addWidget(advanced_box)
        self.v_model.currentIndexChanged.connect(self.sync_model_presets)
        for control, key_name in ((self.v_mic, "voice_mic"), (self.v_lang, "voice_lang"),
                                  (self.v_model, "voice_model"), (self.v_pause, "voice_pause")):
            control.activated.connect(lambda _, box=control, key=key_name: self.save_input_choice(key, box.currentData()))
        self.sync_model_presets()
        self.v_wake = QCheckBox(tr("Listen for “Jarvis” or “Hey Jarvis”", "با «جارویس» یا «هی جارویس» بیدار شو"))
        self.v_auto = QCheckBox(tr("Run recognized everyday commands automatically", "اجرای خودکار فرمان‌های روزمره"))
        inp.addStretch()
        self.handsfree_settings(tab)
        tabs.currentChanged.connect(self.leave_voice_experiment)
        out = tab(tr("Speech", "پاسخ صوتی"))
        self.v_engine = combo([("sapi", "Windows SAPI"), ("fa", "Piper • فارسی"),
                               ("en", "Piper • English")])
        option(self.v_engine, self.voice_prefs.get("voice_engine", current() if config.installed(current()) else "sapi"))
        self.v_speaker = device_box()
        self.v_output = device_box()
        self.v_speed = QSpinBox()
        self.v_speed.setRange(70, 140)
        self.v_speed.setSingleStep(5)
        self.v_speed.setValue(self.number("voice_speed", 100))
        self.v_speed.setSuffix(" %")
        audio = QFormLayout()
        audio.addRow(tr("Engine", "موتور گفتار"), self.v_engine)
        audio.addRow(tr("Windows voice", "صدای ویندوز"), self.v_speaker)
        audio.addRow(tr("Output", "خروجی"), self.v_output)
        audio.addRow(tr("Speed", "سرعت"), self.v_speed)
        out.addLayout(audio)
        self.v_replies = QCheckBox(tr("Read both typed and spoken replies", "خواندن پاسخ به پیام‌های تایپی و صوتی"))
        out.addWidget(self.v_replies)
        hint = label(tr("The reply mode at the bottom is saved automatically.",
                        "حالت پخش در نوار پایین خودکار ذخیره می‌شود."), "tiny")
        hint.setWordWrap(True)
        out.addWidget(hint)
        self.v_test = button(tr("Test voice", "تست صدا"), self.test_voice)
        out.addLayout(row(self.v_test, None))
        out.addStretch()
        custom = tab(tr("Corrections", "اصلاح نام‌ها"))
        custom.addWidget(label(tr("One literal replacement per line. Applied to speech only.", "هر سطر یک جایگزینی، فقط برای گفتار.")))
        self.v_rules = QPlainTextEdit()
        self.v_rules.setLayoutDirection(Qt.LeftToRight)
        self.v_rules.setPlaceholderText("you tube => YouTube\nیو تیوب => یوتیوب")
        self.v_rules.setPlainText(self.voice_prefs.get("voice_rules", ""))
        custom.addWidget(self.v_rules, 1)
        self.voice_review = VoiceReview(self, tab(tr("Recognition problems", "خطاهای شنیدن")))
        self.v_note = label("", "tiny")
        self.v_note.setWordWrap(True)
        save = button(tr("Save preferences", "ذخیره تنظیمات"), self.save_voice, "primary")
        save.hide()
        self.voice_section.currentIndexChanged.connect(lambda index: save.setVisible(index in (1, 4, 5)))
        page.addLayout(row(save, self.v_note, None))
        self.voice_status = label("", "tiny")
        self.voice_status.setWordWrap(True)
        self.review_button = button("", self.review_action.trigger, "primary")
        self.review_button.hide()
        self.review_action.changed.connect(self.sync_review_button)
        self.wave = Wave()
        self.mute = button(tr("Stop this turn", "توقف همین فرمان"), self.stop_voice_turn, "danger")
        self.mute.hide()
        self.speech_mode = combo([("voice", tr("Voice input only", "پاسخ به گفتار")),
                                  ("all", tr("Read all replies", "همهٔ پاسخ‌ها")),
                                  ("off", tr("Speech off", "گفتار خاموش"))])
        self.speech_mode.setToolTip(tr("Spoken replies • saved automatically", "پخش پاسخ‌ها • انتخابت ذخیره می‌شود"))
        option(self.speech_mode, self.voice_prefs["speech_mode"])
        self.replay = button(tr("Play reply", "پخش پاسخ"), self.play_last)
        self.replay.setEnabled(False)
        audio.addRow(tr("Read replies", "پخش پاسخ‌ها"), self.speech_mode)
        out.addWidget(self.replay)
        status_row = row(self.wave, self.voice_status, self.review_button, self.mute)
        status_row.setStretch(1, 1)
        layout.addLayout(status_row)
        self.v_engine.currentIndexChanged.connect(self.engine_changed)
        self.v_wake.clicked.connect(self.toggle_wake)
        self.v_auto.clicked.connect(self.toggle_handsfree)
        self.speech_mode.currentIndexChanged.connect(self.apply_speech_mode)
        self.v_wake.toggled.connect(self.sync_home_voice)
        self.v_auto.toggled.connect(self.sync_home_voice)
        self.speech_mode.currentIndexChanged.connect(self.sync_home_voice)
        self.sync_home_voice()
        self.v_replies.clicked.connect(lambda checked: self.choose_speech("all" if checked else "off"))
        self.populate()
        self.voice_info()
        self.v_replies.setChecked(self.audio_ready and self.speech_mode.currentData() == "all")
        self.set_phase("idle")
        self.entry.textChanged.connect(self.command_changed)
        self.entry.textEdited.connect(self.corrected_draft)
        QApplication.instance().installEventFilter(self)
        if self.tray:
            self.tray.contextMenu().addAction(tr("Turn off wake, automatic actions and speech", "خاموش کردن بیدارباش، اجرای خودکار و گفتار"), self.mute_audio)

    def number(self, name, default):
        try:
            return int(self.voice_prefs.get(name, default))
        except (ValueError, TypeError):
            return default

    def voice_info(self):
        self.audio_ready = config.PYTHON.is_file() and not self.demo
        wake_label = "Jarvis / Hey Jarvis" if config.installed("jarvis") else "Hey Jarvis"
        recognizers = [code for code in config.LISTENING_MODES if config.installed(code)]
        parts = {model: model.title() for model in recognizers}
        parts.update((code, name) for code, name in (("wake", wake_label), ("fa", "Piper FA"), ("en", "Piper EN"))
                     if config.installed(code))
        for index in range(self.v_model.count()):
            self.v_model.model().item(index).setEnabled(self.v_model.itemData(index) in recognizers)
        if recognizers and self.v_model.currentData() not in recognizers:
            option(self.v_model, recognizers[0])
        self.v_model.setEnabled(bool(recognizers))
        if self.demo:
            hint = tr("Voice is disabled in demo mode.", "گفتار در حالت نمایشی خاموش است.")
        elif not self.audio_ready:
            hint = tr("Close Jarvis, run Setup-Voice.bat and reopen to use local speech.",
                      "برای استفاده از صدای محلی، جارویس را ببند، Setup-Voice.bat را اجرا کن و دوباره باز کن.")
        elif not recognizers:
            hint = tr("Install TinyASR or Whisper with Setup-Voice.bat and reopen Jarvis.",
                      "با Setup-Voice.bat مدل TinyASR یا Whisper را نصب کن و جارویس را دوباره باز کن.")
        else:
            ready = tr("Models", "مدل‌ها") + " • " + " / ".join(parts.values())
            hint = ready + tr("   •   Run Setup-Voice.bat to add more.", "   •   نصب بیشتر با Setup-Voice.bat")
        self.sound_info.setText(hint)
        self.speech_mode.setVisible(self.audio_ready)
        self.replay.setVisible(self.audio_ready)
        for field in (self.v_test, self.mic_test, self.refresh_sound, self.v_replies, self.v_auto):
            field.setEnabled(self.audio_ready)
        self.v_wake.setEnabled(self.audio_ready and bool(recognizers) and ("wake" in parts or
                               len(self.patterns) == 3 or len(self.phrase_patterns) == 3))

    def populate(self):
        mic = self.v_mic.currentData() if self.v_mic.count() else self.voice_prefs.get("voice_mic")
        choices(self.v_mic, self.v_devices["inputs"], mic)
        choices(self.v_speaker, self.v_devices["voices"], self.v_speaker.currentData() or self.voice_prefs.get("voice_speaker"))
        self.engine_changed()

    def engine_changed(self, *_):
        sapi = self.v_engine.currentData() == "sapi"
        self.v_speaker.setEnabled(sapi)
        choices(self.v_output, self.v_devices["sapi_outputs" if sapi else "outputs"],
                self.voice_prefs.get("voice_sapi_out" if sapi else "voice_piper_out"))

    def save_voice(self):
        try:
            config.correction_pairs(self.v_rules.toPlainText())
        except ValueError:
            self.v_note.setText(tr("Use up to 24 lines: old => new", "تا ۲۴ سطر به شکل old => new"))
            return
        options = dict(voice_lang=self.v_lang.currentData(), voice_mic=self.v_mic.currentData(),
                       voice_model=self.v_model.currentData(), voice_speaker=self.v_speaker.currentData(),
                       voice_engine=self.v_engine.currentData(), voice_threshold=str(self.v_threshold.value()),
                       voice_pause=self.v_pause.currentData(),
                       voice_speed=str(self.v_speed.value()), voice_rules=self.v_rules.toPlainText())
        options["voice_sapi_out" if self.v_engine.currentData() == "sapi" else "voice_piper_out"] = self.v_output.currentData()
        self.memory.save(**options)
        self.voice_prefs.update(options)
        self.v_note.setText(tr("Preferences saved.", "تنظیمات ذخیره شد."))
        self.invalidate_voice()

    def show_time_left(self):
        if self.phase != "loading" or not self.deadline.isActive():
            self.startup_clock.stop()
            return
        left = min(self.deadline.interval(), self.deadline.remainingTime())
        seconds = max(1, (left + 999) // 1000)
        self.voice_status.setText(self.startup_text + tr(f"   •   Timeout in {seconds} s",
                                                         f"   •   مهلت اتصال {seconds} ثانیه"))

    def sync_review_button(self):
        self.review_button.setText(self.review_action.text())
        self.review_button.setToolTip(self.review_action.toolTip())
        self.review_button.setVisible(self.review_action.isVisible())

    def set_phase(self, phase, details=""):
        self.phase = phase
        captions = {
            "idle": tr("Mic off   •   Hold F8 or click Record", "میکروفن خاموش   •   F8 را نگه دار یا ضبط را بزن"),
            "loading": tr("Starting voice…", "راه‌اندازی گفتار…"),
            "cancelled": tr("Released before the mic was ready. Hold F8 until Listening or click Record.",
                            "کلید زود رها شد. تا «در حال شنیدن» صبر کن یا دکمهٔ ضبط را بزن."),
            "testing": tr("Mic test   •   Speak for 3 seconds", "تست میکروفن   •   ۳ ثانیه صحبت کن"),
            "tested": tr("Mic off   •   Input level OK", "میکروفن خاموش   •   سطح ورودی مناسب است"),
            "short": tr("Too short. Speak after Listening appears.", "ضبط خیلی کوتاه بود. بعد از «در حال شنیدن» صحبت کن."),
            "silent": tr("No input signal. Check mute and your selected mic.", "سیگنالی نرسید. قطع نبودن صدا و ورودی انتخاب‌شده را بررسی کن."),
            "weak": tr("Low input level. Move closer or raise the mic level.", "صدای ورودی ضعیف است. نزدیک‌تر صحبت کن یا سطح میکروفن را بالا ببر."),
            "unclear": tr("Audio received. Check recognition language and repeat.", "صدا دریافت شد. زبان تشخیص گفتار را بررسی کن و دوباره بگو."),
            "finishing": tr("Finishing recording…", "پایان ضبط…"),
            "devices": tr("Checking sound devices…", "بررسی دستگاه‌های صوتی…"),
            "armed": tr("Mic on • Waiting for wake word", "میکروفن روشن • منتظر بیدارباش"),
            "incomplete": tr("Incomplete audio. Please repeat.", "صدا ناقص بود. دوباره بگو."),
            "clipped": tr("Input overloaded. Lower mic gain.", "صدا اشباع شده. سطح میکروفن را کمتر کن."),
            "listening": tr("Listening   •   Speak now (12 s max)", "در حال شنیدن   •   صحبت کن (حداکثر ۱۲ ثانیه)"),
            "decoding": tr("Mic off   •   Transcribing locally…", "میکروفن خاموش   •   تبدیل گفتار به متن روی دستگاه…"),
            "synthesis": tr("Mic off   •   Preparing speech…", "میکروفن خاموش   •   آماده‌سازی پاسخ صوتی…"),
            "speaking": tr("Mic off   •   Speaking…", "میکروفن خاموش   •   در حال صحبت…"),
            "review": (tr("Waiting for your confirmation", "منتظر تأیید فرمان") if self.pending_review else
                       tr("Mic off   •   Review, then press Enter or clear the command.", "میکروفن خاموش   •   متن را بررسی کن، Enter بزن یا پاک کن.")),
            "silence": tr("No speech detected. Check input and try again.", "گفتاری تشخیص داده نشد. ورودی را بررسی کن."),
            "error": tr("Voice unavailable", "خطای صدا"),
        }
        title = tr("Asleep   •   Microphone off", "خواب   •   میکروفن خاموش") if self.asleep else captions.get(phase, phase)
        if phase == "loading":
            title = {
                "driver": tr("Loading audio driver…", "راه‌اندازی درایور صدا…"),
                "input": tr("Checking selected mic…", "بررسی میکروفن انتخاب‌شده…"),
                "open": tr("Opening microphone…", "اتصال به میکروفن…"),
                "wake": tr("Loading wake detector…", "بارگیری مدل بیدارباش…"),
            }.get(self.audio_step, title)
        self.voice_status.setText(title + (" • " + details[:135] if details else ""))
        if phase == "loading":
            self.startup_text = title
            self.startup_clock.start()
        else:
            self.startup_clock.stop()
        self.voice_status.setToolTip(details)
        cancelling = phase == "loading" and self.op == "listen"
        self.rec.setText(tr("Cancel", "لغو") if cancelling else
                         tr("Finish", "پایان") if phase == "listening" else tr("Record", "ضبط"))
        self.rec.setEnabled(not self.audio or cancelling or phase in ("armed", "listening") or self.op == "speak")
        self.refresh_playback()
        self.mic_test.setEnabled(self.audio_ready and (not self.audio or phase == "armed"))
        self.mute.setVisible(bool(self.audio and phase not in ("armed", "idle")))
        if phase not in ("listening", "testing"):
            self.wave.push(None)
        if phase in ("error", "weak", "unclear", "silent", "silence", "clipped", "incomplete") and hasattr(self, "state_timer"):
            self.flash("error")
        else:
            self.sync_state()

    def read_devices(self):
        if self.audio:
            self.abort_job()
        self.launch_audio({"op": "devices"})

    def load_input_devices(self):
        if (self.native and self.audio_ready and not self.devices_loaded and not self.question
                and (not self.audio or self.phase == "armed")):
            self.read_devices()

    def choose_model_preset(self, model):
        option(self.v_model, model)
        self.save_input_choice("voice_model", model)
        self.sync_model_presets()

    def sync_model_presets(self, *_):
        model = self.v_model.currentData()
        for code, preset in self.model_presets.items():
            preset.setChecked(code == model)
        self.current_model.setText(tr("Selected", "مدل انتخابی") + " · " + self.v_model.currentText())

    def save_input_choice(self, key, value):
        if not self.demo:
            self.memory.save(**{key: value})
            self.voice_prefs[key] = value
            self.v_note.setText(tr("Saved on this device.", "روی همین دستگاه ذخیره شد."))
            self.invalidate_voice()

    def test_mic(self):
        if self.question:
            self.v_note.setText(tr("Press Esc to stop the response first.", "ابتدا با Esc پاسخ را متوقف کن."))
            return
        if not self.audio_ready or (self.audio and self.phase != "armed"):
            return
        self.v_note.clear()
        if self.audio:
            self.abort_job()
        self.launch_audio(dict(op="probe", mic=self.v_mic.currentData()))

    def toggle_handsfree(self, enabled):
        self.persist_voice()
        self.invalidate_voice()

    def toggle_wake(self, enabled):
        if not enabled:
            self.invalidate_voice()
            self.persist_voice()
            return
        self.persist_voice()
        self.wake_failures = 0
        self.resume_wake()

    def corrected_draft(self, text):
        if self.spoken_draft:
            self.spoken_draft = text

    def command_changed(self, text):
        if self.op == "wake" or self.pending_review:
            self.invalidate_voice()
        if text.strip():
            return
        self.spoken_draft = ""
        if self.phase == "review":
            self.set_phase("idle")
        self.maybe_resume()

    def maybe_resume(self, *_):
        if (not self.asleep and not self.closing_audio and not self.question and self.v_wake.isChecked()
                and not self.audio and not self.pending_review and not self.later_wake.isActive()):
            self.later_wake.start()

    def resume_wake(self):
        if self.asleep or self.closing_audio or not self.v_wake.isChecked() or self.audio or self.pending_review:
            return
        if self.voice_busy() or (self.isVisible() and self.entry.text().strip()):
            self.later_wake.start()
            return
        self.start_listen(True)

    def voice_event(self, obj, event):
        if self.op == "wake" or self.pending_review:
            if ((event.type() == QEvent.Show and isinstance(obj, QWidget) and obj.isModal())
                    or (obj is self and event.type() == QEvent.WindowStateChange)):
                self.invalidate_voice()
        if (event.type() in (QEvent.KeyPress, QEvent.KeyRelease) and event.key() == Qt.Key_F8
                and (self.key_held or (self.isActiveWindow() and not QApplication.activeModalWidget()))):
            if not event.isAutoRepeat():
                if event.type() == QEvent.KeyPress and not self.key_held:
                    self.key_held = self.start_listen(False, origin="F8")
                elif event.type() == QEvent.KeyRelease and self.key_held:
                    self.key_held = False
                    self.finish_recording()
            return True
        if obj == self and event.type() == QEvent.WindowDeactivate and self.key_held:
            self.key_held = False
            self.finish_recording()
        return False

    def click_record(self):
        if self.phase == "loading" and self.op == "listen":
            self.abort_job()
            self.set_phase("idle")
            self.maybe_resume()
        elif self.phase == "listening":
            self.finish_recording()
        else:
            self.start_listen(False)

    def start_listen(self, wake, *, origin="button"):
        if self.asleep:
            return False
        if self.question:
            self.ai_notice(tr("Press Esc before recording.", "قبل از ضبط، با Esc پاسخ را متوقف کن."))
            return False
        if self.audio:
            if self.phase != "armed" and self.op != "speak":
                return False
            self.abort_job()
        if not self.audio_ready or not config.installed(self.v_model.currentData()):
            self.v_wake.setChecked(False)
            if not wake:
                self.go(6)
            self.set_phase("error", tr("Run Setup-Voice.bat or select an installed model.",
                                       "Setup-Voice.bat را اجرا کن یا مدل نصب‌شده را انتخاب کن."))
            return False
        if self.entry.text().strip() and not wake:
            self.go(0)
            self.set_phase("review")
            return False
        self.pending_voice = self.entry.text()
        self.launch_audio(dict(op="wake" if wake else "listen", mic=self.v_mic.currentData(),
                               origin="wake" if wake else origin,
                               quick=self.v_auto.isChecked() and not wake, captions=wake and self.show_heard.isChecked(),
                               lang=self.v_lang.currentData(), model=self.v_model.currentData(),
                               sensitivity=self.v_threshold.value(), english=config.installed("wake"),
                               pause_ms=int(self.v_pause.currentData()),
                               phrase_patterns=self.phrase_patterns if wake else [],
                               patterns=self.patterns if wake else []))
        return True

    def finish_recording(self):
        if self.op == "wake" and self.phase == "listening":
            self.abort_job()
            self.set_phase("idle")
            self.maybe_resume()
        elif self.audio and self.op == "listen" and self.phase == "listening":
            self.deadline.start(5000)
            self.set_phase("finishing")
            self.audio.write(b"1")
        elif self.audio and self.op == "listen" and self.phase == "loading":
            self.abort_job()
            self.set_phase("cancelled")
            self.maybe_resume()

    def test_voice(self):
        engine = self.v_engine.currentData()
        fa = engine == "fa" or (engine == "sapi" and current() == "fa")
        self.voice_reply("سلام. آماده هستم." if fa else "Hello. Jarvis is ready.", test=True)

    def choose_speech(self, mode):
        if mode != self.speech_mode.currentData():
            option(self.speech_mode, mode)
        else:
            self.apply_speech_mode()

    def apply_speech_mode(self, *_):
        mode = self.speech_mode.currentData()
        self.v_replies.setChecked(mode == "all")
        if not self.demo and not self.closing_audio:
            self.memory.save(speech_mode=mode)
        if mode == "off":
            self.stop_playback()
        self.set_phase(self.phase)

    def refresh_playback(self):
        active = self.audio is not None and self.op == "speak"
        self.replay.setText(tr("Stop speech", "توقف پخش") if active else tr("Play reply", "پخش پاسخ"))
        self.replay.setEnabled(not self.asleep and self.audio_ready and (active or bool(self.last_reply and
                               (not self.audio or self.phase == "armed") and not getattr(self, "question", ""))))

    def stop_playback(self):
        if self.op == "speak":
            self.abort_job()
            self.set_phase("review" if self.spoken_draft else "idle")
            self.maybe_resume()

    def play_last(self):
        if self.op == "speak":
            self.stop_playback()
        elif self.last_reply and not self.question:
            self.voice_reply(self.last_reply, test=True, chat=True)

    def voice_reply(self, text, test=False, chat=False, from_voice=False):
        if self.asleep or self.demo or self.closing_audio or not self.audio_ready:
            return
        if chat:
            text = config.spoken_answer(text)
        if not test:
            self.last_reply = text
            self.refresh_playback()
            if not (self.v_replies.isChecked() or
                    (self.speech_mode.currentData() == "voice" and (self.voice_turn or from_voice))):
                return
        if not text or (self.audio and self.op not in ("speak", "wake") and self.phase != "armed"):
            return
        if self.audio and self.phase in ("listening", "finishing", "decoding"):
            return
        if self.audio:
            self.abort_job()
        engine = self.v_engine.currentData()
        if engine != "sapi" and not config.installed(engine):
            self.set_phase("error", tr("Install the selected Piper voice first.", "اول صدای انتخاب‌شده را نصب کن."))
            self.maybe_resume()
            return
        self.launch_audio(dict(op="speak", text=text if chat else text[:280], chat=chat,
                               engine=engine, speed=self.v_speed.value()/100,
                               speaker=self.v_speaker.currentData(), output=self.v_output.currentData()))

    def launch_audio(self, job):
        if self.asleep or self.closing_audio or self.demo or self.audio:
            return
        if self.pending_review:
            self.expire_voice_review()
        self.later_wake.stop()
        self.op = job["op"]
        if self.op in ("wake", "listen", "diagnostic", "wake_test") and self.voice_review.enabled.isChecked():
            job["review_errors"] = True
        self.voice_origin = job.get("origin", self.op)
        self.voice_view = self.view_mode()
        self.voice_serial += 1
        self.turn_context = self.voice_context() if self.op == "wake" else None
        if self.op == "wake":
            job["turn"] = self.voice_serial
        warm = self.op == "wake" and self.parked is not None
        worker = self.parked if warm else QProcess(self)
        if warm:
            self.parked = None
        self.audio = worker
        self.audio_step = "engine" if self.op == "speak" else "start"
        self.partial = b""
        self.final_event = None
        self.set_phase({"speak": "synthesis", "devices": "devices"}.get(self.op, "loading"))
        self.deadline.start({"listen": 15000, "probe": 15000, "wake": 30000, "devices": 15000}.get(self.op, 90000))
        payload = (json.dumps(job) + "\n").encode("ascii")
        self.process_start_ms = 0
        if warm:
            worker.write(payload)
            return
        started = monotonic()
        def ready():
            if self.audio is worker:
                self.process_start_ms = round((monotonic()-started)*1000)
                worker.write(payload)
        worker.setWorkingDirectory(str(ROOT))
        worker.setStandardErrorFile(QProcess.nullDevice())
        worker.readyReadStandardOutput.connect(lambda: self.drain(worker))
        worker.finished.connect(lambda code, status: self.job_finished(worker, code))
        worker.errorOccurred.connect(lambda problem: self.job_error(worker, problem))
        worker.started.connect(ready)
        worker.start(str(config.PYTHON), ["-u", "-X", "utf8", "-m", "jarvis.voice_worker"])

    def job_error(self, worker, problem):
        if self.audio is worker and problem == QProcess.FailedToStart:
            self.final_event = {"event": "error", "reason": "Run Setup-Voice.bat"}
            self.job_finished(worker, 1)

    def drain(self, worker):
        if self.audio is not worker:
            return
        self.partial += bytes(worker.readAllStandardOutput())
        while b"\n" in self.partial:
            raw, self.partial = self.partial.split(b"\n", 1)
            try:
                data = json.loads(raw)
            except (ValueError, UnicodeError):
                continue
            if not isinstance(data, dict):
                continue
            event = data.get("event")
            if self.op == "wake" and data.get("turn") != self.voice_serial:
                continue
            if self.op == "wake":
                if event == "listening" and self.duck_audio.isChecked():
                    self.playback_ducker.begin(config.PYTHON)
                elif event in ("decoding", "silence", "result", "error", "parked"):
                    self.playback_ducker.end()
            if event == "parked" and self.op == "wake":
                self.parked = worker
                self.finish_audio(0)
                return
            if event == "heartbeat" and self.phase == "armed":
                self.deadline.start(8000)
                continue
            if event == "stage" and self.op == "speak":
                self.audio_step = data.get("step")
            elif event == "stage" and self.phase == "loading":
                self.audio_step = data.get("step")
                self.set_phase("loading")
            elif event == "level" and self.phase in ("listening", "testing"):
                if self.isVisible():
                    self.wave.push(data.get("value", 0))
            elif event in ("armed", "listening", "testing", "decoding", "speaking"):
                if event == "listening":
                    self.clear_caption()
                    self.passive_answer = ""
                if event == "armed":
                    self.audio_step = "stream"
                    self.state_timer.stop()
                    self.deadline.start(8000)
                elif event in ("listening", "testing"):
                    self.audio_step = "stream"
                    self.deadline.start(6500 if event == "testing" else 15500)
                else:
                    self.audio_step = "decode" if event == "decoding" else "output"
                    self.deadline.start(90000)
                self.set_phase(event)
            elif event in ("result", "spoken", "error", "silence", "devices", "tested", "pattern") and self.final_event is None:
                self.final_event = data

    def job_finished(self, worker, code):
        if self.parked is worker:
            self.parked = None
            worker.deleteLater()
            return
        if self.audio is not worker:
            return
        self.drain(worker)
        worker.deleteLater()
        if self.audio is worker:
            self.finish_audio(code)
        elif self.parked is worker:
            self.parked = None

    def log_voice_result(self, op, data, failed, context):
        if not self.voice_review.enabled.isChecked() or op not in ("listen", "wake", "diagnostic", "wake_test"):
            return
        if op == "wake" and not self.valid_wake(context):
            return
        raw = data.get("first_pass") or data.get("raw") or data.get("text", "")
        if failed:
            self.voice_review.record("", "device")
        elif data.get("event") == "silence":
            self.voice_review.record(raw, data.get("signal", "unclear"))
        elif data.get("event") == "result":
            if data.get("review_only"):
                self.voice_review.record(raw, "uncertain")
            elif op != "listen" or self.v_auto.isChecked():
                if self.assess_voice(data["text"]).route == "repeat":
                    self.voice_review.record(raw, "unmatched")

    def finish_audio(self, code):
        self.playback_ducker.end()
        self.deadline.stop()
        op, context = self.op, self.turn_context
        self.audio = None
        self.op = ""
        data = self.final_event or {}
        self.final_event = None
        kind = data.get("event")
        self.log_voice_result(op, data, code or kind == "error" or not kind, context)
        unclear = kind == "silence" and data.get("signal") == "unclear"
        if not code and (unclear or data.get("review_only")):
            rules = self.voice_prefs.get("voice_rules", "")
            primary = data.get("first_pass") or data.get("raw", "")
            if rules and primary and not config.protected_speech(data.get("text") or primary):
                decision = self.assess_voice(primary)
                if decision.route == "allowed" and config.correct(primary, rules) != config.correct(primary, ""):
                    # A personal correction can recover a weak reading; keep its review requirement.
                    kind = "result"
                    data = dict(data, event=kind, text=primary, raw=primary, review_only=True)
        if code or kind == "error" or not kind:
            self.abort_job()
            self.set_phase("error", sound_hint(data.get("step", self.audio_step)))
            if data.get("reason"):
                self.voice_status.setToolTip(data["reason"])
            if op in ("diagnostic", "wake_test"):
                self.diagnostic_result(data)
            if op == "wake" and self.wake_failures == 0:
                self.wake_failures += 1
                self.maybe_resume()
            elif op == "wake":
                self.v_wake.setChecked(False)
            else:
                self.maybe_resume()
            return
        if op == "wake" and data.get("signal") == "incomplete":
            self.wake_failures += 1
            if self.wake_failures >= 2:
                self.v_wake.setChecked(False)
                self.abort_job()
        elif op == "wake":
            self.wake_failures = 0
        if kind == "devices":
            self.devices_loaded = True
            self.v_devices = data
            self.populate()
            self.v_note.setText(tr("Devices refreshed.", "دستگاه‌ها بررسی شدند."))
        if op in ("diagnostic", "wake_test"):
            self.set_phase("idle" if kind == "result" else data.get("signal", "unclear"))
            self.diagnostic_result(data)
        elif kind == "pattern":
            self.pattern_result(op, data)
            self.set_phase("idle")
        elif kind == "result" and op == "wake":
            self.background_result(data["text"], context, data.get("timing", {}), review_only=data.get("review_only", False))
        elif kind == "result" and self.voice_origin in ("F8", "button") and self.voice_view != self.view_mode():
            self.set_phase("idle")
        elif kind == "result":
            self.transcript(data["text"], review_only=data.get("review_only", False),
                            first_pass=data.get("first_pass", ""))
        elif kind in ("tested", "silence"):
            if op == "wake" and self.valid_wake(context):
                self.caption_transcript(data.get("raw", ""))
            signal = data.get("signal")
            if op == "probe":
                self.v_note.setText(tr("Microphone received sound.", "میکروفن صدا دریافت کرد.") if signal == "ok" else
                                    tr("Check your input device and its level.", "دستگاه ورودی و میزان صدای آن را بررسی کن."))
            if op in ("verify", "enroll"):
                self.pattern_status.setText(tr("Repeat one clear word, about 0.2–1.6 seconds.", "واژه را واضح در حدود ۰٫۲ تا ۱٫۶ ثانیه تکرار کن."))
            if op == "wake" and signal in ("silent", "short"):
                self.set_phase("idle")
            else:
                self.set_phase(signal if signal in ("short", "weak", "silent", "unclear", "clipped", "incomplete") else kind)
        else:
            self.set_phase("review" if self.spoken_draft else "idle")
        self.maybe_resume()

    def transcript(self, raw, *, review_only=False, first_pass=""):
        try:
            rules = "" if config.protected_speech(raw) else self.voice_prefs.get("voice_rules", "")
            text = config.correct(raw, rules)
            if not config.protected_speech(raw):
                text = config.colloquial_command(text)
        except ValueError:
            self.set_phase("error", tr("Check correction rules.", "قواعد اصلاح گفتار را بررسی کن."))
            return
        if not text:
            self.set_phase("silence")
            return
        if QApplication.activeModalWidget() or self.entry.text() != self.pending_voice or self.active:
            self.set_phase("error", tr("Busy or command changed. Please repeat.", "فرمان تغییر کرد یا برنامه مشغول است. تکرار کن."))
            return
        self.show_main()
        self.entry.setText(text)
        self.spoken_draft = text
        first_reading = tr("First reading", "برداشت اول") + " • " + first_pass if first_pass else ""
        self.set_phase("review", first_reading)
        decision = self.assess_voice(raw) if self.v_auto.isChecked() and not review_only else None
        if decision and not self.pending_voice.strip() and decision.route == "allowed":
            self.submit(reviewed=decision.action)
            if not self.audio and not self.entry.text():
                self.set_phase("idle")

    def abort_job(self):
        self.playback_ducker.end()
        self.review_clock.stop()
        self.review_action.setVisible(False)
        self.pending_review = None
        self.turn_context = None
        self.deadline.stop()
        self.startup_clock.stop()
        self.later_wake.stop()
        self.key_held = False
        worker, self.audio = self.audio, None
        for process in (worker, self.parked):
            if process:
                process.finished.connect(process.deleteLater)
                process.closeWriteChannel()
                process.kill()
        self.parked = None
        self.op = ""

    def stop_voice_turn(self):
        if self.background_chat is not None:
            self.cancel_chat()
        self.clear_caption()
        self.abort_job()
        self.set_phase("idle")
        self.maybe_resume()

    def mute_audio(self):
        self.cancel_media()
        self.clear_caption()
        self.passive_answer = ""
        self.diagnostic.clear()
        if getattr(self, "online_dialog", None) is not None:
            self.online_dialog.stop()
        self.v_wake.setChecked(False)
        self.v_auto.setChecked(False)
        self.persist_voice()
        if self.background_chat is not None:
            self.cancel_chat()
        self.abort_job()
        self.choose_speech("off")
        self.set_phase("idle")

    def voice_timeout(self):
        if not self.audio:
            return
        if self.op in ("listen", "wake", "diagnostic", "wake_test"):
            self.voice_review.record("", "device")
        retry = self.op == "wake" and self.wake_failures == 0
        if retry:
            self.wake_failures += 1
        elif self.op == "wake":
            self.v_wake.setChecked(False)
        self.abort_job()
        self.set_phase("error", tr("Timed out. ", "مهلت تمام شد. ") + sound_hint(self.audio_step))
        self.maybe_resume()

    def close_voice(self):
        self.closing_audio = True
        self.voice_review.close()
        self.playback_ducker.close()
        QApplication.instance().removeEventFilter(self)
        self.mute_audio()
