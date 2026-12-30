"""Cancellable, nonblocking media commands for the assistant and wake ring."""
import json
from PySide6.QtCore import QProcess, QProcessEnvironment, Qt, QTimer
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import QLineEdit
from . import cloud_keys, proxy_control, windows_media
from .cloud_api import Blocked
from .commands import Action, search
from .video_search import first_video, video_request
from .widgets import button, label, line, row
from .language import tr

ERRORS = {
    "proxy-window": ("Open the v2rayN main window, then repeat the command.", "پنجرهٔ اصلی v2rayN را باز کن، سپس فرمان را تکرار کن."),
    "proxy-unsupported": ("Could not select the requested proxy mode in v2rayN.", "انتخاب حالت پروکسی در v2rayN ممکن نشد."),
    "missing": ("Play a track in the requested player first.", "اول یک آهنگ در پخش‌کنندهٔ موردنظر پخش کن."),
    "ambiguous": ("Several SoundCloud players are open. Keep one active.", "چند پخش‌کنندهٔ ساندکلود باز است. فقط یکی را فعال نگه دار."),
    "choose-player": ("Several players have music. Select one in Windows or name SoundCloud.",
                      "چند پخش‌کننده آهنگ دارند. یکی را در ویندوز انتخاب کن یا در فرمان بگو «ساندکلود»."),
    "unsupported": ("This player declined the command.", "پخش‌کننده این فرمان را نپذیرفت."),
    "no-title": ("This player did not provide a track title.", "پخش‌کننده نام آهنگ را اعلام نکرد."),
    "error": ("Windows media controls are unavailable.", "دسترسی به کنترل پخش ویندوز امکان‌پذیر نیست."),
}


class MediaControl:
    def cancel_media(self):
        job, self.media_job = self.media_job, None
        if job:
            if isinstance(job, QNetworkReply):
                job.abort()
            else:
                job.kill()
            job.deleteLater()
            self.sync_state()

    def music_settings(self):
        page = self.settings_tab(tr("Music", "موسیقی"))
        hint = label(tr(
            "Play a saved YouTube video by its shortcut name. To play new titles directly, add a YouTube Data API v3 key. Without a key, new titles open as search results.",
            "برای پخش مستقیم، لینک ویدیوی دلخواهت را در «میانبرها» با نام آهنگ ذخیره کن. برای عنوان‌های تازه می‌توانی کلید YouTube Data API v3 بدهی. بدون کلید، نتیجه‌های جست‌وجو باز می‌شود."), "tiny")
        hint.setWordWrap(True)
        page.addWidget(hint)
        field = line(tr("YouTube Data API v3 key", "کلید YouTube Data API v3"))
        field.setEchoMode(QLineEdit.Password)
        field.setLayoutDirection(Qt.LeftToRight)
        page.addWidget(field)
        status = label("", "tiny")

        def change(remove):
            try:
                if remove:
                    cloud_keys.forget("youtube-catalogue")
                else:
                    cloud_keys.save("youtube-catalogue", field.text().strip())
                status.setText(tr("Removed", "حذف شد") if remove else tr("Saved in Windows Credential Manager", "در مدیریت اعتبارنامهٔ ویندوز ذخیره شد"))
            except (Blocked, ValueError) as exc:
                status.setText(str(exc))
            finally:
                field.clear()

        page.addLayout(row(button(tr("Save key", "ذخیرهٔ کلید"), lambda: change(False)),
                           button(tr("Remove key", "حذف کلید"), lambda: change(True)), None))
        page.addWidget(status)
        page.addStretch()

    def play_video(self, action, browser, spoken):
        if self.media_job:
            return

        def open_result(url, reason=""):
            dest = Action("web", action.label, url) if url else search(action.target, "youtube")
            try:
                self.dispatch(dest, browser)
            except (ValueError, OSError):
                self.media_result(tr("Could not open the browser.", "مرورگر باز نشد."), False, spoken)
                return
            message = tr("Opened video", "ویدیو باز شد") if url else reason
            self.media_result(message + " • " + action.target, True, spoken)

        if action.fallback:
            open_result(action.fallback)
            return
        try:
            if self.demo:
                raise Blocked()
            secret = cloud_keys.read("youtube-catalogue")
        except Blocked:
            open_result("", tr("Opened search. Save a video shortcut or configure a key in Music.", "جست‌وجو باز شد. برای پخش مستقیم، لینک را در میانبرها یا کلید را در تنظیمات موسیقی ذخیره کن."))
            return
        if not hasattr(self, "video_network"):
            self.video_network = QNetworkAccessManager(self)
        job = self.media_job = self.video_network.get(video_request(action.target, secret))
        job.setReadBufferSize(8193)
        timer = QTimer(job, interval=10000, singleShot=True)
        def finish(*_, lookup_failed=False):
            if self.media_job is not job:
                return
            self.media_job = None
            timer.stop()
            url = ""
            if (not lookup_failed and job.error() == QNetworkReply.NoError and
                    job.attribute(QNetworkRequest.HttpStatusCodeAttribute) == 200):
                url = first_video(bytes(job.read(8193)))
            if job.isRunning():
                job.abort()
            job.deleteLater()
            open_result(url, tr("Could not select a video. Opened search results", "انتخاب ویدیو ممکن نشد. نتیجه‌های جست‌وجو باز شد"))
        job.finished.connect(finish)
        job.readyRead.connect(lambda: finish(lookup_failed=True) if job.bytesAvailable() > 8192 else None)
        timer.timeout.connect(lambda: finish(lookup_failed=True))
        timer.start()
        self.sync_state()

    def media_result(self, message, ok, spoken):
        origin = self.voice_turn
        self.voice_turn = origin or spoken
        try:
            self.say(message, error=not ok)
            if spoken and (not ok or not self.isVisible()):
                self.ring_message(message)
            if not ok and spoken:
                self.voice_reply(message, from_voice=True)
        finally:
            self.voice_turn = origin
        self.maybe_resume()

    def start_device_action(self, action, spoken=False):
        if self.demo:
            self.say(action.label)
            return
        if self.media_job:
            return
        job = self.media_job = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        if action.kind == "proxy":
            args = ["-NoLogo", "-NoProfile", "-NonInteractive", "-Command", proxy_control.SCRIPT]
            env.insert("JARVIS_PROXY_MODE", action.target)
            env.remove("JARVIS_PROXY_INSPECT")
        else:
            target, operation = action.target.split(":")
            args = windows_media.arguments(target, operation)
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
            default_error = "proxy-unsupported" if action.kind == "proxy" else "error"
            message = (title or action.label) if ok else tr(*ERRORS.get(code, ERRORS[default_error]))
            if ok and title and action.kind == "media" and not action.target.endswith(":title"):
                message = action.label + " • " + title
            self.media_result(message, ok, spoken)

        job.finished.connect(finish)
        job.errorOccurred.connect(lambda _: finish(failed=True))
        timer.timeout.connect(lambda: finish(failed=True))
        timer.start()
        self.sync_state()
        job.start(str(windows_media.POWERSHELL), args)
