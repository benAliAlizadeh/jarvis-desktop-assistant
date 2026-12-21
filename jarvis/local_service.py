"""Single in-flight loopback operation. Providers map a fixed endpoint table to payloads."""
import json

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkProxy, QNetworkReply, QNetworkRequest

from .chat import AnswerStream, KEEP_ALIVE, local_name, object_from
from .language import tr


class LocalService(QObject):
    models = Signal(list)
    piece = Signal(str)
    complete = Signal(str, str, bool)
    failed = Signal(str, str)
    stream_type = AnswerStream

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
        self.metrics = {}
        self.offline = False

    def start(self, operation, model, body=None):
        if operation not in ("warm", "chat", "intent", "unload", "list"):
            raise ValueError("Invalid operation")
        if operation != "list" and not local_name(model):
            raise ValueError("Invalid local model")
        if operation in ("chat", "intent") and (not isinstance(body, dict) or body.get("model") != model):
            raise ValueError("The requested model must match the selected model")
        self.cancel()
        self.metrics = {}
        self.operation, self.model, self.body = operation, model, body
        self.stream = self.stream_type() if operation == "chat" else None
        self.request("tags")

    def configure_request(self, request):
        pass

    def request(self, endpoint, payload=None):
        self.endpoint = endpoint
        self.buffer = bytearray()
        self.received = 0
        url = f"http://127.0.0.1:{self.port}{self.paths[endpoint]}"
        req = QNetworkRequest(QUrl(url))
        req.setAttribute(QNetworkRequest.RedirectPolicyAttribute, QNetworkRequest.ManualRedirectPolicy)
        for attr in (QNetworkRequest.CookieLoadControlAttribute, QNetworkRequest.CookieSaveControlAttribute,
                     QNetworkRequest.AuthenticationReuseAttribute):
            req.setAttribute(attr, QNetworkRequest.Manual)
        req.setRawHeader(b"Accept-Encoding", b"identity")
        self.configure_request(req)
        req.setTransferTimeout(5000 if payload is None else 90000)
        if payload is None:
            reply = self.net.get(req)
        else:
            req.setRawHeader(b"Content-Type", b"application/json")
            reply = self.net.post(req, json.dumps(payload, ensure_ascii=False).encode("utf-8"))
        self.reply = reply
        reply.setReadBufferSize(131072)
        reply.readyRead.connect(self.read)
        reply.finished.connect(self.finish)
        self.timer.start(6000 if payload is None else 60000 if self.operation == "intent"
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

    def succeed(self, answer="", limited=False):
        self.offline = False
        kind = self.operation
        self.cancel()
        self.complete.emit(kind, answer, limited)

    def timeout(self):
        if self.reply is not None:
            self.offline = self.reply.attribute(QNetworkRequest.HttpStatusCodeAttribute) is None
            self.error(tr(f"{self.title} timed out. Try again.", f"پاسخ {self.title} طول کشید. دوباره تلاش کن."))

    def read(self):
        reply = self.sender()
        if reply is self.reply and reply is not None:
            self.consume(reply, False)

    def consume(self, reply, final):
        try:
            data = bytes(reply.readAll())
            self.received += len(data)
            if self.received > (4194304 if self.endpoint == "chat" else 1048576):
                raise ValueError("Oversized response")
            status = reply.attribute(QNetworkRequest.HttpStatusCodeAttribute)
            self.offline = status is None
            if status != 200:
                self.error(self.http_error(status))
                return
            if self.endpoint == "chat" and self.operation == "chat":
                delta = self.stream.feed(data, final)
                if delta:
                    self.piece.emit(delta)
            else:
                self.buffer.extend(data)
            if final and self.reply is reply:
                self.next_step()
        except (ValueError, TypeError, RecursionError, OverflowError):
            self.error(tr("Incomplete or invalid local reply. Check the model and retry.",
                          "پاسخ محلی ناقص یا نامعتبر بود. مدل را بررسی کن و دوباره تلاش کن."))

    def http_error(self, status):
        if status is None:
            return tr(f"Cannot reach {self.title}. Start its local server and retry.",
                      f"ارتباط با {self.title} برقرار نشد. سرویس محلی را اجرا کن و دوباره تلاش کن.")
        return tr(f"{self.title} rejected the request (HTTP {status}). Check the model.",
                  f"{self.title} درخواست را نپذیرفت (HTTP {status}). مدل را بررسی کن.")

    def finish(self):
        reply = self.sender()
        if reply is not self.reply or reply is None:
            return
        self.timer.stop()
        if reply.error() != QNetworkReply.NoError:
            status = reply.attribute(QNetworkRequest.HttpStatusCodeAttribute)
            self.offline = status is None
            self.error(self.http_error(status if status != 200 else None))
            return
        self.consume(reply, True)

    def next_step(self):
        kind = self.operation
        if self.endpoint == "tags":
            names = self.inventory(object_from(self.buffer))
            old = self.reply
            self.models.emit(names)
            if old is not self.reply:
                return
            if kind == "list":
                self.succeed()
            elif self.model not in names:
                self.error(tr("Selected local model missing. Choose an installed model.",
                              "مدل انتخابی پیدا نشد. یک مدل نصب‌شده را انتخاب کن."))
            else:
                old.deleteLater()
                self.reply = None
                self.dispatch(kind)
        elif kind == "chat":
            self.metrics = self.stream.metrics
            self.succeed(self.stream.text.strip(), self.stream.truncated)
        else:
            self.handle_result(kind)
