"""LM Studio v1 inventory and unload, plus stateless chat completions on loopback."""
from collections import Counter
import re

from .chat import AnswerStream, MAX_ANSWER, MAX_LINE, is_remote, local_name, object_from
from .intents import intent_value
from .language import tr
from .local_service import LocalService

PORT = 1234


def local_entry(item):
    return (isinstance(item, dict) and not is_remote(item)
            and not any(item.get(k) for k in ("is_remote", "remote_device", "lm_link", "linked_device"))
            and item.get("source") not in ("cloud", "remote", "lm_link"))


def studio_models(data):
    """Map unique, installed language model keys to their active instances."""
    items = data.get("models")
    if not isinstance(items, list):
        raise ValueError("Invalid inventory")
    counts = Counter(item.get("key") for item in items if isinstance(item, dict) and local_name(item.get("key")))
    result = {}
    for item in items:
        if not local_entry(item) or item.get("type") != "llm":
            continue
        key = item.get("key")
        instances = item.get("loaded_instances")
        if (not local_name(key) or counts[key] != 1 or item.get("format") not in ("gguf", "mlx")
                or not isinstance(instances, list) or not all(local_entry(i) for i in instances)):
            continue
        ids = [i.get("id") for i in instances]
        if all(local_name(i) for i in ids):
            result[key] = ids
    return result


def completion(body, keep, model):
    payload = {"model": model, "messages": body["messages"], "stream": body["stream"],
               "temperature": body["options"]["temperature"], "max_tokens": body["options"]["num_predict"],
               "ttl": {"5m": 300, "15m": 900, "30m": 1800, "60m": 3600}[keep]}
    if "format" in body:
        payload["response_format"] = {"type": "json_schema", "json_schema": {
            "name": "jarvis_intent", "strict": True, "schema": body["format"]}}
    return payload


def choice_from(item):
    choices = item.get("choices")
    if (not isinstance(choices, list) or len(choices) != 1 or not local_entry(choices[0])
            or choices[0].get("index", 0) != 0 or item.get("tool_calls")):
        raise ValueError("Invalid choice")
    return choices[0]


def content(message):
    if (not local_entry(message) or message.get("role", "assistant") != "assistant" or message.get("tool_calls")
            or message.get("function_call") or message.get("refusal")):
        raise ValueError("Invalid message")
    value = message.get("content")
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValueError("Invalid text")
    value.encode("utf-8")
    return value


class StudioStream(AnswerStream):
    """Consume SSE data lines without exposing reasoning fields or unfinished answers."""
    def __init__(self):
        super().__init__()
        self.finished = False

    def feed(self, data, final=False):
        lines = (self.buffer + data).split(b"\n")
        self.buffer = b"" if final else lines.pop()
        if len(self.buffer) > MAX_LINE:
            raise ValueError("Overlong SSE line")
        before = len(self.text)
        for raw in lines:
            line = raw.strip()
            if len(raw) > MAX_LINE:
                raise ValueError("Overlong SSE line")
            if not line or line.startswith(b":"):
                continue
            if self.done or not line.startswith(b"data:"):
                raise ValueError("Invalid SSE")
            event = line[5:].strip()
            if event == b"[DONE]":
                if not self.finished:
                    raise ValueError("Stream ended without a finish reason")
                self.done = True
                continue
            item = object_from(event)
            if self.finished and item.get("choices") == [] and isinstance(item.get("usage"), dict):
                continue
            if self.finished:
                raise ValueError("Unexpected additional answer")
            choice = choice_from(item)
            reason = choice.get("finish_reason")
            if reason not in (None, "stop", "length"):
                raise ValueError("Unsupported finish reason")
            self.finished = reason is not None
            self.truncated = reason == "length"
            self.text += self.visible(content(choice.get("delta", {})), self.finished)
            if len(self.text) > MAX_ANSWER:
                raise ValueError("Reply too long")
        if final and (not self.done or self.thinking or not self.text.strip()):
            raise ValueError("Missing final answer")
        return self.text[before:]


class Studio(LocalService):
    title = "LM Studio"
    paths = {"tags": "/api/v1/models", "chat": "/v1/chat/completions", "unload": "/api/v1/models/unload"}
    stream_type = StudioStream
    token = ""

    @property
    def port(self):
        return PORT

    def set_token(self, value):
        if not re.fullmatch(r"[!-~]{0,2048}", value):
            raise ValueError("Invalid token")
        self.cancel()
        self.token = value

    def configure_request(self, request):
        if self.token:
            request.setRawHeader(b"Authorization", ("Bearer " + self.token).encode("ascii"))

    def http_error(self, status):
        if status in (401, 403):
            return tr("Check the LM Studio session token and its permissions.",
                      "توکن این نشست و مجوزهای آن در LM Studio را بررسی کن.")
        return super().http_error(status)

    def inventory(self, data):
        self.instances = studio_models(data)
        return sorted(self.instances)

    def dispatch(self, kind):
        active = self.instances[self.model]
        if kind == "warm":
            # No duplicate loads. The first prompt can use LM Studio's just-in-time loader.
            self.succeed()
            return
        if len(active) > 1 or (active and any(active[0] in ids or active[0] == key
                                               for key, ids in self.instances.items() if key != self.model)):
            self.error(tr("Multiple instances. Select one in LM Studio and refresh.",
                          "چند نمونه فعال است. یک نمونه را در LM Studio نگه دار و فهرست را تازه کن."))
            return
        if kind == "unload":
            if not active:
                self.succeed()
                return
            self.instance = active[0]
            self.request("unload", {"instance_id": self.instance})
        else:
            self.request("chat", completion(self.body, self.keep, active[0] if active else self.model))

    def handle_result(self, kind):
        result = object_from(self.buffer)
        if kind == "intent":
            choice = choice_from(result)
            message = choice.get("message")
            if (choice.get("finish_reason") != "stop" or not isinstance(message, dict)
                    or message.get("role") != "assistant"):
                raise ValueError("Incomplete intent")
            self.succeed(intent_value(content(message)))
        elif result.get("instance_id") != self.instance:
            raise ValueError("Unexpected unload response")
        else:
            self.succeed()
