"""Session-scoped audio controls. Start an isolated worker only for an explicit task."""
import json
from collections import deque

from PySide6.QtCore import Qt, QEvent, QProcess, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFormLayout, QPlainTextEdit, QSpinBox,
    QTabWidget, QVBoxLayout, QWidget,
)

from . import ROOT, voice_config as config
from .language import current, tr
from .widgets import ask, button, combo, label, row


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
        self.closing_audio = False
        self.key_held = False
        self.pending_voice = ""
        self.later_wake = QTimer(self, singleShot=True, interval=850)
        self.later_wake.timeout.connect(self.resume_wake)
        self.deadline = QTimer(self, singleShot=True, interval=90000)
        self.deadline.timeout.connect(self.voice_timeout)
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
        form.addRow(tr("Input", "ورودی"), self.v_mic)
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
        self.v_engine = combo([("sapi", "Windows SAPI"), ("fa", "Piper • فارسی (Amir)"),
                               ("en", "Piper • English (Lessac)")])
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
        self.v_replies = QCheckBox(tr("Speak assistant replies during this session", "خواندن پاسخ‌ها در این نشست"))
        out.addWidget(self.v_replies)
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
        status_row = row(self.wave, self.voice_status, self.mute)
        status_row.setStretch(1, 1)
        layout.addLayout(status_row)
        self.v_engine.currentIndexChanged.connect(self.engine_changed)
        self.v_wake.clicked.connect(self.toggle_wake)
        self.v_auto.clicked.connect(self.toggle_handsfree)
        self.v_replies.clicked.connect(lambda: self.set_phase(self.phase))
        self.populate()
        self.voice_info()
        self.set_phase("idle")
        self.entry.textChanged.connect(self.command_changed)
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
        for field in (self.v_test, self.refresh_sound, self.v_replies, self.v_auto):
            field.setEnabled(self.audio_ready)
        self.v_wake.setEnabled(self.audio_ready and config.installed("wake"))

    def populate(self):
        choices(self.v_mic, self.v_devices["inputs"], self.v_mic.currentData() or self.voice_prefs.get("voice_mic"))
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

    def set_phase(self, phase, details=""):
        self.phase = phase
        captions = {
            "idle": tr("Mic off   •   Hold F8 or click Record", "میکروفن خاموش   •   F8 را نگه دار یا ضبط را بزن"),
            "loading": tr("Starting voice… Wait for Listening.", "در حال آماده‌سازی… منتظر «در حال شنیدن» باش."),
            "devices": tr("Checking sound devices…", "بررسی دستگاه‌های صوتی…"),
            "armed": tr("Mic on   •   Say “Hey Jarvis”, pause, then speak.", "میکروفن روشن   •   بگو «هی جارویس»، مکث کن و فرمان بده."),
            "listening": tr("Listening   •   Speak now (12 s max)", "در حال شنیدن   •   صحبت کن (حداکثر ۱۲ ثانیه)"),
            "decoding": tr("Mic off   •   Transcribing locally…", "میکروفن خاموش   •   تبدیل گفتار به متن روی دستگاه…"),
            "speaking": tr("Mic off   •   Speaking…", "میکروفن خاموش   •   در حال صحبت…"),
            "review": tr("Mic off   •   Review, then press Enter or clear the command.", "میکروفن خاموش   •   متن را بررسی کن، Enter بزن یا پاک کن."),
            "silence": tr("No speech detected. Check input and try again.", "گفتاری تشخیص داده نشد. ورودی را بررسی کن."),
            "error": tr("Voice unavailable", "خطای صدا"),
        }
        title = captions.get(phase, phase)
        self.voice_status.setText(title + (" • " + details[:135] if details else ""))
        self.voice_status.setToolTip(details)
        self.rec.setText(tr("Finish", "پایان") if phase == "listening" else tr("Record", "ضبط"))
        self.mute.setVisible(bool(self.audio or self.v_wake.isChecked() or self.v_replies.isChecked()))
        if phase != "listening":
            self.wave.push(None)
        for orb in (self.orb, self.mini):
            orb.audio_state = phase
            if orb.isVisible():
                orb.update()
        if self.tray:
            self.tray.setToolTip("Jarvis • " + title[:85])

    def read_devices(self):
        if self.audio:
            self.mute_audio()
        self.launch_audio({"op": "devices"})

    def toggle_handsfree(self, enabled):
        if enabled and not ask(self, tr("Quick actions", "اجرای سریع"),
                               tr("Allow voice to open Calculator, Notepad or YouTube web, greet you and report CPU/RAM without pressing Enter? Other actions still need review.",
                                  "اجرای ماشین حساب، نوت‌پد، وب یوتیوب، سلام و گزارش سیستم بدون Enter مجاز باشد؟ بقیه نیاز به بررسی دارند.")):
            self.v_auto.setChecked(False)

    def toggle_wake(self, enabled):
        if not enabled:
            self.mute_audio()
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

    def command_changed(self, text):
        if text.strip():
            if self.op == "wake" and self.phase in ("loading", "armed"):
                self.abort_job()
                self.set_phase("review")
            return
        if self.phase == "review":
            self.set_phase("idle")
        self.maybe_resume()

    def maybe_resume(self, *_):
        if not self.closing_audio and not self.question and self.v_wake.isChecked() and not self.entry.text().strip():
            self.later_wake.start()

    def resume_wake(self):
        if self.closing_audio or self.question or not self.v_wake.isChecked() or self.audio or self.entry.text().strip():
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
        if self.phase == "listening":
            self.finish_recording()
        else:
            self.start_listen(False)

    def start_listen(self, wake):
        if self.question:
            self.ai_notice(tr("Press Esc before recording.", "قبل از ضبط، با Esc پاسخ را متوقف کن."))
            return False
        if self.audio:
            if self.phase != "armed":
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
            self.audio.write(b"1")
            self.set_phase("decoding")
        elif self.audio and self.op == "listen" and self.phase == "loading":
            self.abort_job()
            self.set_phase("silence")
            self.maybe_resume()

    def test_voice(self):
        engine = self.v_engine.currentData()
        fa = engine == "fa" or (engine == "sapi" and current() == "fa")
        self.voice_reply("سلام. آماده هستم." if fa else "Hello. Jarvis is ready.", test=True)

    def voice_reply(self, text, test=False, chat=False):
        if self.demo or self.closing_audio or not (test or self.v_replies.isChecked()):
            return
        if self.audio and self.phase not in ("armed", "speaking") and self.op != "wake":
            return
        if self.audio and self.phase in ("listening", "decoding"):
            return
        self.abort_job()
        engine = self.v_engine.currentData()
        if engine != "sapi" and not config.installed(engine):
            self.set_phase("error", tr("Install the selected Piper voice first.", "اول صدای انتخاب‌شده را نصب کن."))
            self.maybe_resume()
            return
        if chat:
            text = config.spoken_answer(text)
            if not text:
                return
        self.launch_audio(dict(op="speak", text=text if chat else text[:280], chat=chat,
                               engine=engine, speed=self.v_speed.value()/100,
                               speaker=self.v_speaker.currentData(), output=self.v_output.currentData()))

    def launch_audio(self, job):
        if self.closing_audio or self.demo or self.audio:
            return
        self.later_wake.stop()
        worker = QProcess(self)
        self.audio = worker
        self.op = job["op"]
        self.partial = b""
        self.final_event = None
        worker.setWorkingDirectory(str(ROOT))
        worker.setStandardErrorFile(QProcess.nullDevice())
        worker.readyReadStandardOutput.connect(lambda: self.drain(worker))
        worker.finished.connect(lambda code, status: self.job_finished(worker, code))
        worker.errorOccurred.connect(lambda problem: self.job_error(worker, problem))
        self.set_phase({"speak": "speaking", "devices": "devices"}.get(self.op, "loading"))
        self.deadline.start()
        worker.start(str(config.PYTHON), ["-u", "-X", "utf8", "-m", "jarvis.voice_worker"])
        worker.write((json.dumps(job) + "\n").encode("ascii"))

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
            if event == "level" and self.phase == "listening":
                if self.isVisible():
                    self.wave.push(data.get("value", 0))
            elif event in ("armed", "listening", "decoding", "speaking"):
                if event == "armed":
                    self.deadline.stop()
                else:
                    self.deadline.start()
                if event == "listening" and self.op == "wake":
                    self.show_main()
                self.set_phase(event)
            elif event in ("result", "spoken", "error", "silence", "devices"):
                self.final_event = data

    def job_finished(self, worker, code):
        if self.audio is not worker:
            return
        self.drain(worker)
        self.deadline.stop()
        self.audio = None
        worker.deleteLater()
        data = self.final_event or {}
        kind = data.get("event")
        if code or kind == "error" or not kind:
            self.v_wake.setChecked(False)
            self.set_phase("error", data.get("reason", tr("Check Setup-Voice.bat and devices.", "نصب و دستگاه صدا را بررسی کن.")))
            return
        if kind == "devices":
            self.v_devices = data
            self.populate()
            self.v_note.setText(tr("Devices refreshed.", "دستگاه‌ها بررسی شدند."))
        if kind == "result":
            self.transcript(data["text"])
        else:
            self.set_phase("silence" if kind == "silence" else "idle")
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
        self.set_phase("review")
        if self.v_auto.isChecked() and not self.pending_voice.strip() and config.quick_action(text, self.planner):
            self.submit()
            if not self.audio and not self.entry.text():
                self.set_phase("idle")

    def abort_job(self):
        self.deadline.stop()
        self.later_wake.stop()
        self.key_held = False
        worker, self.audio = self.audio, None
        if worker:
            worker.kill()
            worker.waitForFinished(1500)
            worker.deleteLater()
        self.op = ""

    def mute_audio(self):
        self.v_wake.setChecked(False)
        self.v_replies.setChecked(False)
        self.v_auto.setChecked(False)
        self.abort_job()
        self.set_phase("idle")

    def voice_timeout(self):
        self.mute_audio()
        self.set_phase("error", tr("Audio timed out.", "زمان پردازش صدا تمام شد."))

    def close_voice(self):
        self.closing_audio = True
        QApplication.instance().removeEventFilter(self)
        self.mute_audio()
