"""User-initiated Ollama CPU measurements. Only fixed public questions enter the request."""
from time import perf_counter

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QFrame, QHBoxLayout, QPlainTextEdit,
                               QProgressBar, QVBoxLayout)

from .chat import DEFAULT_MODEL, chat_body
from .language import tr
from .ollama import Ollama
from .widgets import button, label, row

PROMPTS = ("سلام، خوبی؟ در یک جملهٔ کوتاه فارسی جواب بده.",
           "چرا آسمان آبی است؟ در دو جملهٔ ساده به فارسی توضیح بده.")
LIGHT = "qwen3:1.7b"


def sample_body(model, index):
    body = chat_body(model, PROMPTS[index], [], "fa")
    body["options"].update(num_predict=192, temperature=0, seed=42)
    return body


def throughput(metrics):
    count, duration = metrics.get("eval_count"), metrics.get("eval_duration")
    if not all(type(n) is int and 0 < n <= 10**14 for n in (count, duration)):
        return "—"
    return f"{count * 1e9 / duration:.2f} tok/s"


def footprint(metrics):
    size, vram = metrics.get("size"), metrics.get("size_vram")
    if type(size) is not int or not 0 < size <= 2**55:
        return tr("Memory and CPU placement unavailable", "حافظه و نوع پردازنده نامشخص")
    used = f"{size / 2**30:.2f} GiB"
    if type(vram) is not int or not 0 <= vram <= size:
        return used + tr(" • Processor unknown", " • پردازنده نامشخص")
    if vram:
        return used + f"   /   GPU {vram / 2**30:.2f} GiB"
    return "CPU   •   " + used


class ResultCard(QFrame):
    def __init__(self, title):
        super().__init__(objectName="box")
        box = QVBoxLayout(self)
        box.setContentsMargins(14, 14, 14, 14)
        box.setSpacing(10)
        box.addWidget(label(title, "aiState"))
        self.pick = QComboBox()
        self.pick.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.pick.setMinimumContentsLength(13)
        self.pick.setLayoutDirection(Qt.LeftToRight)
        box.addWidget(self.pick)
        self.place = label("", "answer")
        self.place.setWordWrap(True)
        box.addWidget(self.place)
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        options = self.output.document().defaultTextOption()
        options.setAlignment(Qt.AlignLeading)
        self.output.document().setDefaultTextOption(options)
        self.output.setPlaceholderText(tr("Test questions", "سؤال‌های آزمون") + "\n\n" + "\n\n".join(PROMPTS))
        self.output.setUndoRedoEnabled(False)
        box.addWidget(self.output, 1)

    def clear_results(self):
        self.output.clear()
        self.place.setText("—")

    def render(self, results):
        items = []
        for i, (answer, first, elapsed, metrics, limited) in enumerate(results):
            timing = tr(f"First text {first:.2f}s  •  Total {elapsed:.2f}s",
                        f"اولین متن {first:.2f} ثانیه  •  کل {elapsed:.2f} ثانیه")
            items.append(f"{PROMPTS[i]}\n{timing}\n{throughput(metrics)}\n\n{answer}" +
                         (tr("\n[Length limit]", "\n[پاسخ ناتمام]") if limited else ""))
        self.output.setPlainText("\n\n•••\n\n".join(items))


