"""One non-streaming HTTPS POST per confirmation, with no redirects, cookies or retries."""
from PySide6.QtCore import QObject, QProcess, QTimer, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkProxy, QNetworkReply, QNetworkRequest
import sys
from pathlib import Path

from . import ROOT
from .cloud_api import MAX_AUDIO, MAX_JSON, headers, response_text
from .language import tr


def request_for(profile, key):
    req = QNetworkRequest(QUrl(profile.url, QUrl.StrictMode))
    if not req.url().isValid() or req.url().scheme() != "https" or req.url().toString() != profile.url:
        raise ValueError("Invalid API URL")
    req.setAttribute(QNetworkRequest.RedirectPolicyAttribute, QNetworkRequest.ManualRedirectPolicy)
    for attr in (QNetworkRequest.CookieLoadControlAttribute, QNetworkRequest.CookieSaveControlAttribute,
                 QNetworkRequest.AuthenticationReuseAttribute):
        req.setAttribute(attr, QNetworkRequest.Manual)
    req.setTransferTimeout(60000)
    req.setRawHeader(b"Content-Type", b"application/json")
    req.setRawHeader(b"Accept-Encoding", b"identity")
    for name, value in headers(profile.service, key).items():
        req.setRawHeader(name, value)
    return req


class Transport(QObject):
    result = Signal(str)
    sound = Signal(bytes)
    failed = Signal(str)
    credit_unknown = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.net = QNetworkAccessManager(self)
        self.net.setProxy(QNetworkProxy(QNetworkProxy.NoProxy))
        self.reply = None
        self.buffer = bytearray()
        self.timer = QTimer(self, singleShot=True, interval=90000)
        self.timer.timeout.connect(self.timeout)

    def post(self, approved, request):
        if self.reply is not None or request.url().toString() != approved.profile.url:
            raise ValueError("Destination changed")
        self.service = approved.profile.service
        self.account = approved.profile.account
        self.buffer.clear()
        self.reply = self.net.post(request, approved.body)
        self.reply.setReadBufferSize(65536)
        self.reply.readyRead.connect(self.read)
        self.reply.finished.connect(self.finish)
        self.timer.start()

    def cancel(self):
        self.timer.stop()
        reply, self.reply = self.reply, None
        if reply is not None:
            if reply.isRunning():
                reply.abort()
            reply.deleteLater()
        self.buffer.clear()

    def timeout(self):
        if self.reply is not None:
            self.cancel()
            self.failed.emit(tr("Request timed out.", "مهلت درخواست تمام شد."))

    def read(self):
        if self.reply is not None and self.sender() is self.reply:
            self.drain()

    def drain(self):
        self.buffer.extend(bytes(self.reply.readAll()))
        if len(self.buffer) > (MAX_AUDIO if self.service == "eleven" else MAX_JSON):
            self.cancel()
            self.failed.emit(tr("Response too large.", "حجم پاسخ بیش از حد بود."))

    def finish(self):
        if self.reply is None or self.sender() is not self.reply:
            return
        self.drain()
        reply = self.reply
        if reply is None:
            return
        status = reply.attribute(QNetworkRequest.HttpStatusCodeAttribute)
        error = reply.error()
        mime = bytes(reply.rawHeader("Content-Type")).lower().split(b";")[0].strip()
        data = bytes(self.buffer)
        self.cancel()
        # Never display the server body on failure. It can echo private fields.
        if status != 200 or error != QNetworkReply.NoError:
            if status in (401, 402, 403):
                self.credit_unknown.emit(self.account)
            if status in (401, 403):
                msg = tr("Check the API key and access permissions.", "کلید API و دسترسی سرویس را بررسی کن.")
            elif status in (402, 429):
                msg = tr("Check provider credit and rate limits.", "اعتبار و محدودیت تعداد درخواست سرویس را بررسی کن.")
            else:
                msg = tr("Connection failed or request rejected.", "اتصال ناموفق بود یا درخواست پذیرفته نشد.")
            self.failed.emit(msg + (f"  HTTP {status}" if type(status) is int else ""))
            return
        try:
            if self.service == "eleven":
                if (mime not in (b"audio/pcm", b"audio/l16", b"audio/raw", b"application/octet-stream", b"audio/x-pcm")
                        or len(data) < 480 or len(data) % 2 or data.startswith((b"RIFF", b"ID3", b"OggS"))):
                    raise ValueError
                self.sound.emit(data)
            else:
                self.result.emit(response_text(self.service, data))
        except (ValueError, AttributeError, TypeError, KeyError, RecursionError, OverflowError):
            self.failed.emit(tr("Invalid or incomplete reply.", "پاسخ نامعتبر یا ناتمام بود."))


class Playback(QObject):
    finished = Signal(bool)

    def __init__(self, parent):
        super().__init__(parent)
        self.process = None
        self.timer = QTimer(self, interval=145000, singleShot=True)
        self.timer.timeout.connect(self.timeout)

    def play(self, pcm):
        self.stop()
        proc = self.process = QProcess(self)
        proc.setWorkingDirectory(str(ROOT))
        proc.setStandardErrorFile(QProcess.nullDevice())
        proc.setStandardOutputFile(QProcess.nullDevice())
        proc.finished.connect(self.done)
        proc.errorOccurred.connect(self.issue)
        python = Path(sys.executable)
        if python.name.lower() == "pythonw.exe":
            python = python.with_name("python.exe")
        proc.start(str(python), ["-m", "jarvis.cloud_player"])
        if self.process is proc:
            proc.write(pcm)
            proc.closeWriteChannel()
            self.timer.start()

    def stop(self):
        self.timer.stop()
        proc, self.process = self.process, None
        if proc is not None:
            if proc.state() != QProcess.NotRunning:
                proc.kill()
                proc.waitForFinished(1200)
            proc.deleteLater()

    def timeout(self):
        if self.process is not None:
            self.stop()
            self.finished.emit(False)

    def issue(self, error):
        if self.sender() is self.process:
            self.timeout()

    def done(self, code, status):
        if self.process is not None and self.sender() is self.process:
            self.stop()
            self.finished.emit(code == 0 and status == QProcess.NormalExit)
