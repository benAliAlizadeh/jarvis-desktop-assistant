"""Local speech preferences and session-only microphone permissions."""
import json
from collections import deque
from functools import wraps

from PySide6.QtCore import Qt, QEvent, QProcess, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFormLayout, QPlainTextEdit, QSpinBox,
    QTabWidget, QVBoxLayout, QWidget,
)

from . import ROOT, voice_config as config
from .language import current, tr
from .widgets import ask, button, combo, label, row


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


class Voice:
    def voice_page(self, layout):
        self.audio = None
        self.op = ""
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
        page = self.page()
        head = label(tr("Local voice", "گفتار محلی"), "hello")
        self.refresh_sound = button(tr("Refresh devices", "بررسی دستگاه‌ها"), self.read_devices)
        page.addLayout(row(head, None, self.refresh_sound))
        self.sound_info = label("", "tiny")
        self.sound_info.setWordWrap(True)
        page.addWidget(self.sound_info)
        tabs = QTabWidget()
        page.addWidget(tabs, 1)

        def tab(title):
            widget = QWidget()
            tabs.addTab(widget, title)
            inner = QVBoxLayout(widget)
            inner.setContentsMargins(16, 15, 16, 15)
            inner.setSpacing(10)
            return inner

        inp = tab(tr("Microphone", "میکروفن"))
        self.v_mic = device_box()
        self.v_lang = combo([("fa", "فارسی"), ("en", "English"), ("auto", tr("Auto detect", "تشخیص خودکار"))])
        option(self.v_lang, self.voice_prefs.get("voice_lang", current()))
        self.v_model = combo([("base", "Whisper Base • INT8"), ("small", "Whisper Small • INT8")])
        option(self.v_model, self.voice_prefs.get("voice_model", "small" if config.installed("small") else "base"))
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
        form.addRow(tr("CPU model", "مدل پردازنده"), self.v_model)
        form.addRow(tr("Wake threshold", "آستانهٔ بیدارباش"), self.v_threshold)
        inp.addLayout(form)
        self.v_wake = QCheckBox(tr("Listen for “Hey Jarvis” during this session", "گوش‌به‌زنگ «Hey Jarvis» در این نشست"))
        self.v_auto = QCheckBox(tr("Run a limited set of commands without Enter", "اجرای چند فرمان محدود بدون Enter"))
        inp.addWidget(self.v_wake)
        inp.addWidget(self.v_auto)
        tip = label(tr("By default, review the transcript and press Enter. A higher threshold reduces false wakes.",
                       "پیش‌فرض، بازبینی متن و زدن Enter است. آستانهٔ بیشتر، فعال‌شدن اشتباه را کمتر می‌کند."), "tiny")
        tip.setWordWrap(True)
        inp.addWidget(tip)
        inp.addStretch()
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
        hint = label(tr("The reply mode at the bottom is saved automatically. Voice input starts off.",
                        "حالت پخش در نوار پایین خودکار ذخیره می‌شود. میکروفن هنگام شروع خاموش است."), "tiny")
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
        self.v_note = label("", "tiny")
        self.v_note.setWordWrap(True)
        page.addLayout(row(button(tr("Save preferences", "ذخیره تنظیمات"), self.save_voice, "primary"),
                           self.v_note, None))
        self.voice_status = label("", "tiny")
        self.voice_status.setWordWrap(True)
        self.wave = Wave()
        self.mute = button(tr("Mute / stop", "قطع صدا"), self.mute_audio, "danger")
        self.mute.hide()
        self.speech_mode = combo([("voice", tr("Voice input only", "پاسخ به گفتار")),
                                  ("all", tr("Read all replies", "همهٔ پاسخ‌ها")),
                                  ("off", tr("Speech off", "گفتار خاموش"))])
        self.speech_mode.setToolTip(tr("Spoken replies • saved automatically", "پخش پاسخ‌ها • انتخابت ذخیره می‌شود"))
        option(self.speech_mode, self.voice_prefs["speech_mode"])
        self.replay = button(tr("Play reply", "پخش پاسخ"), self.play_last)
        self.replay.setEnabled(False)
        status_row = row(self.wave, self.voice_status, self.replay, self.speech_mode, self.mute)
        status_row.setStretch(1, 1)
        layout.addLayout(status_row)
        self.v_engine.currentIndexChanged.connect(self.engine_changed)
        self.v_wake.clicked.connect(self.toggle_wake)
        self.v_auto.clicked.connect(self.toggle_handsfree)
        self.speech_mode.currentIndexChanged.connect(self.apply_speech_mode)
        self.v_replies.clicked.connect(lambda checked: self.choose_speech("all" if checked else "off"))
        self.populate()
        self.voice_info()
        self.v_replies.setChecked(self.audio_ready and self.speech_mode.currentData() == "all")
        self.set_phase("idle")
        self.entry.textChanged.connect(self.command_changed)
        self.entry.textEdited.connect(self.corrected_draft)
        QApplication.instance().installEventFilter(self)
        if self.tray:
            self.tray.contextMenu().addAction(tr("Mute / stop voice", "قطع میکروفن و گفتار"), self.mute_audio)

    def number(self, name, default):
        try:
            return int(self.voice_prefs.get(name, default))
        except (ValueError, TypeError):
            return default

    def voice_info(self):
        self.audio_ready = config.PYTHON.is_file() and not self.demo
        parts = [name for code, name in (("base", "Base"), ("small", "Small"), ("wake", "Hey Jarvis"),
                                         ("fa", "Piper FA"), ("en", "Piper EN")) if config.installed(code)]
        ready = tr("Models", "مدل‌ها") + " • " + " / ".join(parts) if parts else ""
        if self.demo:
            hint = tr("Voice is disabled in demo mode.", "گفتار در حالت نمایشی خاموش است.")
        elif not self.audio_ready or not parts:
            hint = tr("Close Jarvis, run Setup-Voice.bat and reopen. No mic is opened automatically.",
                      "جارویس را ببند، Setup-Voice.bat را اجرا کن و دوباره باز کن. میکروفن خودکار روشن نمی‌شود.")
        else:
            hint = ready + tr("   •   Run Setup-Voice.bat to add more.", "   •   نصب بیشتر با Setup-Voice.bat")
        self.sound_info.setText(hint)
        self.speech_mode.setVisible(self.audio_ready)
        self.replay.setVisible(self.audio_ready)
        for field in (self.v_test, self.mic_test, self.refresh_sound, self.v_replies, self.v_auto):
            field.setEnabled(self.audio_ready)
        self.v_wake.setEnabled(self.audio_ready and config.installed("wake"))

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
                       voice_speed=str(self.v_speed.value()), voice_rules=self.v_rules.toPlainText())
        options["voice_sapi_out" if self.v_engine.currentData() == "sapi" else "voice_piper_out"] = self.v_output.currentData()
        self.memory.save(**options)
        self.voice_prefs.update(options)
        self.v_note.setText(tr("Saved. Listening permissions reset on exit.", "ذخیره شد. دسترسی شنیدن با خروج خاموش می‌شود."))
        if self.op == "wake" and self.phase == "armed":
            self.abort_job()
            self.maybe_resume()

    def show_time_left(self):
        if self.phase != "loading" or not self.deadline.isActive():
            self.startup_clock.stop()
            return
        left = min(self.deadline.interval(), self.deadline.remainingTime())
        seconds = max(1, (left + 999) // 1000)
        self.voice_status.setText(self.startup_text + tr(f"   •   Timeout in {seconds} s",
                                                         f"   •   مهلت اتصال {seconds} ثانیه"))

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
            "armed": tr("Mic on   •   Say “Hey Jarvis”, pause, then speak.", "میکروفن روشن   •   بگو «هی جارویس»، مکث کن و فرمان بده."),
            "listening": tr("Listening   •   Speak now (12 s max)", "در حال شنیدن   •   صحبت کن (حداکثر ۱۲ ثانیه)"),
            "decoding": tr("Mic off   •   Transcribing locally…", "میکروفن خاموش   •   تبدیل گفتار به متن روی دستگاه…"),
            "synthesis": tr("Mic off   •   Preparing speech…", "میکروفن خاموش   •   آماده‌سازی پاسخ صوتی…"),
            "speaking": tr("Mic off   •   Speaking…", "میکروفن خاموش   •   در حال صحبت…"),
            "review": tr("Mic off   •   Review, then press Enter or clear the command.", "میکروفن خاموش   •   متن را بررسی کن، Enter بزن یا پاک کن."),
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
        self.mute.setVisible(bool(self.audio or self.v_wake.isChecked() or self.v_replies.isChecked()))
        if phase not in ("listening", "testing"):
            self.wave.push(None)
        if phase in ("error", "weak", "unclear", "silent", "silence") and hasattr(self, "state_timer"):
            self.flash("error")
        else:
            self.sync_state()

    def read_devices(self):
        if self.audio:
            self.v_wake.setChecked(False)
            self.abort_job()
        self.launch_audio({"op": "devices"})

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
        if enabled and not ask(self, tr("Quick actions", "اجرای سریع"),
                               tr("Allow voice to open Calculator, Notepad or YouTube web, greet you and report CPU/RAM without pressing Enter? Other actions still need review.",
                                  "اجرای ماشین حساب، نوت‌پد، وب یوتیوب، سلام و گزارش سیستم بدون Enter مجاز باشد؟ بقیه نیاز به بررسی دارند.")):
            self.v_auto.setChecked(False)

    def toggle_wake(self, enabled):
        if not enabled:
            self.later_wake.stop()
            if self.op == "wake":
                self.abort_job()
                self.set_phase("idle")
            return
        if not ask(self, tr("Enable wake word?", "بیدارباش روشن شود؟"),
                   tr("The microphone will listen locally while Jarvis is open, including in the tray. Stop from the window or tray menu. Audio is not saved.",
                      "با باز بودن جارویس، حتی کنار ساعت، میکروفن محلی گوش می‌دهد. از پنجره یا منوی کنار ساعت قطع کن. فایل صوتی ذخیره نمی‌شود.")):
            self.v_wake.setChecked(False)
            return
        if self.entry.text().strip():
            self.set_phase("review")
        else:
            self.resume_wake()

    def corrected_draft(self, text):
        if self.spoken_draft:
            self.spoken_draft = text

    def command_changed(self, text):
        if text.strip():
            if self.op == "wake" and self.phase in ("loading", "armed"):
                self.abort_job()
                self.set_phase("review")
            return
        self.spoken_draft = ""
        if self.phase == "review":
            self.set_phase("idle")
        self.maybe_resume()

    def maybe_resume(self, *_):
        if not self.asleep and not self.closing_audio and not self.question and self.v_wake.isChecked() and not self.entry.text().strip():
            self.later_wake.start()

    def resume_wake(self):
        if self.asleep or self.closing_audio or self.question or not self.v_wake.isChecked() or self.audio or self.entry.text().strip():
            return
        if QApplication.activeModalWidget() or self.active:
            self.later_wake.start()
            return
        self.start_listen(True)

    def voice_event(self, obj, event):
        if (event.type() in (QEvent.KeyPress, QEvent.KeyRelease) and event.key() == Qt.Key_F8
                and (self.key_held or (self.isActiveWindow() and not QApplication.activeModalWidget()))):
            if not event.isAutoRepeat():
                if event.type() == QEvent.KeyPress and not self.key_held:
                    self.key_held = self.start_listen(False)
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

    def start_listen(self, wake):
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
            self.go(6)
            self.set_phase("error", tr("Run Setup-Voice.bat or select an installed model.",
                                       "Setup-Voice.bat را اجرا کن یا مدل نصب‌شده را انتخاب کن."))
            return False
        if self.entry.text().strip():
            self.go(0)
            self.set_phase("review")
            return False
        self.pending_voice = self.entry.text()
        self.launch_audio(dict(op="wake" if wake else "listen", mic=self.v_mic.currentData(),
                               lang=self.v_lang.currentData(), model=self.v_model.currentData(),
                               sensitivity=self.v_threshold.value()))
        return True

    def finish_recording(self):
        if self.audio and self.op in ("listen", "wake") and self.phase == "listening":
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
        self.later_wake.stop()
        worker = QProcess(self)
        self.audio = worker
        self.op = job["op"]
        self.audio_step = "engine" if self.op == "speak" else "start"
        self.partial = b""
        self.final_event = None
        worker.setWorkingDirectory(str(ROOT))
        worker.setStandardErrorFile(QProcess.nullDevice())
        worker.readyReadStandardOutput.connect(lambda: self.drain(worker))
        worker.finished.connect(lambda code, status: self.job_finished(worker, code))
        worker.errorOccurred.connect(lambda problem: self.job_error(worker, problem))
        self.set_phase({"speak": "synthesis", "devices": "devices"}.get(self.op, "loading"))
        self.deadline.start({"listen": 15000, "probe": 15000, "wake": 30000, "devices": 15000}.get(self.op, 90000))
        payload = (json.dumps(job) + "\n").encode("ascii")
        worker.started.connect(lambda: worker.write(payload) if self.audio is worker else None)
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
            if event == "stage" and self.op == "speak":
                self.audio_step = data.get("step")
            elif event == "stage" and self.phase == "loading":
                self.audio_step = data.get("step")
                self.set_phase("loading")
            elif event == "level" and self.phase in ("listening", "testing"):
                if self.isVisible():
                    self.wave.push(data.get("value", 0))
            elif event in ("armed", "listening", "testing", "decoding", "speaking"):
                if event == "armed":
                    self.audio_step = "stream"
                    self.deadline.stop()
                elif event in ("listening", "testing"):
                    self.audio_step = "stream"
                    self.deadline.start(6500 if event == "testing" else 15500)
                else:
                    self.audio_step = "decode" if event == "decoding" else "output"
                    self.deadline.start(90000)
                if event == "listening" and self.op == "wake":
                    self.show_main()
                self.set_phase(event)
            elif event in ("result", "spoken", "error", "silence", "devices", "tested"):
                self.final_event = data

    def job_finished(self, worker, code):
        if self.audio is not worker:
            return
        self.drain(worker)
        self.deadline.stop()
        self.audio = None
        self.op = ""
        worker.deleteLater()
        data = self.final_event or {}
        kind = data.get("event")
        if code or kind == "error" or not kind:
            self.v_wake.setChecked(False)
            self.set_phase("error", sound_hint(data.get("step", self.audio_step)))
            if data.get("reason"):
                self.voice_status.setToolTip(data["reason"])
            return
        if kind == "devices":
            self.v_devices = data
            self.populate()
            self.v_note.setText(tr("Devices refreshed.", "دستگاه‌ها بررسی شدند."))
        if kind == "result":
            self.transcript(data["text"])
        elif kind in ("tested", "silence"):
            signal = data.get("signal")
            self.set_phase(signal if signal in ("short", "weak", "silent", "unclear") else kind)
        else:
            self.set_phase("review" if self.spoken_draft else "idle")
        self.maybe_resume()

    def transcript(self, raw):
        try:
            text = config.correct(raw, self.voice_prefs.get("voice_rules", ""))
        except ValueError:
            self.set_phase("error", "Check correction rules")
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
        self.set_phase("review")
        if self.v_auto.isChecked() and not self.pending_voice.strip() and config.quick_action(text, self.planner):
            self.submit()
            if not self.audio and not self.entry.text():
                self.set_phase("idle")

    def abort_job(self):
        self.deadline.stop()
        self.startup_clock.stop()
        self.later_wake.stop()
        self.key_held = False
        worker, self.audio = self.audio, None
        if worker:
            worker.kill()
            worker.waitForFinished(1500)
            worker.deleteLater()
        self.op = ""

    def mute_audio(self):
        if getattr(self, "online_dialog", None) is not None:
            self.online_dialog.stop()
        self.v_wake.setChecked(False)
        self.v_auto.setChecked(False)
        self.abort_job()
        self.choose_speech("off")
        self.set_phase("idle")

    def voice_timeout(self):
        if not self.audio:
            return
        self.v_wake.setChecked(False)
        self.abort_job()
        self.set_phase("error", tr("Timed out. ", "مهلت تمام شد. ") + sound_hint(self.audio_step))

    def close_voice(self):
        self.closing_audio = True
        QApplication.instance().removeEventFilter(self)
        self.mute_audio()
