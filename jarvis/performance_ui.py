"""Run bounded measurements on demand. A failed optional service cannot stop later tests."""
from dataclasses import replace
import json
import math
from time import perf_counter

from PySide6.QtCore import QProcess, Qt, QTimer
from PySide6.QtWidgets import (QApplication, QDialog, QFrame, QGridLayout, QProgressBar, QVBoxLayout)

from . import ROOT, voice_config
from .chat import local_name
from .language import current, tr
from .ollama import Ollama
from .performance import IDLE_SECONDS, MISSING, MODES, Sample, report, request_body
from .studio import Studio
from .widgets import button, label, row


def choose_voice(window):
    if not window.audio_ready:
        return None
    for lang in dict.fromkeys([window.v_engine.currentData(), current(), "fa", "en"]):
        if lang in ("fa", "en") and voice_config.installed(lang):
            for model in dict.fromkeys([window.v_model.currentData(), *voice_config.RECOGNIZERS]):
                if model in voice_config.RECOGNIZERS and voice_config.installed(model):
                    return lang, model
    return None


def hint(message):
    w = label(message, "tiny")
    w.setWordWrap(True)
    return w


class PerformanceDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(tr("Jarvis • Performance", "جارویس • آزمون عملکرد"))
        self.resize(846, 565)
        self.host = parent
        self.worker = self.client = self.sample = None
        self.queue = []
        self.results, self.outcomes = {}, {}
        self.tick = QTimer(self)
        self.tick.timeout.connect(self.observe)
        self.deadline = QTimer(self, singleShot=True)
        self.deadline.timeout.connect(lambda: self.finish(tr("Timed out", "پایان مهلت")))
        self.next_test = QTimer(self, singleShot=True, interval=120)
        self.next_test.timeout.connect(self.advance)
        self.finished.connect(self.stop)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)
        self.start = button(tr("Run all", "آزمون کامل"), self.begin, "primary")
        self.cancel = button(tr("Stop", "توقف"), self.stop, "danger")
        layout.addLayout(row(label(tr("Performance", "آزمون عملکرد"), "hello"), None, self.cancel, self.start))
        layout.addWidget(hint(tr(
            "Idle for 10 s, then plan a command. Voice uses a fixed Piper → Whisper sample without recording or playback. "
            "The enabled local model gets one fixed prompt. No chat or notes are included.",
            "۱۰ ثانیه بیکاری و سپس بررسی یک فرمان. تست صدا با جملهٔ ثابت و بدون ضبط یا پخش انجام می‌شود. "
            "فقط یک سؤال ثابت به مدل محلی فعال می‌رسد. گفتگو و یادداشت‌ها ارسال نمی‌شوند.")))
        table = QFrame(objectName="box")
        grid = QGridLayout(table)
        grid.setContentsMargins(14, 14, 14, 14)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        layout.addWidget(table)
        headers = [tr("Test", "آزمون"), tr("Time (s)", "زمان (ثانیه)"), tr("Latency (ms)", "تأخیر (ms)"),
                   tr("App CPU %", "CPU برنامه ٪"), tr("App MB", "رم برنامه MB"),
                   tr("Host CPU %", "CPU کل ٪"), tr("Battery", "باتری")]
        for j, text in enumerate(headers):
            grid.addWidget(label(text, "tiny"), 0, j, Qt.AlignCenter)
        titles = [tr("Idle", "بیکار"), tr("Voice", "صدا"), tr("Model", "مدل")]
        self.cells, self.details, self.buttons = {}, {}, {}
        for i, mode in enumerate(MODES):
            y = i * 2 + 1
            run = button(titles[i], lambda m=mode: self.begin((m,)), "alert")
            grid.addWidget(run, y, 0)
            self.buttons[mode] = run
            self.cells[mode] = []
            for col in range(1, len(headers)):
                cell = label(MISSING, "aiState")
                cell.setLayoutDirection(Qt.LeftToRight)
                grid.addWidget(cell, y, col, Qt.AlignCenter)
                self.cells[mode].append(cell)
            detail = hint("")
            grid.addWidget(detail, y + 1, 0, 1, len(headers))
            self.details[mode] = detail
        self.defaults()
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(5)
        self.progress.setStyleSheet("QProgressBar {border:0; border-radius:2px; background:#182d46}"
                                    "QProgressBar::chunk {background:#6be2d5; border-radius:2px}")
        layout.addWidget(self.progress)
        self.message = label(tr("Select a test or run all.", "یک آزمون یا «آزمون کامل» را انتخاب کن."), "answer")
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        layout.addStretch()
        layout.addWidget(hint(tr(
            "Latency measures planning, first audio buffer or first visible text. App CPU is relative to one logical core. "
            "RAM is sampled peak RSS. External model processes contribute to host readings. Battery shows level and power source only.",
            "تأخیر برای برنامه‌ریزی، اولین بخش صدا یا اولین متن پاسخ است. مصرف برنامه نسبت به یک هسته و رم بر اساس اوج نمونه‌های RSS است. "
            "مصرف مدل خارجی در آمار کل سیستم می‌آید. برای باتری فقط درصد شارژ و وضعیت برق نمایش داده می‌شود.")))
        self.copy_result = button(tr("Copy report", "کپی گزارش"), self.copy)
        layout.addLayout(row(self.copy_result, None, button(tr("Close", "بستن"), self.reject)))
        self.busy(False)

    def defaults(self):
        self.details["idle"].setText(tr("Target • CPU below 1% and RAM up to 250 MB for the app",
                                        "هدف برای برنامه • پردازنده کمتر از ۱٪ و رم حداکثر ۲۵۰ مگابایت"))
        self.details["voice"].setText("Piper  →  Whisper")
        self.details["model"].setText(self.host.ai.title if self.host.chat_enabled else tr("Local AI is off", "هوش محلی خاموش است"))

    def busy(self, active):
        self.cancel.setEnabled(active)
        self.start.setEnabled(not active)
        for b in self.buttons.values():
            b.setEnabled(not active)
        self.copy_result.setEnabled(not active and bool(self.outcomes or self.results))
        self.progress.setRange(0, 1)
        self.progress.setValue(1 if not active and self.results else 0)

    def begin(self, modes=MODES):
        if self.sample or self.queue or self.next_test.isActive() or self.host.exiting:
            return
        self.queue = list(modes)
        for mode in modes:
            self.results.pop(mode, None)
            self.outcomes.pop(mode, None)
            for cell in self.cells[mode]:
                cell.setText(MISSING)
            self.details[mode].setText(tr("Waiting", "در انتظار"))
        self.busy(True)
        self.advance()

    def advance(self):
        if not self.queue:
            self.busy(False)
            self.message.setText(tr("Finished. Check each row for unavailable tests.",
                                    "پایان آزمون. وضعیت هر بخش را در همان ردیف ببین."))
            return
        mode = self.queue.pop(0)
        self.message.setText(tr("Running • ", "در حال اجرا • ") + self.buttons[mode].text())
        self.details[mode].setText(tr("Measuring…", "در حال اندازه‌گیری…"))
        # A marquee animates continuously and biases the idle CPU measurement.
        self.progress.setRange(0, IDLE_SECONDS if mode == "idle" else 1)
        self.progress.setValue(0)
        self.tick.setTimerType(Qt.PreciseTimer)
        self.sample = Sample(mode)
        self.tick.start(1000 if mode == "idle" else 250)
        self.deadline.start(15000 if mode == "idle" else 120000)
        if mode == "voice":
            self.start_voice()
        if mode == "model":
            self.start_model()

    def observe(self):
        if not self.sample:
            return
        self.sample.observe(self.worker.processId() if self.worker else 0)
        if self.sample.mode == "idle":
            elapsed = self.sample.elapsed()
            self.progress.setValue(int(elapsed))
            if elapsed >= IDLE_SECONDS:
                self.finish()

    def start_voice(self):
        pair = choose_voice(self.host)
        if not pair:
            self.finish(tr("Requires an installed Piper voice and Whisper.", "به صدای نصب‌شدهٔ Piper و مدل Whisper نیاز دارد."))
            return
        worker = self.worker = QProcess(self)
        worker.setWorkingDirectory(str(ROOT))
        worker.setStandardErrorFile(QProcess.nullDevice())
        self.buffer, self.voice_seconds = b"", None
        worker.readyReadStandardOutput.connect(lambda: self.voice_data(worker))
        worker.finished.connect(lambda code, status: self.voice_end(worker, code))
        worker.errorOccurred.connect(lambda error: self.voice_end(worker, 1) if error == QProcess.FailedToStart else None)
        worker.start(str(voice_config.PYTHON), ["-u", "-X", "utf8", "-m", "jarvis.benchmark_voice", *pair])

    def voice_data(self, worker):
        if worker is not self.worker:
            return
        self.buffer += bytes(worker.readAllStandardOutput())
        if len(self.buffer) > 4096:
            self.finish(tr("Invalid voice data.", "دادهٔ صدا معتبر نیست."))
            return
        while b"\n" in self.buffer:
            raw, self.buffer = self.buffer.split(b"\n", 1)
            try:
                event = json.loads(raw)
                if event["event"] == "first":
                    self.sample.first()
                    self.sample.observe(worker.processId())
                elif event["event"] == "done" and self.sample.first_ms is not None:
                    value = event["cpu"]
                    if type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 1e6:
                        self.voice_seconds = value
                        self.sample.observe(worker.processId())
            except (ValueError, TypeError, KeyError, RecursionError, OverflowError):
                continue

    def voice_end(self, worker, code):
        if worker is not self.worker:
            return
        self.voice_data(worker)
        if worker is not self.worker:
            return
        if code or self.voice_seconds is None:
            self.finish(tr("Voice test failed. Check local voice setup.", "آزمون صدا ناموفق بود. نصب مدل‌های صوتی را بررسی کن."))
        else:
            self.finish(voice_seconds=self.voice_seconds)

    def start_model(self):
        host = self.host
        if not host.chat_enabled or host.ai.operation or not local_name(host.model):
            self.finish(tr("Enable Local AI and choose an available model.", "هوش محلی را روشن و مدل را انتخاب کن."))
            return
        if host.provider.currentData() == "studio":
            self.client = Studio(self)
            self.client.set_token(host.ai.token)
        else:
            self.client = Ollama(self)
        client = self.client
        client.keep = host.ai.keep
        client.piece.connect(lambda text: self.sample.first() if client is self.client and text.strip() else None)
        client.complete.connect(lambda op, text, limited: self.finish() if client is self.client else None)
        client.failed.connect(lambda op, why: self.finish(tr("Local model unavailable or response incomplete.",
                                                             "مدل محلی در دسترس نیست یا پاسخ ناقص است."))
                              if client is self.client else None)
        client.start("chat", host.model, request_body(host.model))

    def release(self):
        self.tick.stop()
        self.deadline.stop()
        worker, self.worker = self.worker, None
        client, self.client = self.client, None
        if worker is not None:
            if worker.state() != QProcess.NotRunning:
                worker.kill()
                worker.waitForFinished(1000)
            worker.deleteLater()
        if client is not None:
            client.cancel()
            if isinstance(client, Studio):
                client.set_token("")
            client.deleteLater()

    def finish(self, error="", voice_seconds=None):
        sample, self.sample = self.sample, None
        if not sample:
            return
        mode = sample.mode
        if error:
            self.outcomes[mode] = error
            self.details[mode].setText(error)
        else:
            item = sample.finish(voice_seconds)
            if mode == "idle":
                start = perf_counter()
                self.host.planner.plan("system status")
                item = replace(item, latency_ms=(perf_counter() - start) * 1000)
            self.results[mode] = item
            for cell, value in zip(self.cells[mode], item.cells()):
                cell.setText(value)
            self.details[mode].setText(item.description())
        self.release()
        self.next_test.start()

    def stop(self, *_):
        self.next_test.stop()
        waiting, self.queue = self.queue, []
        if self.sample:
            waiting.insert(0, self.sample.mode)
            self.sample = None
        if waiting:
            self.message.setText(tr("Stopped.", "متوقف شد."))
            for mode in waiting:
                self.outcomes[mode] = tr("Cancelled", "لغو شد")
                self.details[mode].setText(self.outcomes[mode])
        self.release()
        self.busy(False)

    def copy(self):
        QApplication.clipboard().setText(report(self.results, self.outcomes))
        self.message.setText(tr("Report copied.", "گزارش کپی شد."))
