"""One explicit, text-only request through the user's official Codex app server."""
import json
from pathlib import Path
import shutil

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTemporaryDir, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices

from .language import tr


def executable():
    native = shutil.which("codex.exe")
    if native:
        return native
    shim = shutil.which("codex.cmd")
    if shim:
        # npm's official Windows package installs a native executable alongside the shim.
        package = Path(shim).parent / "node_modules/@openai/codex"
        for pattern in ("node_modules/@openai/codex-win32-*/vendor/*/codex/codex.exe",
                        "vendor/*/codex/codex.exe"):
            for candidate in package.glob(pattern):
                if candidate.is_file():
                    return str(candidate)
    return None


class CodexAccount(QObject):
    finished = Signal(bool, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.process = self.directory = None
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(lambda: self.finish(False, tr("Codex timed out.", "زمان انتظار Codex تمام شد.")))
        self.prompt = self.answer = ""

    def start(self, prompt=None):
        if self.process is not None:
            return
        self.cli = executable()
        if not self.cli:
            self.finished.emit(False, tr("Install the official Codex CLI and reopen Jarvis.",
                                         "ابزار رسمی Codex CLI را نصب کن و جارویس را دوباره باز کن."))
            return
        self.prompt, self.answer = prompt, ""
        self.directory = QTemporaryDir()
        if not self.directory.isValid():
            self.finish(False, tr("Cannot create a temporary folder.", "پوشهٔ موقت ساخته نشد."))
            return
        self.schema = True
        self.launch(["app-server", "generate-json-schema", "--experimental", "--out", self.directory.path()])

    def launch(self, args):
        proc = self.process = QProcess(self)
        proc.setWorkingDirectory(self.directory.path())
        env = QProcessEnvironment.systemEnvironment()
        for name in ("OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL", "OPENAI_API_BASE",
                     "CODEX_ACCESS_TOKEN", "CODEX_CI_API_KEY", "CHATGPT_BASE_URL"):
            env.remove(name)
        proc.setProcessEnvironment(env)
        proc.setStandardErrorFile(QProcess.nullDevice())
        self.pending = bytearray()
        proc.readyReadStandardOutput.connect(lambda: self.read(proc))
        proc.finished.connect(lambda code, _: self.exited(proc, code))
        proc.errorOccurred.connect(lambda _: self.failed(proc))
        self.timer.start(15000 if self.schema else 120000)
        if not self.schema:
            proc.started.connect(lambda: self.send("initialize", {
                "clientInfo": {"name": "jarvis_desktop", "version": "1.0"},
                "capabilities": {"experimentalApi": True}}, 1))
        proc.start(self.cli, args)

    def failed(self, proc):
        if proc is self.process:
            self.finish(False, tr("Codex could not run. Check the CLI installation.",
                                  "Codex اجرا نشد. نصب ابزار خط فرمان را بررسی کن."))

    def exited(self, proc, code):
        if proc is not self.process:
            return
        if self.schema and code == 0:
            schema = Path(self.directory.path()) / "v2/ThreadStartParams.json"
            try:
                fields = json.loads(schema.read_text(encoding="utf-8"))["properties"]
            except (OSError, ValueError, KeyError):
                fields = {}
            if "isolatedDynamicTools" in fields and "environments" in fields:
                proc.deleteLater()
                self.schema = False
                self.launch(["app-server", "--forced-login-method", "chatgpt", "--disable", "hooks",
                             "--disable", "plugins", "--disable", "apps"])
                return
        self.finish(False, tr("Check your Codex CLI version and connection.",
                              "نسخهٔ Codex CLI و اتصال اینترنت را بررسی کن."))

    def send(self, method, params=None, request_id=None):
        message = {"method": method}
        if params is not None:
            message["params"] = params
        if request_id is not None:
            message["id"] = request_id
        self.process.write(json.dumps(message, ensure_ascii=False).encode("utf-8") + b"\n")

    def read(self, proc):
        if proc is not self.process:
            return
        self.pending.extend(bytes(proc.readAllStandardOutput()))
        if len(self.pending) > 2 * 1024 * 1024:
            return self.failed(proc)
        while proc is self.process and b"\n" in self.pending:
            line, _, tail = self.pending.partition(b"\n")
            self.pending = bytearray(tail)
            try:
                self.message(json.loads(line))
            except (KeyError, TypeError, ValueError, AttributeError):
                self.failed(proc)

    def message(self, msg):
        if "error" in msg or ("id" in msg and "method" in msg):
            self.finish(False, tr("Codex declined the request. Check sign-in, access and usage limits.",
                                  "Codex درخواست را نپذیرفت. ورود، دسترسی و سهمیهٔ حسابت را بررسی کن."))
            return
        ident, result = msg.get("id"), msg.get("result", {})
        method, params = msg.get("method"), msg.get("params", {})
        if ident == 1:
            self.send("initialized")
            self.send("account/read", {"refreshToken": False}, 2)
        elif ident == 2:
            if (result.get("account") or {}).get("type") == "chatgpt":
                if self.prompt is None:
                    self.finish(True, tr("ChatGPT account connected.", "حساب ChatGPT متصل است."))
                else:
                    self.send("thread/start", {
                        "ephemeral": True, "isolatedDynamicTools": True, "dynamicTools": [], "environments": [],
                        "modelProvider": "openai", "cwd": self.directory.path(), "approvalPolicy": "never",
                        "sandbox": "read-only", "baseInstructions": "Answer the user's text in their language.",
                        "developerInstructions": "Return a text answer."}, 4)
            elif self.prompt is None:
                self.send("account/login/start", {"type": "chatgpt"}, 3)
            else:
                self.finish(False, tr("Sign in with ChatGPT first.", "اول «ورود با ChatGPT» را بزن."))
        elif ident == 3:
            url = QUrl(result["authUrl"])
            if (url.scheme() != "https" or url.host() not in ("auth.openai.com", "chatgpt.com")
                    or url.userInfo() or not QDesktopServices.openUrl(url)):
                self.finish(False, tr("Could not open official sign-in.", "صفحهٔ رسمی ورود باز نشد."))
            else:
                self.timer.start(300000)
        elif method == "account/login/completed":
            if params.get("success"):
                self.send("account/read", {"refreshToken": False}, 2)
            else:
                self.finish(False, tr("Sign-in did not finish.", "ورود تکمیل نشد."))
        elif ident == 4:
            self.send("turn/start", {"threadId": result["thread"]["id"],
                                     "input": [{"type": "text", "text": self.prompt}]}, 5)
        elif method == "item/completed":
            item = params["item"]
            if item.get("type") == "agentMessage" and item.get("phase") != "commentary":
                self.answer = item.get("text", "")
        elif method == "turn/completed":
            if params["turn"].get("status") == "completed" and self.answer:
                self.finish(True, self.answer)
            else:
                self.finish(False, tr("No answer. Check connectivity and your Codex limit.",
                                      "پاسخی نرسید. اتصال اینترنت و سهمیهٔ Codex را بررسی کن."))

    def cancel(self):
        self.timer.stop()
        proc, self.process = self.process, None
        if proc is not None:
            if proc.state() != QProcess.NotRunning:
                proc.kill()
                proc.waitForFinished(1000)
            proc.deleteLater()
        self.directory = None
        self.prompt = self.answer = ""

    def finish(self, ok, message):
        self.cancel()
        self.finished.emit(ok, message)
