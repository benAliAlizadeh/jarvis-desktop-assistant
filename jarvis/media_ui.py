"""Cancellable, nonblocking media commands for the assistant and wake ring."""
import json
from PySide6.QtCore import QProcess, QProcessEnvironment, QTimer
from . import windows_media
from .language import tr

ERRORS = {
    "missing": ("Play a track in the requested player first.", "اول یک آهنگ در پخش‌کنندهٔ موردنظر پخش کن."),
    "ambiguous": ("Several SoundCloud players are open. Keep one active.", "چند پخش‌کنندهٔ ساندکلود باز است. فقط یکی را فعال نگه دار."),
    "unsupported": ("This player declined the command.", "پخش‌کننده این فرمان را نپذیرفت."),
    "no-title": ("This player did not provide a track title.", "پخش‌کننده نام آهنگ را اعلام نکرد."),
    "error": ("Windows media controls are unavailable.", "دسترسی به کنترل پخش ویندوز امکان‌پذیر نیست."),
}


class MediaControl:
    def cancel_media(self):
        job, self.media_job = self.media_job, None
        if job:
            job.kill()
            job.deleteLater()
            self.sync_state()

    def media_result(self, message, ok, spoken):
        origin = self.voice_turn
        self.voice_turn = origin or spoken
        try:
            self.say(message, error=not ok)
            if not ok and spoken:
                self.voice_reply(message, from_voice=True)
        finally:
            self.voice_turn = origin
        self.maybe_resume()

    def start_media(self, action, spoken=False):
        target, operation = action.target.split(":")
        args = windows_media.arguments(target, operation)
        if self.demo:
            self.say(action.label)
            return
        if self.media_job:
            return
        job = self.media_job = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        env.insert("JARVIS_MEDIA_TARGET", target)
        env.insert("JARVIS_MEDIA_OP", operation)
        job.setProcessEnvironment(env)
        timer = QTimer(job, singleShot=True, interval=12000)

        def finish(*_, failed=False):
            if self.media_job is not job:
                return
            self.media_job = None
            timer.stop()
            data = {}
            if not failed:
                try:
                    data = json.loads(bytes(job.readAllStandardOutput()).decode("utf-8-sig"))
                except (ValueError, UnicodeError):
                    pass
            elif job.state() != QProcess.NotRunning:
                job.kill()
            job.deleteLater()
            code = data.get("code")
            ok = code == "ok"
            title = str(data.get("title", ""))[:180]
            message = (title or action.label) if ok else tr(*ERRORS.get(code, ERRORS["error"]))
            self.media_result(message, ok, spoken)

        job.finished.connect(finish)
        job.errorOccurred.connect(lambda _: finish(failed=True))
        timer.timeout.connect(lambda: finish(failed=True))
        timer.start()
        self.sync_state()
        job.start(str(windows_media.POWERSHELL), args)
