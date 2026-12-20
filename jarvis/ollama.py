"""Local Ollama operations. Check the installed model before each inference or load."""
import re

from .chat import inventory, object_from
from .intents import parse_intent
from .local_service import LocalService

PORT = 11434


class Ollama(LocalService):
    title = "Ollama"
    paths = {name: "/api/" + name for name in ("tags", "chat", "generate", "ps")}
    inventory = staticmethod(inventory)
    cpu_only = False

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
