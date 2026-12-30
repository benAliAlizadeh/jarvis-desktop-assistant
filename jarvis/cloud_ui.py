"""Separate, session-gated online work. Never route local chat or commands here."""
from datetime import date
from functools import wraps
import sqlite3

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout,
                               QInputDialog, QLineEdit, QPlainTextEdit, QPushButton, QTabWidget,
                               QVBoxLayout, QWidget)

from . import cloud_keys
from .codex_account import CodexAccount
from .cloud_api import Blocked, Profile, SERVICES, TASKS
from .cloud_budget import dollars, money
from .cloud_net import Playback, Transport, request_for
from .language import tr
from .widgets import ask, button, combo, label, line, row


def guard(method):
    @wraps(method)
    def checked(self, *args):
        try:
            return method(self, *args)
        except Blocked as exc:
            self.notice(str(exc), True)
        except (sqlite3.Error, OSError, ValueError, TypeError, OverflowError):
            self.notice(tr("Check the local settings. Operation stopped.", "تنظیمات محلی را بررسی کن. عملیات متوقف شد."), True)
    return checked


def field(hint, length=150):
    edit = line(hint)
    edit.setMaxLength(length)
    edit.setLayoutDirection(Qt.LeftToRight)
    return edit


def picker():
    box = QComboBox()
    box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    box.setMinimumContentsLength(12)
    return box


def help_text(text):
    w = label(text, "tiny")
    w.setWordWrap(True)
    return w


def preview(parent, quote):
    dialog = QDialog(parent)
    dialog.setLayoutDirection(parent.layoutDirection())
    dialog.setWindowTitle(tr("Review this request", "بازبینی این درخواست"))
    dialog.resize(740, 570)
    page = QVBoxLayout(dialog)
    page.setSpacing(12)
    service = SERVICES[quote.profile.service][0]
    page.addWidget(label(tr("Send once to ", "ارسال یک‌باره به ") + service, "hello"))
    destination = QPlainTextEdit()
    destination.setReadOnly(True)
    destination.setLayoutDirection(Qt.LeftToRight)
    destination.setPlainText(quote.profile.url + "\n" + quote.profile.model)
    destination.setFixedHeight(84)
    page.addWidget(destination)
    page.addWidget(help_text(tr("Only this JSON and the service key will be sent. The key is hidden.",
                                "محتوای درخواست را بررسی کن. کلید همان سرویس در سربرگ ارسال می‌شود و اینجا پنهان است.")))
    body = QPlainTextEdit()
    body.setLayoutDirection(Qt.LeftToRight)
    body.setReadOnly(True)
    body.setPlainText(quote.body.decode("utf-8"))
    page.addWidget(body, 1)
    cost = money(quote.cost)
    page.addWidget(label(tr(f"Estimated reservation • USD {cost}", f"برآورد هزینهٔ رزروشده • {cost} دلار"), "answer"))
    daily, monthly, credit = (money(n) for n in (quote.day_left, quote.month_left, quote.available))
    page.addWidget(help_text(tr(f"Before this request (USD) • Day {daily}  /  Month {monthly}  /  Credit {credit}",
                                f"پیش از ارسال، به دلار • ماندهٔ روز {daily}  /  ماه {monthly}  /  اعتبار {credit}")))
    page.addWidget(help_text(tr(
        "The service may retain data. Actual charges can differ. A cancelled or failed attempt still uses this "
        "local reservation. Only send information you can share.",
        "ممکن است سرویس داده را نگه دارد و مبلغ واقعی متفاوت باشد. پس از شروع ارسال، حتی در صورت لغو یا خطا، "
        "مبلغ رزروشده از بودجهٔ محلی کم می‌شود. فقط متن مجاز برای اشتراک را بفرست.")))
    if quote.profile.service in ("router", "custom"):
        page.addWidget(help_text(tr("This endpoint may forward your request to another operator.",
                                    "این واسط ممکن است درخواست را به ارائه‌دهندهٔ دیگری منتقل کند.")))
    title = tr("Send and play", "ارسال و پخش") if quote.task == "speech" else tr("Send once", "یک بار ارسال کن")
    yes = button(title, dialog.accept, "primary")
    no = button(tr("Cancel", "لغو"), dialog.reject)
    yes.setAutoDefault(False)
    no.setDefault(True)
    no.setFocus()
    page.addLayout(row(no, None, yes))
    approved = dialog.exec() == QDialog.Accepted
    body.clear()
    dialog.deleteLater()
    return approved