class CompareDialog(QDialog):
    def __init__(self, parent, preferred=DEFAULT_MODEL):
        super().__init__(parent)
        self.setLayoutDirection(parent.layoutDirection())
        self.setWindowTitle(tr("Compare local models", "مقایسهٔ مدل‌های محلی"))
        self.resize(888, 625)
        self.setMinimumSize(680, 505)
        self.preferred = preferred
        self.client = Ollama(self)
        self.client.cpu_only = True
        self.client.keep = "2m"
        self.client.models.connect(self.listed)
        self.client.piece.connect(self.first_piece)
        self.client.complete.connect(self.completed)
        self.client.failed.connect(self.failed)
        self.running = self.light_available = False
        self.finished.connect(lambda _: self.client.cancel())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)
        layout.addLayout(row(label(tr("Compare on CPU", "مقایسه روی CPU"), "hello"), None,
                             label("OLLAMA   /   127.0.0.1", "aiState")))
        intro = label(tr(
            "Each model warms up, then answers the same two Persian questions. No chat or notes are sent. "
            "The CPU request can reload a model used by other apps. Memory is the loaded model size.",
            "هر مدل ابتدا آماده می‌شود و به دو سؤال ثابت فارسی پاسخ می‌دهد. چت و یادداشت‌ها ارسال نمی‌شوند. "
            "آزمون ممکن است مدل مشترک را دوباره بارگیری کند. حافظه، اندازهٔ مدل بارگذاری‌شده است."), "tiny")
        intro.setWordWrap(True)
        layout.addWidget(intro)
        columns = QHBoxLayout()
        columns.setSpacing(14)
        self.cards = [ResultCard(tr("Model A", "مدل اول")), ResultCard(tr("Model B", "مدل دوم"))]
        for card in self.cards:
            columns.addWidget(card, 1)
            card.pick.currentIndexChanged.connect(self.selection)
        layout.addLayout(columns, 1)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(6)
        self.progress.setStyleSheet("QProgressBar{border:0;background:#182d46}QProgressBar::chunk{background:#68e1d3}")
        layout.addWidget(self.progress)
        self.status = label("", "answer")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.run_btn = button(tr("Run test", "شروع آزمون"), self.begin, "primary")
        self.stop_btn = button(tr("Stop", "توقف"), self.stop, "danger")
        self.refresh_btn = button(tr("Refresh", "تازه‌سازی"), self.refresh)
        self.copy_btn = button(tr("Copy results", "کپی نتایج"), self.copy)
        close = button(tr("Close", "بستن"), self.reject)
        for btn in (self.run_btn, self.stop_btn, self.refresh_btn, self.copy_btn, close):
            btn.setAutoDefault(False)
        layout.addLayout(row(self.run_btn, self.stop_btn, self.refresh_btn, None, self.copy_btn, close))
        self.refresh()

    def busy(self, active):
        self.running = active
        for card in self.cards:
            card.pick.setEnabled(not active)
        self.refresh_btn.setEnabled(not active)
        self.run_btn.setEnabled(not active and bool(self.cards[0].pick.currentData()))
        self.stop_btn.setEnabled(active)
        self.copy_btn.setEnabled(not active and any(c.output.toPlainText() for c in self.cards))

    def refresh(self):
        for card in self.cards:
            card.pick.clear()
        self.reset()
        self.status.setText(tr("Reading installed models…", "بررسی مدل‌های نصب‌شده…"))
        self.busy(True)
        self.client.start("list", "")

    def listed(self, names):
        if self.client.operation != "list":
            return
        first = self.preferred if self.preferred in names else (names[0] if names else "")
        for i, card in enumerate(self.cards):
            pick = card.pick
            pick.blockSignals(True)
            pick.clear()
            if i:
                pick.addItem(tr("Single model only", "فقط مدل اول"), "")
            for name in names:
                pick.addItem(name, name)
            if i:
                pick.setCurrentIndex(pick.findData(LIGHT) if LIGHT in names and first != LIGHT else 0)
            elif first:
                pick.setCurrentIndex(pick.findData(first))
            pick.blockSignals(False)
        self.light_available = LIGHT in names

    def reset(self):
        self.progress.setValue(0)
        for card in self.cards:
            card.clear_results()
        self.copy_btn.setEnabled(False)

    def selection(self, *_):
        self.reset()
        first, second = [c.pick.currentData() for c in self.cards]
        if not first:
            message = tr("No local models found. Install one in Ollama, then refresh.",
                         "مدل محلی پیدا نشد. پس از نصب مدل در Ollama فهرست را تازه کن.")
        elif first == second:
            message = tr("Choose different models.", "دو مدل متفاوت انتخاب کن.")
        elif not self.light_available and not second:
            message = tr("One model selected. Optional second model • ollama pull qwen3:1.7b",
                         "یک مدل انتخاب شده. برای نصب اختیاری مدل سبک در پاورشل بنویس  ollama pull qwen3:1.7b")
        else:
            message = tr("Compare the answers as well as the times.", "کیفیت جواب‌ها را هم در کنار زمان‌ها بررسی کن.")
        self.status.setText(message)
        self.run_btn.setEnabled(bool(first) and first != second and not self.running)

    def begin(self):
        names = [c.pick.currentData() for c in self.cards if c.pick.currentData()]
        if self.running or not names or len(set(names)) != len(names):
            return
        self.reset()
        self.busy(True)
        self.names, self.index = names, 0
        self.incomplete = False
        self.progress.setMaximum(len(names) * len(PROMPTS))
        self.warm()

    def warm(self):
        self.results = []
        name = self.names[self.index]
        self.status.setText(tr("Preparing model", "آماده‌سازی مدل") + "   •   " + name)
        self.client.start("warm", name)

    def sample(self):
        i = len(self.results)
        name = self.names[self.index]
        self.status.setText(tr(f"Question {i+1} of {len(PROMPTS)}", f"سؤال {i+1} از {len(PROMPTS)}") + "   •   " + name)
        self.first = None
        self.started = perf_counter()
        self.client.start("chat", name, sample_body(name, i))

    def first_piece(self, text):
        if self.running and text.strip() and self.first is None:
            self.first = perf_counter() - self.started

    def completed(self, kind, answer, limited):
        if not self.running:
            return
        if kind == "list":
            self.busy(False)
            self.selection()
        elif kind == "warm":
            self.sample()
        elif kind == "chat":
            elapsed = perf_counter() - self.started
            if limited:
                self.incomplete = True
            self.results.append((answer, self.first if self.first is not None else elapsed, elapsed,
                                 self.client.metrics, limited))
            self.cards[self.index].render(self.results)
            self.progress.setValue(self.index * len(PROMPTS) + len(self.results))
            if len(self.results) < len(PROMPTS):
                self.sample()
            else:
                self.client.running(self.names[self.index])
        elif kind == "running":
            self.finish_model(footprint(self.client.metrics))

    def finish_model(self, caption):
        self.cards[self.index].place.setText(caption)
        self.index += 1
        if self.index < len(self.names):
            self.warm()
        else:
            self.busy(False)
            if self.incomplete:
                self.status.setText(tr("Some answers are incomplete. Check both results before comparing.",
                                       "بعضی پاسخ‌ها کامل نیستند. قبل از مقایسه نتایج را بررسی کن."))
                return
            self.status.setText(tr("Test finished. Review each answer and check CPU placement.",
                                   "آزمون پایان یافت. جواب‌ها و نوع پردازنده را بررسی کن."))

    def failed(self, kind, reason):
        if not self.running:
            return
        if kind == "running":
            self.finish_model(footprint({}))
        elif kind in ("chat", "warm"):
            self.incomplete = True
            self.cards[self.index].output.appendPlainText(reason)
            self.finish_model(tr("Incomplete test", "آزمون ناقص"))
        else:
            self.busy(False)
            self.status.setText(reason)

    def stop(self):
        self.client.cancel()
        self.busy(False)
        self.status.setText(tr("Stopped. Results so far remain available.", "آزمون متوقف شد. نتایج قبلی حفظ شده‌اند."))

    def copy(self):
        report = ["Ollama • CPU request • 4096 context • 192 max tokens"]
        for card in self.cards:
            if card.output.toPlainText():
                report.append(f"{card.pick.currentData()}\n{card.place.text()}\n{card.output.toPlainText()}")
        QApplication.clipboard().setText("\n\n".join(report))
        self.status.setText(tr("Results copied to the clipboard.", "نتایج در کلیپ‌بورد کپی شد."))
