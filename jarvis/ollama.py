"""Local Ollama operations. Check the installed model before each inference or load."""
import os
import re
import subprocess
from pathlib import Path
from time import monotonic

from PySide6.QtCore import QTimer
from PySide6.QtNetwork import QNetworkReply

from .chat import inventory, object_from
from .intents import parse_intent
from .local_service import LocalService

PORT = 11434


class Ollama(LocalService):
    title = "Ollama"
    paths = {name: "/api/" + name for name in ("tags", "chat", "generate", "ps")}
    inventory = staticmethod(inventory)
    cpu_only = False

    def __init__(self, parent):
        super().__init__(parent)
        self.start_installed = False
        self.last_launch = float("-inf")
        self.wait_for_server = QTimer(self, singleShot=True, interval=600)
        self.wait_for_server.timeout.connect(lambda: self.request("tags"))

    def cancel(self):
        self.wait_for_server.stop()
        super().cancel()

    def start_server(self):
        for base in ("LOCALAPPDATA", "ProgramFiles"):
            root = os.environ.get(base)
            if not root:
                continue
            folder = Path(root) / "Programs" if base == "LOCALAPPDATA" else Path(root)
            exe = folder / "Ollama" / "ollama.exe"
            if exe.is_file():
                try:
                    subprocess.Popen([str(exe), "serve"], cwd=exe.parent,
                                     env=dict(os.environ, OLLAMA_HOST="127.0.0.1:11434"),
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     creationflags=subprocess.CREATE_NO_WINDOW)
                    return True
                except OSError:
                    return False
        return False

    def finish(self):
        reply = self.sender()
        if (self.start_installed and reply is self.reply and self.endpoint == "tags"
                and reply.error() in (QNetworkReply.ConnectionRefusedError, QNetworkReply.RemoteHostClosedError)):
            now = monotonic()
            if now - self.last_launch > 30 and self.start_server():
                self.last_launch = now
            if now - self.last_launch < 28:
                self.timer.stop()
                self.reply = None
                reply.deleteLater()
                self.wait_for_server.start()
                return
        super().finish()

    @property
    def port(self):
        return PORT

    def dispatch(self, kind):
        if kind == "unload":
            self.request("generate", {"model": self.model, "keep_alive": 0, "stream": False})
            return
        if kind == "warm":
            payload = {"model": self.model, "stream": False, "options": {"num_ctx": 4096}}
        else:
            payload = self.body.copy()
            # Request a direct answer on hybrid Qwen3 models without forcing think=false.
            if re.fullmatch(r"qwen3:(?:0\.6|1\.7|4|8|14|32)b(?:-q[\w.-]+)?", self.model, re.I):
                messages = [m.copy() for m in payload["messages"]]
                messages[0]["content"] += "\n/no_think"
                payload["messages"] = messages
        payload["keep_alive"] = self.keep
        if self.cpu_only:
            payload["options"] = dict(payload["options"], num_gpu=0)
        self.request("generate" if kind == "warm" else "chat", payload)

    def running(self, model):
        self.cancel()
        self.operation, self.model = "running", model
        self.metrics = {}
        self.request("ps")

    def handle_result(self, kind):
        if kind == "intent":
            self.succeed(parse_intent(self.buffer))
            return
        info = object_from(self.buffer)
        if kind == "running":
            entries = info.get("models")
            if not isinstance(entries, list):
                raise ValueError("Missing running models")
            matches = [item for item in entries if isinstance(item, dict)
                       and self.model in (item.get("name"), item.get("model"))]
            if len(matches) == 1:
                self.metrics = {key: matches[0].get(key) for key in ("size", "size_vram")}
        elif info.get("done") is not True or (kind == "unload" and info.get("done_reason") != "unload"):
            raise ValueError("Model operation failed")
        self.succeed()