class CloudDialog(QDialog):
    def __init__(self, parent, budget):
        super().__init__(parent)
        self.setLayoutDirection(parent.layoutDirection())
        self.setWindowTitle(tr("Jarvis • Online AI", "جارویس • هوش آنلاین"))
        self.resize(900, 645)
        self.setMinimumSize(740, 580)
        self.budget = budget
        self.net = Transport(self)
        self.net.result.connect(self.received)
        self.net.sound.connect(self.received_audio)
        self.net.failed.connect(self.failed)
        self.net.credit_unknown.connect(self.expire_credit)
        self.player = Playback(self)
        self.player.finished.connect(self.played)
        self.attempt = self.backup = None
        self.audio = b""
        self.busy = self.ended = False
        self.models = budget.models()
        page = QVBoxLayout(self)
        page.setContentsMargins(20, 16, 20, 16)
        page.setSpacing(10)
        self.allow = QCheckBox(tr("Allow online requests until this window closes",
                                  "اجازهٔ درخواست آنلاین تا بستن این پنجره"))
        self.allow.toggled.connect(self.permission)
        page.addLayout(row(label(tr("Online AI", "هوش آنلاین"), "hello"), None, self.allow))
        self.tabs = QTabWidget()
        page.addWidget(self.tabs, 1)
        self.status = label("", "answer")
        self.status.setWordWrap(True)
        self.status.setMinimumWidth(320)
        self.stop_btn = button(tr("Stop", "توقف"), self.stop, "danger")
        self.close_btn = button(tr("Close", "بستن"), self.reject)
        bottom = row(self.status, self.stop_btn, self.close_btn)
        bottom.setStretch(0, 1)
        page.addLayout(bottom)
        self.account_tab()
        self.request_tab()
        self.model_tab()
        self.budget_tab()
        for btn in self.findChildren(QPushButton):
            btn.setAutoDefault(False)
        self.reload()
        self.permission(False)
        self.finished.connect(self.shutdown)

    def tab(self, title):
        panel = QWidget()
        box = QVBoxLayout(panel)
        box.setContentsMargins(16, 12, 16, 12)
        box.setSpacing(10)
        self.tabs.addTab(panel, title)
        return box

    def request_tab(self):
        page = self.tab(tr("API request", "درخواست API"))
        self.task = combo([(key, tr(en, fa)) for key, (en, fa, _) in TASKS.items()])
        self.task.currentIndexChanged.connect(self.route_changed)
        self.primary, self.alternate = picker(), picker()
        self.primary.currentIndexChanged.connect(self.invalidate)
        self.alternate.currentIndexChanged.connect(self.invalidate)
        self.route_btn = button(tr("Save choices", "ذخیرهٔ انتخاب‌ها"), self.save_route)
        page.addLayout(row(label(tr("Task", "نوع کار")), self.task, None, self.route_btn))
        routes = QFormLayout()
        routes.addRow(tr("Primary", "مدل اصلی"), self.primary)
        routes.addRow(tr("Optional backup", "جایگزین اختیاری"), self.alternate)
        page.addLayout(routes)
        self.source = QPlainTextEdit()
        self.source.setPlaceholderText(tr("Enter only the text you want to share.", "فقط متنی را بنویس که اجازهٔ ارسالش را داری."))
        self.source.textChanged.connect(self.invalidate)
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setUndoRedoEnabled(False)
        self.output.setPlaceholderText(tr("The response stays in this window.", "پاسخ در همین پنجره می‌ماند."))
        pair = QHBoxLayout()
        self.import_btn = button(tr("Use draft", "متن کادر دستیار"), self.use_draft)
        self.speech_btn = button(tr("Prepare speech", "آماده‌سازی گفتار"), self.prepare_speech)
        for name, widget, action in ((tr("Input", "ورودی"), self.source, self.import_btn),
                                     (tr("Answer", "پاسخ"), self.output, self.speech_btn)):
            box = QVBoxLayout()
            box.addLayout(row(label(name, "aiState"), None, action))
            box.addWidget(widget, 1)
            pair.addLayout(box, 1)
        page.addLayout(pair, 1)
        self.review_btn = button(tr("Review request", "بررسی درخواست"), self.review, "primary")
        self.review_btn.setStyleSheet("QPushButton:disabled { background: #183047; color: #91a6be; }")
        self.next_btn = button(tr("Review backup", "بررسی جایگزین"), lambda: self.review(1))
        self.play_btn = button(tr("Replay", "پخش مجدد"), self.play)
        self.clear_btn = button(tr("Clear", "پاک کردن"), self.clear)
        page.addLayout(row(self.review_btn, self.next_btn, self.play_btn, None, self.clear_btn))

    def account_tab(self):
        page = self.tab(tr("My ChatGPT", "حساب ChatGPT من"))
        page.addWidget(help_text(tr(
            "Write a question here. Open your regular ChatGPT chat, paste it and send it there.",
            "سؤالت را اینجا بنویس. چت عادی ChatGPT را باز کن، متن را با Ctrl+V بچسبان و همان‌جا بفرست.")))
        self.account_text = QPlainTextEdit()
        self.account_text.setPlaceholderText(tr("Your question", "سؤال تو"))
        page.addWidget(self.account_text)
        self.open_chat = button(tr("Copy and open ChatGPT", "کپی و باز کردن چت عادی"), self.regular_chat, "primary")
        page.addLayout(row(self.open_chat, None))
        self.codex = CodexAccount(self)
        self.codex.finished.connect(self.account_finished)
        self.account_asking = False
        self.codex_login = button(tr("Sign in with ChatGPT", "ورود با ChatGPT"), lambda: self.account_request(False))
        self.codex_send = button(tr("Ask Codex in Jarvis", "پاسخ داخل جارویس با Codex"), lambda: self.account_request(True))
        page.addWidget(help_text(tr("For a reply inside Jarvis, use your ChatGPT account's Codex allowance.",
                                    "برای دیدن پاسخ داخل جارویس، این گزینه از سهمیهٔ Codex حسابت استفاده می‌کند.")))
        page.addLayout(row(self.codex_login, self.codex_send, None))
        self.account_reply = QPlainTextEdit()
        self.account_reply.setReadOnly(True)
        self.account_reply.setPlaceholderText(tr("Codex reply", "پاسخ Codex"))
        page.addWidget(self.account_reply)

    def account_request(self, asking):
        if self.ended or self.busy or not self.allow.isChecked():
            return
        prompt = self.account_text.toPlainText().strip() if asking else None
        if asking:
            if not prompt or len(prompt) > 12000:
                self.notice(tr("Enter a question up to 12,000 characters.", "سؤال را تا ۱۲٬۰۰۰ نویسه بنویس."), True)
                return
            if not ask(self, tr("Send this text using your Codex allowance?", "این متن با سهمیهٔ Codex فرستاده شود؟"), prompt):
                return
        self.account_asking = asking
        self.busy = True
        self.controls()
        self.notice(tr("Connecting to Codex…", "در حال اتصال به Codex…"))
        self.codex.start(prompt)

    def account_finished(self, ok, message):
        self.busy = False
        if self.ended or not self.allow.isChecked():
            return
        if self.account_asking and ok:
            self.account_reply.setPlainText(message)
            message = tr("Reply received.", "پاسخ رسید.")
        self.notice(message, not ok)
        self.controls()

    def regular_chat(self):
        if self.ended or self.busy or not self.allow.isChecked():
            return
        if not QDesktopServices.openUrl(QUrl("https://chatgpt.com/")):
            self.notice(tr("Could not open your browser.", "مرورگر باز نشد."), True)
            return
        text = self.account_text.toPlainText().strip()
        if text:
            QApplication.clipboard().setText(text)
        self.notice(tr("ChatGPT opened in your browser.", "چت عادی ChatGPT در مرورگر باز شد."))

    def model_tab(self):
        page = self.tab(tr("Models and keys", "مدل‌ها و کلیدها"))
        self.saved = picker()
        self.saved.currentIndexChanged.connect(self.choose_saved)
        self.remove_btn = button(tr("Remove model", "حذف مدل"), self.remove_model, "danger")
        bar = row(self.saved, self.remove_btn)
        bar.setStretch(0, 1)
        page.addLayout(bar)
        self.service = combo([(key, name) for key, (name, _) in SERVICES.items()])
        self.service.currentIndexChanged.connect(self.service_changed)
        self.model = field(tr("Exact model ID", "شناسهٔ دقیق مدل"))
        self.endpoint = field("https://…/v1/chat/completions", 320)
        self.voice = field("Voice ID", 100)
        self.in_rate, self.out_rate = field("USD", 14), field("USD", 14)
        self.rate_label = label("")
        self.form = form = QFormLayout()
        form.addRow(tr("Service", "سرویس"), self.service)
        form.addRow(tr("Endpoint", "نشانی کامل"), self.endpoint)
        form.addRow(tr("Model ID", "شناسهٔ مدل"), self.model)
        form.addRow(tr("Voice ID", "شناسهٔ صدا"), self.voice)
        form.addRow(self.rate_label, self.in_rate)
        form.addRow(tr("Output • USD / 1M tokens", "خروجی • دلار برای یک میلیون توکن"), self.out_rate)
        page.addLayout(form)
        page.addWidget(help_text(tr(
            "Use current upper rates from your provider. Save another model ID to add a choice. "
            "Models of the same service share a key and credit. Each custom URL has its own key.",
            "بالاترین تعرفهٔ قابل اعمال را از پنل سرویس وارد کن. برای افزودن مدل جدید، شناسهٔ دیگری ذخیره کن. "
            "مدل‌های یک سرویس کلید و اعتبار مشترک دارند. هر نشانی سفارشی کلید جدا دارد.")))
        page.addStretch()
        page.addLayout(row(button(tr("Save model", "ذخیرهٔ مدل"), self.save_model, "primary"), None,
                           button(tr("Set API key", "ثبت کلید API"), self.set_key),
                           button(tr("Forget key", "حذف کلید"), self.forget_key, "danger")))

    def budget_tab(self):
        page = self.tab(tr("Budget", "بودجه"))
        self.usage = label("", "answer")
        self.usage.setWordWrap(True)
        page.addWidget(self.usage)
        self.day, self.month = field("USD", 14), field("USD", 14)
        page.addLayout(row(label(tr("Daily USD", "سقف روزانه به دلار")), self.day,
                           label(tr("Monthly USD", "سقف ماهانه به دلار")), self.month,
                           button(tr("Save limits", "ذخیرهٔ سقف‌ها"), self.save_limits)))
        self.accounts = picker()
        self.accounts.currentIndexChanged.connect(self.show_credit)
        self.available = label("", "aiState")
        self.amount = field("USD", 14)
        self.confirm_credit = button(tr("Confirm balance", "تأیید اعتبار"), self.set_credit)
        page.addWidget(label(tr("Verified credit for today", "اعتبار تأییدشدهٔ امروز"), "answer"))
        page.addWidget(self.accounts)
        page.addWidget(self.available)
        page.addLayout(row(label(tr("Remaining USD", "اعتبار باقی‌مانده به دلار")), self.amount, self.confirm_credit))
        page.addWidget(help_text(tr(
            "Check your provider dashboard first. Enter the current available credit once per service each local day. "
            "This replaces the previous balance. Update it after spending elsewhere. Missing values block requests.",
            "هر روز اعتبار قابل‌استفادهٔ سرویس را در پنل آن بررسی و وارد کن. عدد جدید جایگزین ماندهٔ قبلی می‌شود. "
            "پس از مصرف در جای دیگر، مانده را اصلاح کن. با اطلاعات ناقص، درخواست متوقف می‌شود.")))
        page.addWidget(help_text(tr(
            "Jarvis reserves an estimate using request bytes plus 1,024 input units and up to 512 output tokens, "
            "or the speech character count. Failed attempts count. These local limits cannot cap the provider's bill.",
            "برآورد متنی بر اساس تعداد بایت درخواست به‌اضافهٔ ۱۰۲۴ واحد ورودی و حداکثر ۵۱۲ توکن خروجی است. "
            "هزینهٔ گفتار از تعداد نویسه محاسبه می‌شود. تلاش ناموفق هم حساب می‌شود. سقف محلی تضمین مبلغ صورتحساب نیست.")))
        page.addStretch()

    def notice(self, message, error=False):
        self.status.setText(message)
        self.status.setStyleSheet("color: #ffa094" if error else "")

    def controls(self):
        allowed = self.allow.isChecked() and not self.ended
        self.open_chat.setEnabled(allowed and not self.busy)
        self.codex_login.setEnabled(allowed and not self.busy)
        self.codex_send.setEnabled(allowed and not self.busy)
        self.account_text.setReadOnly(self.busy)
        for i in (2, 3):
            self.tabs.setTabEnabled(i, not self.busy)
        for field_ in (self.task, self.primary, self.alternate, self.import_btn, self.clear_btn, self.route_btn):
            field_.setEnabled(not self.busy)
        self.source.setReadOnly(self.busy)
        self.stop_btn.setVisible(self.busy)
        self.review_btn.setEnabled(allowed and not self.busy)
        self.next_btn.setVisible(allowed and bool(self.backup) and not self.busy)
        self.speech_btn.setEnabled(not self.busy and bool(self.output.toPlainText()))
        self.play_btn.setVisible(bool(self.audio) and not self.busy)

    def permission(self, on):
        if not on:
            self.stop()
            self.notice(tr("Enable online access to use the selected service.",
                           "برای استفاده از سرویس انتخابی، اجازهٔ آنلاین را روشن کن."))
        else:
            self.notice(tr("No data leaves until you approve a preview.", "ارسال فقط بعد از تأیید پیش‌نمایش انجام می‌شود."))
        self.controls()

    def reload(self, selected=None):
        self.models = self.budget.models()
        self.saved.blockSignals(True)
        self.saved.clear()
        self.saved.addItem(tr("New model", "مدل جدید"), None)
        self.accounts.clear()
        seen = set()
        for ident, (profile, _, _) in self.models.items():
            self.saved.addItem(profile.title, ident)
            if profile.account not in seen:
                self.accounts.addItem(profile.endpoint or SERVICES[profile.service][0], profile.account)
                seen.add(profile.account)
        self.saved.setCurrentIndex(max(0, self.saved.findData(selected)) if selected else 0)
        self.saved.blockSignals(False)
        self.choose_saved()
        if selected:
            self.accounts.setCurrentIndex(self.accounts.findData(self.models[selected][0].account))
        self.route_changed()
        self.usage_info()
        self.show_credit()

    def choose_saved(self, *_):
        ident = self.saved.currentData()
        self.remove_btn.setEnabled(ident in self.models)
        if ident in self.models:
            profile, incoming, outgoing = self.models[ident]
            self.service.setCurrentIndex(self.service.findData(profile.service))
            self.model.setText(profile.model)
            self.endpoint.setText(profile.endpoint)
            self.voice.setText(profile.voice)
            self.in_rate.setText(money(incoming))
            self.out_rate.setText(money(outgoing) if outgoing else "")
        else:
            self.service.setCurrentIndex(0)
            self.service_changed()

    def service_changed(self, *_):
        service = self.service.currentData()
        speech = service == "eleven"
        for edit in (self.in_rate, self.out_rate, self.model, self.voice, self.endpoint):
            edit.clear()
        self.form.setRowVisible(self.endpoint, service == "custom")
        self.form.setRowVisible(self.voice, speech)
        self.form.setRowVisible(self.out_rate, not speech)
        self.rate_label.setText(tr("USD / 1,000 characters", "دلار برای هزار نویسه") if speech else
                                tr("Input • USD / 1M tokens", "ورودی • دلار برای یک میلیون توکن"))

    def profile(self):
        return Profile(self.service.currentData(), self.model.text().strip(),
                       self.endpoint.text().strip(), self.voice.text().strip())

    @guard
    def save_model(self):
        profile = self.profile()
        first = dollars(self.in_rate.text())
        last = 0 if profile.service == "eleven" else dollars(self.out_rate.text())
        ident = self.budget.save_model(profile, first, last)
        self.reload(ident)
        self.notice(tr("Saved. Set the key and confirm today's credit under Budget.",
                       "ذخیره شد. کلید را ثبت و در «بودجه» اعتبار امروز را تأیید کن."))

    def selected_profile(self):
        ident = self.saved.currentData()
        if ident not in self.models or self.models[ident][0] != self.profile():
            raise Blocked(tr("Save or select a model first.", "ابتدا مدل را ذخیره یا انتخاب کن."))
        return self.models[ident][0]

    @guard
    def set_key(self):
        profile = self.selected_profile()
        secret, ok = QInputDialog.getText(self, "Windows Credential Manager",
            tr("Set or replace the shared API key for this destination. Never paste a session cookie.",
               "کلید مستقل API این مقصد را ثبت یا جایگزین کن. کوکی حساب را وارد نکن.") + "\n" + profile.url,
            QLineEdit.Password)
        if not ok:
            return
        cloud_keys.validate_key(secret.strip())
        self.budget.clear_credit(profile.account)
        cloud_keys.save(profile.account, secret.strip())
        self.accounts.setCurrentIndex(self.accounts.findData(profile.account))
        self.show_credit()
        self.notice(tr("Key saved in Windows. Reconfirm available credit.", "کلید در ویندوز ذخیره شد. اعتبار را دوباره تأیید کن."))

    @guard
    def forget_key(self):
        profile = self.selected_profile()
        if ask(self, tr("Forget key", "حذف کلید"), tr("Remove the shared key for this destination?",
                "کلید مشترک این مقصد حذف شود؟") + "\n" + profile.url):
            cloud_keys.forget(profile.account)
            self.budget.clear_credit(profile.account)
            self.show_credit()
            self.notice(tr("Key removed.", "کلید حذف شد."))

    @guard
    def remove_model(self):
        profile = self.selected_profile()
        if ask(self, tr("Remove model", "حذف مدل"), profile.title + "\n" + tr(
                "Remove this model and its task choices? Use Forget key first to delete the separate Windows credential.",
                "مدل و انتخاب‌های مرتبط حذف شوند؟ برای پاک کردن کلید ویندوز ابتدا «حذف کلید» را بزن.")):
            self.budget.remove(self.saved.currentData())
            self.reload()
            self.notice(tr("Model removed.", "مدل حذف شد."))

    @guard
    def usage_info(self):
        daily, monthly = self.budget.limits()
        self.day.setText(money(daily) if daily else "")
        self.month.setText(money(monthly) if monthly else "")
        used, total = [money(v) for v in self.budget.spent(date.today().isoformat())]
        self.usage.setText(tr(f"Reserved USD   •   Today {used}   /   Month {total}",
                              f"مبلغ رزروشده به دلار   •   امروز {used}   /   این ماه {total}"))

    @guard
    def show_credit(self, *_):
        account = self.accounts.currentData()
        self.confirm_credit.setEnabled(bool(account))
        self.amount.clear()
        credit = self.budget.available(account, date.today().isoformat()) if account else 0
        self.available.setText(tr("Remaining today", "ماندهٔ امروز") + "   •   " + money(credit) + " USD")

    @guard
    def save_limits(self):
        self.budget.set_limits(dollars(self.day.text()), dollars(self.month.text()))
        self.usage_info()
        self.notice(tr("Local limits saved.", "سقف‌های محلی ذخیره شدند."))

    @guard
    def set_credit(self):
        account = self.accounts.currentData()
        amount = dollars(self.amount.text())
        if account and ask(self, tr("Confirm today's credit", "تأیید اعتبار امروز"),
                           self.accounts.currentText() + "\n" + tr(
                               "I checked the provider and this amount is available today.",
                               "پنل سرویس را بررسی کردم و این مبلغ امروز در دسترس است.") + "\nUSD " + money(amount)):
            self.budget.set_credit(account, amount)
            self.show_credit()
            self.notice(tr("Today's available credit saved.", "اعتبار امروز ثبت شد."))

    def invalidate(self, *_):
        self.backup = None
        self.next_btn.hide()

    @guard
    def route_changed(self, *_):
        task = self.task.currentData()
        route = self.budget.route(task)
        for index, pick in enumerate((self.primary, self.alternate)):
            pick.clear()
            pick.addItem(tr("None", "انتخاب نشده"), None)
            for ident, (profile, _, _) in self.models.items():
                if (profile.service == "eleven") == (task == "speech"):
                    pick.addItem(profile.title, ident)
            if route[index]:
                pick.setCurrentIndex(max(0, pick.findData(route[index])))
        self.invalidate()

    @guard
    def save_route(self):
        self.budget.save_route(self.task.currentData(), self.primary.currentData(), self.alternate.currentData())
        self.invalidate()
        self.notice(tr("Choices saved for this task.", "انتخاب‌های این کار ذخیره شدند."))

    def use_draft(self):
        self.source.setPlainText(self.parent().entry.text())

    def prepare_speech(self):
        self.source.setPlainText(self.output.toPlainText())
        self.task.setCurrentIndex(self.task.findData("speech"))
        self.notice(tr("Review the text before sending it for speech.", "متن را پیش از ارسال برای گفتار بررسی کن."))

    def clear(self):
        self.output.clear()
        self.source.clear()
        self.audio = b""
        self.invalidate()
        self.controls()

    def choice(self):
        return (self.task.currentData(), self.source.toPlainText(),
                self.primary.currentData(), self.alternate.currentData())

    def review(self, position=0):
        if self.busy or self.ended or not self.allow.isChecked():
            return
        chosen = self.choice()
        task, text, first, second = chosen
        if position and self.backup != chosen:
            return
        try:
            if first is None or self.budget.route(task) != (first, second):
                self.invalidate()
                self.notice(tr("Select a primary model and save your choices.",
                               "مدل اصلی را انتخاب و انتخاب‌ها را ذخیره کن."), True)
                return
            quote = self.budget.quote(task, text, position)
            if not preview(self, quote):
                self.notice(tr("Cancelled before sending.", "پیش از ارسال لغو شد."))
                return
            if (self.busy or self.ended or not self.allow.isChecked() or self.choice() != chosen
                    or self.budget.route(task) != (first, second) or (position and self.backup != chosen)):
                return
            request = request_for(quote.profile, cloud_keys.read(quote.profile.account))
            self.budget.reserve(quote, text)
            self.attempt = (chosen, position)
            self.backup = None
            self.busy = True
            self.audio = b""
            self.output.clear()
            self.controls()
            self.notice(tr("Waiting for the selected service…", "منتظر پاسخ سرویس انتخابی…"))
            self.net.post(quote, request)
            self.usage_info()
            self.show_credit()
        except Blocked as exc:
            self.offer_backup(chosen, position, str(exc))
        except (sqlite3.Error, OSError, ValueError, TypeError, RuntimeError, OverflowError):
            self.stop()
            self.notice(tr("Request stopped. Check settings and reservations.",
                           "درخواست متوقف شد. تنظیمات و مبلغ رزرو را بررسی کن."), True)

    def offer_backup(self, chosen, position, message):
        self.attempt = None
        self.busy = False
        self.backup = chosen if (not position and chosen[3] and chosen == self.choice()
                                 and self.allow.isChecked() and not self.ended) else None
        self.controls()
        self.notice(message, True)

    @guard
    def expire_credit(self, account):
        self.budget.clear_credit(account)
        self.show_credit()

    def failed(self, reason):
        if self.attempt is not None:
            self.offer_backup(*self.attempt, reason)

    def received(self, answer):
        if not self.attempt or self.attempt[0][0] == "speech" or self.ended or not self.allow.isChecked():
            return
        self.attempt = None
        self.busy = False
        self.output.setPlainText(answer)
        self.controls()
        self.notice(tr("Answer received. No actions executed.", "پاسخ دریافت شد. هیچ فرمانی اجرا نشد."))

    def received_audio(self, pcm):
        if not self.attempt or self.attempt[0][0] != "speech" or self.ended or not self.allow.isChecked():
            return
        self.attempt = None
        self.busy = False
        self.audio = pcm
        self.play()

    def play(self):
        if self.busy or self.ended or not self.audio or not self.allow.isChecked():
            return
        self.busy = True
        self.controls()
        self.notice(tr("Playing on the default Windows output…", "پخش از خروجی پیش‌فرض ویندوز…"))
        self.player.play(self.audio)

    def played(self, ok):
        if not self.busy or self.ended or self.attempt is not None:
            return
        self.busy = False
        self.controls()
        self.notice(tr("Playback finished.", "پخش تمام شد.") if ok else
                    tr("Playback failed. Replay without another request.",
                       "پخش ناموفق بود. بدون ارسال دوباره، پخش مجدد را بزن."), not ok)

    def stop(self):
        self.codex.cancel()
        self.attempt = self.backup = None
        self.busy = False
        self.net.cancel()
        self.player.stop()
        if not self.allow.isChecked() or self.ended:
            self.audio = b""
        self.controls()
        self.notice(tr("Stopped. Existing reservations remain.", "متوقف شد. رزروهای قبلی باقی می‌مانند."))

    def shutdown(self, *_):
        if self.ended:
            return
        self.ended = True
        self.allow.setChecked(False)
        self.stop()
        self.clear()
        self.account_text.clear()
        self.account_reply.clear()
