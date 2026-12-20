"""Local chat in the assistant. No text received from a model enters the command planner."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QCheckBox, QComboBox, QFrame, QStackedWidget, QTextEdit, QVBoxLayout

from . import voice_config
from .chat import DEFAULT_MODEL, MAX_TURNS, chat_body, local_name
from .commands import greeting, identity, introduction, open_name, strip_request
from .language import current, tr
from .ollama import Ollama
from .widgets import button, label, row


class Chat:
    def chat_card(self, page, original):
        self.cards = QStackedWidget()
        self.cards.addWidget(original)
        self.dialogue = QTextEdit(objectName="dialogue")
        self.dialogue.setReadOnly(True)
        self.dialogue.setAcceptRichText(False)
        self.dialogue.setUndoRedoEnabled(False)
        self.dialogue.document().setMaximumBlockCount(240)
        self.cards.addWidget(self.dialogue)
        page.addWidget(self.cards, 1)
        self.chat_bar = QFrame()
        bar = row()
        bar.setContentsMargins(0, 0, 0, 0)
        self.chat_bar.setLayout(bar)
        self.ai_badge = label("", "aiState")
        self.ai_badge.setWordWrap(True)
        bar.addWidget(self.ai_badge, 1)
        self.back_chat = button(tr("Conversation", "گفت‌وگو"), self.show_chat)
        self.retry_chat = button(tr("Retry", "تلاش دوباره"), self.retry_question)
        self.end_chat = button(tr("Stop  •  Esc", "توقف  •  Esc"), self.cancel_chat, "danger")
        self.reset_chat = button(tr("New chat", "گفت‌وگوی جدید"), self.clear_chat)
        for field in (self.back_chat, self.retry_chat, self.end_chat, self.reset_chat):
            bar.addWidget(field)
            field.hide()
        page.addWidget(self.chat_bar)

    def chat_page(self):
        self.ai = Ollama(self)
        self.ai.models.connect(self.model_list)
        self.ai.piece.connect(self.append_piece)
        self.ai.complete.connect(self.chat_finished)
        self.ai.failed.connect(self.chat_failed)
        self.turns = []
        self.question = self.retry_text = ""
        prefs = self.memory.settings()
        self.model = prefs["ai_model"] if local_name(prefs["ai_model"]) else DEFAULT_MODEL
        self.chat_enabled = not self.demo and prefs["ai_enabled"] == "yes"
        page = self.page()
        page.addLayout(row(label(tr("Local AI", "هوش محلی"), "hello"), None,
                           label("OLLAMA   /   127.0.0.1", "aiState")))
        card = QFrame(objectName="box")
        box = QVBoxLayout(card)
        box.setContentsMargins(20, 15, 20, 15)
        box.setSpacing(12)
        self.ai_toggle = QCheckBox(tr("Enable local conversations", "فعال کردن گفت‌وگوی محلی"))
        self.ai_toggle.setChecked(self.chat_enabled)
        self.ai_toggle.setEnabled(not self.demo)
        self.ai_toggle.toggled.connect(self.toggle_chat)
        box.addWidget(self.ai_toggle)
        self.models = QComboBox()
        self.models.setLayoutDirection(Qt.LeftToRight)
        self.models.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.models.setMinimumContentsLength(20)
        self.models.addItem(self.model, self.model)
        self.models.activated.connect(self.pick_model)
        self.refresh_models = button(tr("Refresh models", "بررسی مدل‌ها"), self.refresh_ai)
        model_row = row(label(tr("Model", "مدل")), self.models, self.refresh_models)
        model_row.setStretch(1, 1)
        box.addLayout(model_row)
        self.ai_state = label("", "answer")
        self.ai_state.setWordWrap(True)
        box.addWidget(self.ai_state)
        page.addWidget(card)
        note = label(tr(
            "The model loads when enabled and at startup. Each request keeps it in memory for 30 minutes. "
            "Commands and greetings stay local. Other messages go to the selected model on this PC.",
            "وقتی این گزینه روشن باشد، مدل هنگام شروع جارویس آماده می‌شود و بعد از هر پیام ۳۰ دقیقه در حافظه می‌ماند. "
            "فرمان‌ها و احوالپرسی‌ها مستقیم پردازش می‌شوند. بقیهٔ پیام‌ها به مدل همین رایانه می‌رسند."), "tiny")
        note.setWordWrap(True)
        page.addWidget(note)
        note = label(tr(
            "Only recent turns are used for follow-ups. New chat clears them. Model replies cannot run commands. "
            "Use Ask AI to discuss a command without running it.",
            "برای سؤال‌های بعدی فقط چند پیام اخیر استفاده می‌شود. «گفت‌وگوی جدید» آن‌ها را پاک می‌کند. "
            "پاسخ مدل فرمانی اجرا نمی‌کند. برای سؤال دربارهٔ یک فرمان بدون اجرا، «از هوش بپرس» را بزن."), "tiny")
        note.setWordWrap(True)
        page.addWidget(note)
        self.persian_speech = QCheckBox(tr("Read replies in Persian for this session", "خواندن پاسخ‌ها با صدای فارسی در این نشست"))
        self.persian_speech.setEnabled(self.audio_ready and voice_config.installed("fa"))
        self.persian_speech.clicked.connect(self.toggle_persian_speech)
        self.v_engine.currentIndexChanged.connect(self.sync_persian_speech)
        self.v_replies.toggled.connect(self.sync_persian_speech)
        self.sync_persian_speech()
        page.addWidget(self.persian_speech)
        if not self.persian_speech.isEnabled():
            page.addWidget(label(tr("Install Persian Piper with Setup-Voice.bat to enable speech.",
                                    "برای خواندن پاسخ‌ها، Piper فارسی را با Setup-Voice.bat نصب کن."), "tiny"))
        page.addStretch()
        page.addLayout(row(button(tr("Open assistant", "رفتن به دستیار"), lambda: self.go(0), "primary"),
                           None, button(tr("Voice settings", "تنظیمات صدا"), lambda: self.go(6))))
        self.update_controls()
        if self.chat_enabled:
            self.refresh_ai()
        else:
            self.ai_notice(tr("Disabled in demo mode.", "در حالت نمایشی غیرفعال است.") if self.demo
                           else tr("Off. Your local commands are available.", "خاموش است. فرمان‌های محلی فعال‌اند."))

    def toggle_persian_speech(self, checked):
        if checked:
            self.v_engine.setCurrentIndex(self.v_engine.findData("fa"))
        self.v_replies.setChecked(checked)
        if not checked and self.op == "speak":
            self.abort_job()
            self.set_phase("idle")
            self.maybe_resume()
        self.set_phase(self.phase)

    def sync_persian_speech(self, *_):
        self.persian_speech.setChecked(self.v_engine.currentData() == "fa" and self.v_replies.isChecked())

    def ai_notice(self, text, error=False):
        self.ai_state.setText(text)
        self.ai_badge.setText(text)
        for field in (self.ai_state, self.ai_badge):
            field.setStyleSheet("color: #ffa094" if error else "")

    def update_controls(self):
        enabled = self.chat_enabled
        busy = self.ai.operation == "chat"
        self.chat_bar.setVisible(enabled)
        self.ask_button.setVisible(enabled)
        self.ask_button.setEnabled(not busy)
        self.end_chat.setVisible(busy)
        self.retry_chat.setVisible(bool(self.retry_text) and not busy)
        self.reset_chat.setVisible(not self.dialogue.document().isEmpty())
        self.back_chat.setVisible(not self.dialogue.document().isEmpty() and self.cards.currentIndex() == 0)
        self.models.setEnabled(enabled and not busy)
        self.refresh_models.setEnabled(enabled and not busy)
        self.samples.setVisible(not enabled)
        self.entry.setPlaceholderText(
            tr("Ask a question or type a command", "سؤالت رو بپرس یا فرمان بنویس") if enabled else
            tr("Try “open YouTube”", "مثلاً بنویس «یوتیوب رو باز کن»"))

    def toggle_chat(self, enabled):
        self.chat_enabled = enabled and not self.demo
        self.memory.save(ai_enabled="yes" if self.chat_enabled else "no")
        self.clear_chat()
        if self.chat_enabled:
            self.refresh_ai()
        else:
            self.ai_notice(tr("Off. Your local commands are available.", "خاموش است. فرمان‌های محلی فعال‌اند."))

    def model_list(self, names):
        self.models.clear()
        for name in names:
            self.models.addItem(name, name)
        if self.model not in names:
            self.models.addItem(self.model + tr(" (missing)", " (نصب نشده)"), self.model)
        self.models.setCurrentIndex(self.models.findData(self.model))

    def pick_model(self, *_):
        chosen = self.models.currentData()
        if not self.chat_enabled or not local_name(chosen):
            return
        if self.model != chosen:
            self.clear_chat()
            self.model = chosen
            self.memory.save(ai_model=chosen)
        self.refresh_ai()

    def refresh_ai(self):
        if self.chat_enabled and not self.demo and not self.question:
            self.ai_notice(tr("Preparing local model…", "در حال آماده‌سازی مدل محلی…"))
            self.ai.start("warm", self.model)

    def ready_message(self):
        short = self.model if len(self.model) <= 38 else self.model[:36] + "…"
        self.ai_notice(tr("Local chat ready", "گفت‌وگوی محلی آماده است") + "   •   " + short)

    def show_chat(self):
        self.cards.setCurrentWidget(self.dialogue)
        self.update_controls()
        self.entry.setFocus()

    def append_piece(self, text, color="#e8effa"):
        # insertText keeps URLs, commands and markup inert. Do not move the user's selection.
        bar = self.dialogue.verticalScrollBar()
        follow = bar.value() >= bar.maximum() - 6
        cur = QTextCursor(self.dialogue.document())
        cur.movePosition(QTextCursor.End)
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(color))
        cur.insertText(text, fmt)
        if follow:
            bar.setValue(bar.maximum())

    def reset_ask_button(self, *_):
        if getattr(self, "ask_confirm", False):
            self.ai_badge.setText(self.ai_state.text())
        self.ask_confirm = False
        self.ask_button.setText(tr("Ask AI", "از هوش بپرس"))

    def ask_model(self):
        text = self.entry.text().strip()
        if not text or self.active or self.question or not self.chat_enabled or self.demo:
            return
        request = strip_request(text)
        about = introduction(request)
        if about:
            self.show_introduction(text, about)
            return
        prefs = self.memory.settings()
        hello = identity(request, prefs) or greeting(request, prefs)
        if hello:
            self.entry.clear()
            self.say(hello)
            return
        if (not self.ask_confirm and open_name(request) != request and
                self.planner.plan(text).kind in ("exe", "link", "store", "folder", "web")):
            self.ask_confirm = True
            self.ask_button.setText(tr("Ask anyway", "فقط بپرس"))
            self.ai_badge.setText(tr("Press Enter to run this command, or Ask anyway for chat only.",
                                     "برای اجرای فرمان Enter بزن. برای گفت‌وگو بدون اجرا، «فقط بپرس» را بزن."))
            self.entry.setFocus()
            return
        self.question = text
        self.begin_turn(text)
        self.ai_notice(tr("Answering locally…", "در حال پاسخ روی همین دستگاه…"))
        self.ai.start("chat", self.model, chat_body(self.model, text, self.turns, current()))
        self.update_controls()

    def begin_turn(self, text):
        self.retry_text = ""
        if self.op == "speak":
            self.abort_job()
            self.set_phase("idle")
        self.later_wake.stop()
        self.entry.clear()
        self.show_chat()
        if not self.dialogue.document().isEmpty():
            self.append_piece("\n\n")
        self.append_piece(tr("You", "شما") + "   ", "#91a6be")
        self.append_piece(text + "\n\n")
        self.append_piece(tr("Jarvis", "جارویس") + "   ", "#73e4dc")
        self.dialogue.verticalScrollBar().setValue(self.dialogue.verticalScrollBar().maximum())

    def show_introduction(self, text, answer):
        """Keep the response visible in chat without sending a local exchange to Ollama."""
        if not self.chat_enabled:
            self.entry.clear()
            self.say(answer)
            return
        self.begin_turn(text)
        self.append_piece(answer)
        self.update_controls()
        self.voice_reply(answer, chat=True)
        self.maybe_resume()

    def chat_finished(self, op, answer, limited):
        self.ready_message()
        if op == "chat":
            if limited:
                self.append_piece(tr("\nLength limit reached.", "\nپاسخ به سقف طول رسید."), "#ffbd81")
            else:
                self.turns = (self.turns + [(self.question, answer)])[-MAX_TURNS:]
            self.question = ""
            if not limited:
                self.voice_reply(answer, chat=True)
            self.maybe_resume()
        self.update_controls()

    def chat_failed(self, op, reason):
        self.ai_notice(reason, True)
        if op == "chat":
            self.retry_text, self.question = self.question, ""
            self.append_piece("\n" + reason, "#ffa094")
            self.show_chat()
            self.maybe_resume()
        self.update_controls()

    def retry_question(self):
        if self.retry_text and not self.entry.text().strip():
            self.entry.setText(self.retry_text)
            self.ask_model()
        elif self.entry.text().strip():
            self.ai_notice(tr("Clear the input to retry.", "برای تلاش دوباره اول کادر را خالی کن."))

    def cancel_chat(self):
        if self.question:
            self.ai.cancel()
            self.chat_failed("chat", tr("Response stopped.", "پاسخ متوقف شد."))

    def clear_chat(self):
        self.ai.cancel()
        self.reset_ask_button()
        self.question = self.retry_text = ""
        self.turns.clear()
        self.dialogue.clear()
        self.cards.setCurrentIndex(0)
        if self.op == "speak" and self.audio:
            self.abort_job()
            self.set_phase("idle")
        self.maybe_resume()
        self.ai_notice(tr("New conversation", "گفت‌وگوی جدید"))
        self.update_controls()
        self.entry.setFocus()
