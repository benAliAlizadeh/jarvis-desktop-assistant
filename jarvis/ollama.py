"""Single non-blocking Ollama operation. All network policy lives here."""
import json

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkProxy, QNetworkReply, QNetworkRequest

from .chat import AnswerStream, KEEP_ALIVE, inventory, object_from
from .language import tr
from .intents import parse_intent

PORT = 11434


class Ollama(QObject):
    models = Signal(list)
    piece = Signal(str)
    complete = Signal(str, str, bool)  # operation, answer, token limit reached
    failed = Signal(str, str)

    def __init__(self, parent):
        super().__init__(parent)
        self.net = QNetworkAccessManager(self)
        self.net.setProxy(QNetworkProxy(QNetworkProxy.NoProxy))
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self.timeout)
        self.reply = None
        self.operation = ""
        self.body = self.stream = None
        self.keep = KEEP_ALIVE

    def start(self, operation, model, body=None):
        if operation not in ("warm", "chat", "intent", "unload"):
            raise ValueError("Invalid operation")
        if operation in ("chat", "intent") and (not isinstance(body, dict) or body.get("model") != model):
            raise ValueError("The requested model must match the selected model")
        self.cancel()
        self.operation, self.model, self.body = operation, model, body
        if body is not None:
            self.body = dict(body, keep_alive=self.keep)
        self.stream = AnswerStream() if operation == "chat" else None
        # Recheck immediately before each load or chat. Never pull or substitute a model.
        self.request("tags")

    def request(self, endpoint, payload=None):
        self.endpoint = endpoint
        self.buffer = bytearray()
        self.received = 0
        req = QNetworkRequest(QUrl(f"http://127.0.0.1:{PORT}/api/{endpoint}"))
        req.setAttribute(QNetworkRequest.RedirectPolicyAttribute, QNetworkRequest.ManualRedirectPolicy)
        req.setRawHeader(b"Accept-Encoding", b"identity")
        req.setTransferTimeout(5000 if endpoint == "tags" else 90000)
        if payload is None:
            reply = self.net.get(req)
        else:
            req.setRawHeader(b"Content-Type", b"application/json")
            reply = self.net.post(req, json.dumps(payload, ensure_ascii=False).encode("utf-8"))
        self.reply = reply
        reply.setReadBufferSize(131072)
        reply.readyRead.connect(self.read)
        reply.finished.connect(self.finish)
        self.timer.start(6000 if endpoint == "tags" else 30000 if self.operation == "intent"
                         else 300000 if endpoint == "chat" else 90000)

    def cancel(self):
        self.timer.stop()
        self.operation = ""
        self.body = self.stream = None
        self.buffer = bytearray()
        old, self.reply = self.reply, None
        if old is not None:
            if old.isRunning():
                old.abort()
            old.deleteLater()

    def error(self, reason):
        kind = self.operation
        self.cancel()
        self.failed.emit(kind, reason)

    def timeout(self):
        if self.reply is not None:
            self.error(tr("Ollama timed out. Try again.", "پاسخ Ollama طول کشید. دوباره تلاش کن."))

    def read(self):
        reply = self.sender()
        if reply is self.reply and self.reply is not None:
            self.consume(reply, False)

    def consume(self, reply, final):
        try:
            data = bytes(reply.readAll())
            self.received += len(data)
            if self.received > (4194304 if self.endpoint == "chat" else 1048576):
                raise ValueError("Oversized response")
            if reply.attribute(QNetworkRequest.HttpStatusCodeAttribute) != 200:
                self.error(tr("Ollama rejected the request. Check the model.",
                              "درخواست پذیرفته نشد. مدل را بررسی کن."))
                return
            if self.endpoint == "chat" and self.operation == "chat":
                delta = self.stream.feed(data, final)
                if delta:
                    self.piece.emit(delta)
            else:
                self.buffer.extend(data)
            if final and self.reply is reply:
                self.next_step()
        except (ValueError, TypeError, RecursionError):
            self.error(tr("Incomplete or invalid local reply. Try again.",
                          "پاسخ محلی ناقص یا نامعتبر بود. دوباره تلاش کن."))

    def finish(self):
        reply = self.sender()
        if reply is not self.reply or self.reply is None:
            return
        self.timer.stop()
        if reply.error() != QNetworkReply.NoError:
            self.error(tr("Cannot reach Ollama. Start it and retry.",
                          "ارتباط با Ollama برقرار نشد. اجراش کن و دوباره تلاش کن."))
            return
        self.consume(reply, True)

    def next_step(self):
        kind = self.operation
        answer, limited = "", False
        if self.endpoint == "tags":
            names = inventory(object_from(self.buffer))
            self.models.emit(names)
            if self.model not in names:
                self.error(tr("Selected local model missing. Choose an installed model.",
                              "مدل انتخابی پیدا نشد. یک مدل نصب‌شده را انتخاب کن."))
                return
            self.reply.deleteLater()
            if kind in ("chat", "intent"):
                self.request("chat", self.body)
            elif kind == "unload":
                self.request("generate", {"model": self.model, "keep_alive": 0, "stream": False})
            else:
                self.request("generate", {"model": self.model, "keep_alive": self.keep,
                                          "stream": False, "options": {"num_ctx": 4096}})
            return
        elif kind in ("warm", "unload"):
            info = object_from(self.buffer)
            if info.get("done") is not True or (kind == "unload" and info.get("done_reason") != "unload"):
                raise ValueError("Model operation failed")
        elif kind == "intent":
            answer = parse_intent(self.buffer)
        else:
            answer, limited = self.stream.text.strip(), self.stream.truncated
        self.cancel()
        self.complete.emit(kind, answer, limited)
