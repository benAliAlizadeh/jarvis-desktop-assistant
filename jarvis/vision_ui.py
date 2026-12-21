"""On-demand vision workspace. Displayed content never enters the command planner."""
from functools import wraps
from pathlib import Path
import subprocess
import time

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QImage, QImageReader, QTextCursor
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QFileDialog,
                               QPlainTextEdit, QPushButton, QTabWidget, QVBoxLayout, QWidget)

from . import vision, vision_win as win
from .language import current, tr
from .ollama import Ollama
from .studio import Studio
from .vision_widgets import Canvas, Region, Worker, hint, ocr_data, review
from .widgets import label, line, row, button, combo


def guarded(method):
    @wraps(method)
    def call(self, *args):
        if self.ended:
            return
        try:
            return method(self, *args)
        except win.CaptureError as exc:
            self.stop()
            self.note(str(exc), True)
        except (OSError, ValueError, TypeError, RuntimeError, OverflowError, subprocess.SubprocessError):
            self.stop()
            self.note(tr("Stopped. Check the input, permissions and selected window.",
                         "متوقف شد. ورودی، دسترسی و پنجرهٔ انتخابی را بررسی کن."), True)
    return call


def picker():
    box = QComboBox()
    box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    box.setMinimumContentsLength(10)
    box.setMaxVisibleItems(12)
    return box


class VisionDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(tr("Jarvis • Vision", "جارویس • بینایی"))
        self.setLayoutDirection(parent.layoutDirection())
        self.resize(940, 650)
        self.setMinimumSize(760, 570)
        self.job = ""
        self.revision = 0
        self.ended = self.hidden_for_capture = False
        self.target = self.gesture = self.focus_id = self.region_dialog = None
        self.pending = None
        self.worker = Worker(self)
        self.worker.done.connect(self.completed)
        self.worker.error.connect(self.failed)
        self.local = Studio(self) if parent.provider.currentData() == "studio" else Ollama(self)
        if isinstance(self.local, Studio):
            self.local.set_token(parent.ai.token)
        self.local.keep = parent.ai.keep
        self.local.complete.connect(self.explained)
        self.local.failed.connect(self.model_error)
        self.local.piece.connect(self.delta)
        self.clock = QTimer(self, interval=35)
        self.clock.timeout.connect(self.tick)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)
        self.cancel_btn = button(tr("Stop  •  Esc", "توقف  •  Esc"), self.stop, "danger")
        layout.addLayout(row(label(tr("Vision", "بینایی"), "hello"), None,
                             label(tr("On demand   •   No background capture",
                                      "فقط با درخواست شما   •   بدون ضبط پس‌زمینه"), "aiState"), self.cancel_btn))
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)
        self.status = label("", "answer")
        self.status.setWordWrap(True)
        self.clear_btn = button(tr("Clear", "پاک کردن"), self.clear)
        bar = row(self.status, self.clear_btn, button(tr("Close", "بستن"), self.reject))
        bar.setStretch(0, 1)
        layout.addLayout(bar)
        self.capture_page()
        self.text_page()
        self.action_page()
        self.tools_page()
        for btn in self.findChildren(QPushButton):
            btn.setAutoDefault(False)
            btn.setStyleSheet("QPushButton:disabled {background: #16283b; color: #7892a6; border-color: #243c51;}")
        self.finished.connect(self.shutdown)
        self.reset_screens()
        self.clear()

    def page(self, name):
        panel = QWidget()
        self.tabs.addTab(panel, name)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(10)
        return layout

    def capture_page(self):
        panel = self.page(tr("Capture", "تصویر"))
        self.monitors = picker()
        self.device = combo([(i, tr(f"Camera {i+1}", f"دوربین {i+1}")) for i in range(4)])
        bar = row(self.monitors, button(tr("Select region", "انتخاب ناحیه"), self.region, "alert"),
                  self.device, button(tr("Take photo", "گرفتن عکس"), self.camera))
        bar.setStretch(0, 1)
        panel.addLayout(bar)
        self.windows = picker()
        self.windows.addItem(tr("List windows to choose one", "برای انتخاب پنجره، فهرست را بگیر"), None)
        bar = row(button(tr("List windows", "فهرست پنجره‌ها"), self.list_windows), self.windows,
                  button(tr("Capture window", "تصویر پنجره"), self.window_image))
        bar.setStretch(1, 1)
        panel.addLayout(bar)
        guide = hint(tr(
            "Window capture includes visible overlays. Drag on the preview to read just one area.",
            "هر چه روی پنجره دیده می‌شود ممکن است در عکس باشد. روی پیش‌نمایش دور متن دلخواه بکش."))
        self.restore_btn = button(tr("Whole image", "کل تصویر"), self.restore_image)
        guide_bar = row(guide, self.restore_btn)
        guide_bar.setStretch(0, 1)
        panel.addLayout(guide_bar)
        self.preview = Canvas(crop_enabled=True)
        self.preview.cropped.connect(self.crop_text)
        panel.addWidget(self.preview, 1)
        self.origin = label("", "aiState")
        self.languages = combo([("eng+fas", tr("Persian + English", "فارسی و انگلیسی")),
                                ("fas", tr("Persian", "فارسی")), ("eng", tr("English", "انگلیسی")),
                                ("code", tr("Terminal & code", "ترمینال و کد"))])
        self.languages.currentIndexChanged.connect(self.ocr_hint)
        self.ocr_btn = button(tr("Read text", "خواندن متن"), self.ocr, "primary")
        panel.addLayout(row(self.origin, None, button(tr("Open image", "باز کردن عکس"), self.open_image),
                            self.languages, self.ocr_btn))

    def text_page(self):
        panel = self.page(tr("Text and explanation", "متن و توضیح"))
        panel.addWidget(hint(tr("Correct the text first. Select up to 1,800 characters or use the whole short text. "
                                "Only the reviewed text goes to the selected local model.",
                                "متن را اصلاح کن. تا ۱۸۰۰ نویسه انتخاب کن یا از کل متن کوتاه استفاده کن. "
                                "فقط متن تأییدشده به مدل محلی انتخابی فرستاده می‌شود.")))
        self.zeros_btn = button(tr("Review zeros", "بررسی صفرها"), self.review_zeros, "alert")
        self.zeros_btn.hide()
        panel.addLayout(row(label(tr("Editable text", "متن قابل ویرایش"), "aiState"), None, self.zeros_btn,
                            button(tr("Copy text", "کپی متن"), self.copy_text),
                            button(tr("Explain locally", "توضیح محلی"), self.explain, "primary")))
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText(tr("Read an image or paste a message here.", "تصویر را بخوان یا متن را اینجا بچسبان."))
        self.text.textChanged.connect(self.text_changed)
        panel.addWidget(self.text, 1)
        panel.addWidget(label(tr("Explanation", "توضیح"), "aiState"))
        self.answer = QPlainTextEdit()
        self.answer.setReadOnly(True)
        self.answer.setPlaceholderText(tr("Answers cannot trigger actions.", "پاسخ مدل نمی‌تواند فرمانی اجرا کند."))
        panel.addWidget(self.answer, 1)

    def action_page(self):
        panel = self.page(tr("Mouse and keyboard", "موس و صفحه‌کلید"))
        self.target_name = label("", "aiState")
        self.target_name.setWordWrap(True)
        panel.addWidget(self.target_name)
        panel.addWidget(hint(tr(
            "Capture a window first. Mark one point in this preview or type one line in Notepad. "
            "After confirmation the window comes forward for 3 seconds. Hold Esc to cancel.",
            "اول از پنجرهٔ مورد نظر عکس بگیر. در پیش‌نمایش یک نقطه انتخاب کن یا یک خط در Notepad بنویس. "
            "پس از تأیید، پنجره ۳ ثانیه جلو می‌آید. برای لغو Esc را نگه دار.")))
        self.map = Canvas()
        self.map.setCursor(Qt.CrossCursor)
        self.map.picked.connect(self.mark)
        panel.addWidget(self.map, 1)
        self.location = label("", "aiState")
        self.action = combo([("move", tr("Move pointer", "حرکت نشانگر")),
                             ("click", tr("Single click", "یک کلیک")),
                             ("up", tr("Scroll up", "پیمایش بالا")),
                             ("down", tr("Scroll down", "پیمایش پایین")),
                             ("type", tr("Type in Notepad", "تایپ در Notepad"))])
        self.action.currentIndexChanged.connect(self.action_changed)
        self.literal = line(tr("One line, up to 160 characters", "یک خط، حداکثر ۱۶۰ نویسه"))
        self.literal.setMaxLength(160)
        self.arm_btn = button(tr("Review action", "بررسی عمل"), self.arm, "alert")
        panel.addWidget(self.literal)
        panel.addLayout(row(self.action, self.location, None, self.arm_btn))

    def tools_page(self):
        panel = self.page(tr("Tools", "ابزارها"))
        panel.addWidget(label(tr("Public page", "صفحهٔ عمومی"), "aiState"))
        self.url = line("https://example.org/")
        self.url.setLayoutDirection(Qt.LeftToRight)
        self.url.setMaxLength(1000)
        bar = row(self.url, button(tr("Read page", "خواندن صفحه"), self.web))
        bar.setStretch(0, 1)
        panel.addLayout(bar)
        panel.addWidget(hint(tr("One public HTTPS page. No account or scripts. Results replace the editable text.",
                                "یک صفحهٔ عمومی HTTPS بدون حساب یا اسکریپت. نتیجه جایگزین متن قابل ویرایش می‌شود.")))
        panel.addSpacing(6)
        panel.addWidget(label(tr("Local files", "فایل‌های محلی"), "aiState"))
        panel.addLayout(row(button(tr("Read file", "خواندن فایل"), self.open_file),
                            button(tr("Save new .txt", "ذخیرهٔ فایل متنی جدید"), self.save_file),
                            button(tr("Open in VS Code", "باز کردن در VS Code"), self.open_code), None))
        panel.addWidget(hint(tr("Choose a small UTF-8 file. Reading replaces the editable text. Saving creates a new "
                                "text file. VS Code opens a separately chosen file.",
                                "یک فایل کوچک UTF-8 انتخاب کن. خواندن فایل جای متن قابل ویرایش را می‌گیرد. "
                                "ذخیره فقط فایل جدید می‌سازد. برای VS Code فایل را جدا انتخاب کن.")))
        panel.addSpacing(6)
        panel.addWidget(label(tr("Drafts from editable text", "پیش‌نویس از متن قابل ویرایش"), "aiState"))
        self.address = line("name@example.org")
        self.address.setLayoutDirection(Qt.LeftToRight)
        bar = row(self.address, button(tr("Email draft", "پیش‌نویس ایمیل"), self.mail),
                  button(tr("Copy for WhatsApp", "کپی برای واتس‌اپ"), self.message))
        bar.setStretch(0, 1)
        panel.addLayout(bar)
        panel.addWidget(hint(tr("Review the exact text. Your mail app opens a draft. For WhatsApp, copy the draft "
                                "and open WhatsApp Web. Choose a recipient and send manually.",
                                "متن را بازبینی کن. برنامهٔ ایمیل پیش‌نویس را باز می‌کند. برای واتس‌اپ، متن کپی "
                                "و نسخهٔ وب باز می‌شود. انتخاب مخاطب و ارسال با خودت است.")))
        panel.addStretch()

    def note(self, message, error=False):
        self.status.setText(message)
        self.status.setStyleSheet("color: #ffa094" if error else "")

    def busy(self, job=""):
        self.job = job
        self.tabs.setEnabled(not job)
        self.clear_btn.setEnabled(not job)
        self.cancel_btn.setEnabled(bool(job))
        if job:
            self.clock.start()
        else:
            self.clock.stop()

    def reset_screens(self):
        self.monitors.clear()
        for i, screen in enumerate(QApplication.screens(), 1):
            name = screen.name()
            self.monitors.addItem(tr(f"Display {i}", f"نمایشگر {i}") + ("  •  " + name if name else ""), screen)

    def forget_target(self):
        self.target = self.gesture = self.focus_id = None
        self.map.show_image(QImage())
        self.location.clear()
        self.literal.setText("")
        self.action.setCurrentIndex(0)
        self.target_name.setText(tr("No target window", "پنجرهٔ هدف انتخاب نشده"))
        self.action_changed()

    def clear(self):
        self.stop()
        self.forget_target()
        self.full_image = QImage()
        self.source_name = ""
        self.restore_btn.setEnabled(False)
        self.preview.show_image(QImage())
        self.code_result = False
        for edit in (self.text, self.answer):
            edit.setPlainText("")
        for field in (self.url, self.address):
            field.setText("")
        self.origin.clear()
        self.ocr_btn.setEnabled(False)
        self.windows.clear()
        self.windows.addItem(tr("List windows to choose one", "برای انتخاب پنجره، فهرست را بگیر"), None)
        self.note(tr("Select a source. OCR, camera and web reading use Setup-Vision.bat.",
                     "منبع را انتخاب کن. برای تشخیص متن، دوربین یا خواندن وب، Setup-Vision.bat را اجرا کن."))

    def show_capture(self, image, source, target=None):
        if image.isNull() or image.width()*image.height() > vision.MAX_PIXELS:
            raise ValueError
        self.forget_target()
        self.full_image = image
        self.source_name = source
        self.show_ocr_area(image, False, new_source=True)
        if target:
            self.target = target
            self.map.show_image(image)
            self.target_name.setText(Path(target.exe).name + "   •   " + target.title[:70])
            self.action_changed()
        self.tabs.setCurrentIndex(0)

    def show_ocr_area(self, image, cropped, *, new_source=False):
        # The pointer tab always uses the original window and its original coordinates.
        self.preview.show_image(image)
        self.restore_btn.setEnabled(cropped)
        # Refining a rectangle should not erase manual edits before a new read.
        if new_source or not self.text.document().isModified():
            self.code_result = False
            self.text.setPlainText("")
            self.text.setLineWrapMode(QPlainTextEdit.WidgetWidth)
            self.text.setLayoutDirection(self.layoutDirection())
        self.answer.clear()
        source = tr("Crop", "برش") if cropped else self.source_name
        self.origin.setText(f"{source}   •   {image.width()} × {image.height()}")
        self.ocr_btn.setEnabled(min(image.width(), image.height()) >= 8)
        self.ocr_hint()

    @guarded
    def crop_text(self, rect):
        if self.job or not self.preview.image.rect().contains(rect) or min(rect.width(), rect.height()) < 8:
            return
        if rect != self.preview.image.rect():
            self.show_ocr_area(self.preview.image.copy(rect), True)

    def restore_image(self):
        if not self.job and not self.full_image.isNull():
            self.show_ocr_area(self.full_image, False)

    def ocr_hint(self):
        if self.job or self.preview.image.isNull():
            return
        if not self.ocr_btn.isEnabled():
            self.note(tr("Choose a larger image.", "تصویر بزرگ‌تری انتخاب کن."), True)
        elif self.languages.currentData() == "code":
            self.note(tr("For English code, frame one block of lines without menus, then choose Read text.",
                         "برای کد انگلیسی، فقط دور خط‌های موردنظر، بدون منوها، بکش و «خواندن متن» را بزن."))
        elif self.restore_btn.isEnabled():
            self.note(tr("Read text uses this crop. Drag again to narrow it further.",
                         "فقط متن همین بخش خوانده می‌شود. برای برش دقیق‌تر دوباره دور متن بکش."))
        else:
            self.note(tr("For logs, drag around the output and choose Terminal & code.",
                         "برای گزارش انگلیسی، دور خروجی بکش و «ترمینال و کد» را از فهرست زبان انتخاب کن."))

    @guarded
    def list_windows(self):
        self.reset_screens()
        self.windows.clear()
        for target in win.windows():
            title = Path(target.exe).name + "   •   " + target.title
            self.windows.addItem(title, target)
        if not self.windows.count():
            self.note(tr("V01 • No visible windows. Restore a window and refresh the list.",
                         "V01 • پنجره‌ای پیدا نشد. پنجره را از حالت کوچک‌شده خارج کن و فهرست را تازه کن."), True)
            return
        self.note(tr("Choose a visible, restored window.", "پنجره‌ای را انتخاب کن که باز و قابل مشاهده باشد."))

    def conceal(self):
        self.hidden_for_capture = True
        self.setWindowOpacity(0)
        self.parent().setWindowOpacity(0)

    def reveal(self):
        if self.hidden_for_capture:
            self.hidden_for_capture = False
            self.parent().setWindowOpacity(1)
            self.setWindowOpacity(1)
            if not self.ended:
                self.raise_()
                self.activateWindow()

    def region(self):
        screen = self.monitors.currentData()
        if screen in QApplication.screens():
            self.pending = screen
            self.busy("region")
            self.conceal()
            self.due = time.monotonic() + 0.35
        else:
            self.reset_screens()

    @guarded
    def window_image(self):
        target = self.windows.currentData()
        if not target:
            self.note(tr("List windows and choose one first.", "اول فهرست پنجره‌ها را بگیر و یکی را انتخاب کن."), True)
            return
        self.forget_target()
        self.pending = target
        try:
            win.activate(target)
        except win.NotForeground:
            # Windows can decline focus changes. Only a capture request may wait
            # for the user to switch manually. An input action must stop instead.
            self.due = time.monotonic() + 8
            self.note(tr("Switch to the selected window with Alt+Tab within 8 seconds. Esc cancels.",
                         "تا ۸ ثانیه با Alt+Tab به پنجرهٔ انتخابی برو. برای لغو Esc را بزن."))
            self.busy("wait-focus")
            return
        self.begin_window_capture()

    def begin_window_capture(self):
        self.note(tr("Capturing the selected window…", "در حال گرفتن تصویر پنجرهٔ انتخابی…"))
        self.busy("window")
        self.conceal()
        self.due = time.monotonic() + 0.45

    def capture(self):
        job, pending = self.job, self.pending
        self.pending = None
        if job == "window":
            image = win.visible_image(pending)
            self.reveal()
            self.busy()
            self.show_capture(image, tr("Window", "پنجره"), pending)
            return
        image = win.screenshot(pending)
        self.busy("selecting")
        # Keep the parent invisible while the frozen frame is shown.
        region = self.region_dialog = Region(self, image, pending)
        try:
            accepted = region.exec() == QDialog.Accepted
        finally:
            self.region_dialog = None
            region.canvas.show_image(QImage())
            region.deleteLater()
            self.reveal()
        if self.ended or self.job != "selecting":
            return
        self.busy()
        if accepted:
            self.show_capture(region.selection, tr("Region", "ناحیه"))
        else:
            self.note(tr("Selection cancelled.", "انتخاب لغو شد."))

    @guarded
    def open_image(self):
        name, _ = QFileDialog.getOpenFileName(self, tr("Open image", "باز کردن عکس"), "",
                                              "PNG / JPEG (*.png *.jpg *.jpeg)")
        if not name or self.ended:
            return
        path = Path(name)
        if (not path.is_absolute() or not path.is_file() or path.stat().st_size > 24*1024*1024
                or path.suffix.lower() not in (".png", ".jpg", ".jpeg")):
            raise ValueError
        reader = QImageReader(str(path))
        reader.setAutoDetectImageFormat(False)
        reader.setFormat(b"png" if path.suffix.lower() == ".png" else b"jpeg")
        reader.setAutoTransform(True)
        size = reader.size()
        if not size.isValid() or size.width()*size.height() > vision.MAX_PIXELS:
            raise ValueError
        self.show_capture(reader.read(), tr("Image", "عکس"))

    @guarded
    def camera(self):
        if not vision.WORKER.is_file():
            self.failed("photo", 2)
            return
        index = self.device.currentData()
        if self.confirm(tr("Take one photo?", "یک عکس گرفته شود؟"), self.device.currentText(),
                        tr("Allow camera access for one photo. Jarvis closes the camera before displaying the frame. "
                           "Anyone in view may be captured.",
                           "مجوز برای یک عکس است. پیش از نمایش، دوربین بسته می‌شود. افراد حاضر در کادر هم ممکن است در عکس باشند.")):
            self.busy("photo")
            self.note(tr("Taking one photo…", "در حال گرفتن یک عکس…"))
            self.worker.start(dict(job="photo", device=index))

    @guarded
    def ocr(self):
        if self.job or self.preview.image.isNull():
            return
        options, pixels = ocr_data(self.preview.image, self.languages.currentData())
        self.busy("ocr")
        self.note(tr("Reading text on this PC…", "در حال تشخیص متن روی همین دستگاه…"))
        self.worker.start(options, pixels)

    def confirm(self, title, details, caution, sensitive=False):
        revision = self.revision
        return (not self.ended and not self.job and review(self, title, details, caution, sensitive)
                and not self.ended and not self.job and self.revision == revision)

    def set_text(self, text, *, code=False):
        self.answer.clear()
        self.code_result = code
        self.text.setLayoutDirection(Qt.LeftToRight if code else self.layoutDirection())
        self.text.setLineWrapMode(QPlainTextEdit.NoWrap if code else QPlainTextEdit.WidgetWidth)
        self.text.setPlainText(text)
        self.tabs.setCurrentIndex(1)
        if code and text.strip():
            self.note(tr("Check paths and versions against the image. OCR can misread 0 as @.",
                         "مسیرها و نسخه‌ها را با تصویر مقایسه کن. ممکن است صفر به شکل @ خوانده شده باشد."))
        elif text.strip():
            self.note(tr("Review the text before using it.", "پیش از استفاده متن را بازبینی کن."))
        else:
            self.note(tr("No text found. Try a tighter region or another language.",
                         "متنی پیدا نشد. ناحیهٔ کوچک‌تر یا زبان دیگری را امتحان کن."), True)

    def text_changed(self):
        self.answer.clear()
        self.zeros_btn.setVisible(self.code_result and self.text.document().characterCount() <= vision.MAX_TEXT + 1
                                  and bool(vision.zero_suggestions(self.text.toPlainText())[1]))

    def review_zeros(self):
        if self.job or not self.code_result:
            return
        original = self.text.toPlainText()
        draft, differences = vision.zero_suggestions(original)
        if not differences or not self.confirm(
                tr("Replace possible zeros?", "صفرهای احتمالی جایگزین شوند؟"), differences,
                tr("Compare each original (−) and suggestion (+) with the image. Confirm to apply all changes. "
                   "Cancel to edit by hand.",
                   "خط اصلی (−) و پیشنهاد (+) را با تصویر مقایسه کن. تأیید همهٔ تغییرها را اعمال می‌کند. "
                   "برای ویرایش دستی «لغو» را بزن.")):
            return
        if self.code_result and self.text.toPlainText() == original:
            cursor = self.text.textCursor()
            cursor.select(QTextCursor.Document)
            cursor.insertText(draft)
            cursor.movePosition(QTextCursor.Start)
            self.text.setTextCursor(cursor)
            self.text.setFocus()
            self.note(tr("Applied. Ctrl+Z undoes this edit.", "تغییرها اعمال شد. برای بازگردانی Ctrl+Z را بزن."))

    @guarded
    def completed(self, job, data):
        if self.job != job:
            return
        self.busy()
        if job == "photo":
            self.show_capture(QImage.fromData(data, "PNG"), tr("Camera", "دوربین"))
        else:
            self.set_text(data.decode("utf-8")[:vision.MAX_TEXT],
                          code=job == "ocr" and self.languages.currentData() == "code")

    def failed(self, job, code):
        if self.ended or (self.job and self.job != job):
            return
        self.busy()
        if code == 2:
            msg = tr("Run Setup-Vision.bat for this tool. Web reading also needs Edge or Chrome.",
                     "برای این ابزار Setup-Vision.bat را اجرا کن. خواندن وب به Edge یا Chrome هم نیاز دارد.")
        elif job == "photo":
            msg = tr("Camera unavailable. Check privacy settings and device number.",
                     "دوربین در دسترس نیست. مجوز ویندوز و شمارهٔ دوربین را بررسی کن.")
        elif job == "web":
            msg = tr("Cannot read this page. Use a direct public HTML address without redirects.",
                     "صفحه خوانده نشد. نشانی مستقیم صفحهٔ عمومی HTML بدون تغییر مسیر را بده.")
        else:
            msg = tr("OCR failed. Try a smaller image or reinstall OCR with Setup-Vision.bat.",
                     "تشخیص متن ناموفق بود. تصویر کوچک‌تری بگیر یا نصب تشخیص متن را تکرار کن.")
        self.note(msg, True)

    def excerpt(self):
        cur = self.text.textCursor()
        return cur.selectedText().replace("\u2029", "\n") if cur.hasSelection() else self.text.toPlainText()

    def copy_text(self):
        text = self.excerpt()
        if text.strip() and self.confirm(tr("Copy text?", "متن کپی شود؟"), text,
                tr("Other applications and clipboard history may read this text.",
                   "برنامه‌های دیگر و تاریخچهٔ کلیپ‌بورد ممکن است به این متن دسترسی داشته باشند.")):
            QApplication.clipboard().setText(text)
            self.note(tr("Text copied.", "متن کپی شد."))

    @guarded
    def explain(self):
        parent = self.parent()
        if not parent.chat_enabled or not parent.model:
            self.note(tr("Enable Local AI and select an installed model first.",
                         "اول «هوش محلی» را روشن و یک مدل نصب‌شده انتخاب کن."), True)
            return
        text = self.excerpt()
        if not text.strip() or len(text) > 1800:
            self.note(tr("Select 1–1,800 characters in the top box.", "در کادر بالا ۱ تا ۱۸۰۰ نویسه انتخاب کن."), True)
            return
        model = parent.model
        body = vision.explanation(model, text, current())
        if self.confirm(tr("Explain locally", "توضیح محلی"), self.local.title + "  •  " + model + "\n\n" + text,
                        tr("This excerpt goes to the local text service. Review private fields. No screenshot, "
                           "history or online provider is included.",
                           "این بخش به سرویس متن محلی می‌رسد. اطلاعات شخصی را بررسی کن. عکس و تاریخچه "
                           "ارسال نمی‌شوند و از بخش آنلاین استفاده نمی‌شود.")):
            if not parent.chat_enabled or parent.model != model or self.excerpt() != text:
                return
            self.answer.clear()
            self.busy("explain")
            self.note(tr("Explaining locally…", "در حال توضیح با مدل محلی…"))
            self.local.start("chat", model, body)

    def delta(self, text):
        if self.job == "explain":
            cursor = self.answer.textCursor()
            cursor.movePosition(QTextCursor.End)
            cursor.insertText(text)

    def explained(self, kind, answer, limited):
        if self.job == "explain" and kind == "chat":
            self.busy()
            self.answer.setPlainText(answer)
            self.note(tr("Partial answer. Try a shorter selection.", "پاسخ ناقص است. متن کوتاه‌تری انتخاب کن.")
                      if limited else tr("Local explanation ready.", "توضیح محلی آماده است."))

    def model_error(self, kind, message):
        if self.job == "explain":
            self.answer.clear()
            self.busy()
            self.note(message, True)

    def mark(self, point):
        if self.target and self.map.image.rect().contains(point):
            self.map.mark = point
            self.map.update()
            self.location.setText(f"X {point.x()}   Y {point.y()}")
            self.action_changed()

    def action_changed(self, *_):
        typing = self.action.currentData() == "type"
        self.literal.setVisible(typing)
        self.location.setVisible(not typing)
        self.arm_btn.setEnabled(bool(self.target and (typing or self.map.mark is not None)))

    @guarded
    def arm(self):
        target = self.target
        if not target:
            return
        action = self.action.currentData()
        details = target.exe + "\n" + target.title + f"\nPID {target.pid}\n\n" + self.action.currentText()
        if action == "type":
            if Path(target.exe).name.lower() != "notepad.exe" or not self.literal.text().strip():
                self.note(tr("Capture Notepad with the caret in its document and enter one line.",
                             "از Notepad با مکان‌نما در متن عکس بگیر و یک خط وارد کن."), True)
                return
            gesture = vision.Gesture(target, action, text=self.literal.text())
            details += "\n" + gesture.text
        else:
            if self.map.mark is None:
                return
            point = self.map.mark
            pos = target.bounds[0]+point.x(), target.bounds[1]+point.y()
            gesture = vision.Gesture(target, action, point=pos)
            details += f"\nX {pos[0]}   Y {pos[1]}"
        if not self.confirm(tr("Review one action", "بازبینی یک عمل"), details, tr(
                "A click can submit a form or change data. Typing may replace selected text. "
                "Only continue on a safe target. The target comes forward for 3 seconds. Hold Esc to stop.",
                "کلیک می‌تواند فرم بفرستد یا داده را تغییر دهد. تایپ ممکن است جای متن انتخابی را بگیرد. "
                "فقط روی مقصد مطمئن ادامه بده. پنجره ۳ ثانیه جلو می‌آید. برای توقف Esc را نگه دار."),
                sensitive=True):
            return
        if target != self.target:
            return
        self.gesture = gesture
        self.busy("armed")
        self.conceal()
        win.activate(target)
        self.due = time.monotonic() + 3.0

    @guarded
    def tick(self):
        if not self.job:
            return
        if win.emergency():
            self.stop()
            return
        if self.job == "wait-focus":
            if time.monotonic() >= self.due:
                raise win.NotForeground()
            if win.in_front(self.pending):
                win.foreground(self.pending)
                self.begin_window_capture()
            return
        if self.job == "armed":
            gesture = self.gesture
            win.foreground(gesture.target)
            if gesture.kind == "type":
                focus = win.editor_focus(gesture.target)
                if self.focus_id is not None and self.focus_id != focus:
                    raise OSError
                self.focus_id = focus
            if time.monotonic() >= self.due:
                self.clock.stop()
                win.checked_input(gesture, self.map.image, self.focus_id)
                self.forget_target()
                self.busy("return")
                self.due = time.monotonic() + 0.20
        elif self.job == "return":
            if time.monotonic() >= self.due:
                self.reveal()
                self.busy()
                self.note(tr("One action sent. Capture again for another.",
                             "یک عمل ارسال شد. برای کار بعدی دوباره تصویر بگیر."))
        elif self.job in ("region", "window") and time.monotonic() >= self.due:
            self.capture()

    @guarded
    def web(self):
        url = self.url.text().strip()
        try:
            vision.public_url(url)
        except ValueError:
            self.note(tr("Enter a direct public https:// URL.", "نشانی مستقیم و عمومی با https:// وارد کن."), True)
            return
        if not vision.WORKER.is_file():
            self.failed("web", 2)
            return
        if self.confirm(tr("Read a public web page?", "صفحهٔ عمومی خوانده شود؟"), url,
                        tr("This sends the URL to the website and replaces editable text. No sign-in or redirects. "
                           "Use only a public address without private links or tokens.",
                           "نشانی به سایت فرستاده و نتیجه جایگزین متن می‌شود. بدون ورود یا تغییر مسیر. "
                           "فقط نشانی عمومی بدون توکن یا لینک خصوصی وارد کن."), True):
            self.busy("web")
            self.note(tr("Reading the selected page…", "در حال خواندن صفحهٔ انتخابی…"))
            self.worker.start(dict(job="web", url=url))

    def select_file(self):
        file, _ = QFileDialog.getOpenFileName(self, tr("Choose a text file", "انتخاب فایل متنی"),
            "", "Text (" + " ".join("*" + ext for ext in sorted(vision.TEXT_FILES)) + ")")
        return vision.local_path(file) if file and not self.ended else None

    @guarded
    def open_file(self):
        path = self.select_file()
        if path:
            self.set_text(vision.read_document(path))

    @guarded
    def save_file(self):
        text = self.text.toPlainText()
        if not text.strip() or len(text) > vision.MAX_TEXT:
            self.note(tr("Enter up to 16,000 characters in Text first.", "در قسمت متن تا ۱۶۰۰۰ نویسه وارد کن."), True)
            return
        name, _ = QFileDialog.getSaveFileName(self, tr("New text file", "فایل متنی جدید"), "", "Text (*.txt)")
        if not name:
            return
        path = vision.local_path(name if Path(name).suffix else name + ".txt", True)
        if self.confirm(tr("Create a text file?", "فایل متنی ساخته شود؟"), str(path) + "\n\n" + text,
                        tr("The file is plain text. Keep private content outside shared and synced folders.",
                           "فایل بدون رمزگذاری است. اطلاعات خصوصی را بیرون پوشهٔ مشترک یا همگام‌شده نگه دار."), True):
            vision.new_document(path, text)
            self.note(tr("New text file saved.", "فایل متنی جدید ذخیره شد."))

    @guarded
    def open_code(self):
        path = self.select_file()
        if path:
            exe = vision.code_editor()
            if self.confirm(tr("Open in VS Code?", "در VS Code باز شود؟"), str(exe) + "\n" + str(path),
                            tr("Open the chosen file in a new window with extensions disabled. Jarvis does not run it.",
                               "فایل در پنجرهٔ جدید با درخواست غیرفعال‌سازی افزونه‌ها باز می‌شود. جارویس آن را اجرا نمی‌کند."), True):
                subprocess.Popen([str(exe), "--new-window", "--disable-extensions", str(vision.local_path(path))],
                                 cwd=str(exe.parent))
                self.note(tr("Open request sent to VS Code.", "درخواست باز کردن به VS Code فرستاده شد."))

    @guarded
    def mail(self):
        address, text = self.address.text().strip(), self.text.toPlainText()
        try:
            uri = vision.draft_url(address, text)
        except ValueError:
            self.note(tr("Check the recipient and shorten the editable text.",
                         "گیرنده را بررسی و متن قابل ویرایش را کوتاه کن."), True)
            return
        if self.confirm(tr("Open an email draft?", "پیش‌نویس ایمیل باز شود؟"), address + "\n\n" + text,
                        tr("Your default mail app receives the recipient and body. It may sync drafts. Send manually.",
                           "نشانی و متن به برنامهٔ ایمیل می‌رسد. ممکن است پیش‌نویس همگام شود. ارسال با خودت است."), True):
            if not QDesktopServices.openUrl(QUrl.fromEncoded(uri.encode("ascii"), QUrl.StrictMode)):
                raise OSError
            self.note(tr("Draft requested. Check your mail app.", "برنامهٔ ایمیل را برای پیش‌نویس بررسی کن."))

    @guarded
    def message(self):
        text = self.text.toPlainText()
        if not text.strip() or len(text) > 2000:
            self.note(tr("Enter 1–2,000 characters first.", "اول ۱ تا ۲۰۰۰ نویسه در قسمت متن بنویس."), True)
            return
        url = "https://web.whatsapp.com/"
        if self.confirm(tr("Copy and open WhatsApp Web?", "کپی و باز کردن واتس‌اپ وب؟"), url + "\n\n" + text,
                        tr("This replaces the clipboard and opens WhatsApp Web. Other apps may read the clipboard. "
                           "Choose the recipient, paste and send manually.",
                           "کلیپ‌بورد جایگزین و واتس‌اپ وب باز می‌شود. برنامه‌های دیگر ممکن است کلیپ‌بورد را بخوانند. "
                           "خودت مخاطب را انتخاب کن، متن را بچسبان و بفرست."), True):
            if not QDesktopServices.openUrl(QUrl(url)):
                raise OSError
            QApplication.clipboard().setText(text)
            self.note(tr("Text copied. No message sent.", "متن کپی شد. پیامی ارسال نشد."))

    def stop(self):
        self.revision += 1
        if self.job == "explain":
            self.answer.clear()
        if self.job == "armed":
            self.forget_target()
        self.pending = None
        self.busy()
        if self.region_dialog is not None:
            self.region_dialog.reject()
        self.worker.cancel()
        self.local.cancel()
        self.reveal()
        self.note(tr("Stopped.", "متوقف شد."))

    def reject(self):
        if self.job and not self.ended:
            self.stop()
        else:
            super().reject()

    def shutdown(self, *_):
        if self.ended:
            return
        self.ended = True
        self.clear()
        if isinstance(self.local, Studio):
            self.local.set_token("")
