"""Local text-only conversation policy. No network, launches or profile access."""
import json
import re

from .personal import chat_prompt

DEFAULT_MODEL = "qwen3:4b-instruct"
KEEP_ALIVE = "30m"
MAX_ANSWER = 6000
MAX_TURNS = 4
MAX_LINE = 65536

PERSIAN = (
    "نام دستیار «جارویس» است. از زبان خودت و به زبان کاربر جواب بده. "
    "در فارسی، روان و صمیمی بنویس. برای سؤال ساده یک یا دو جمله کافی است. "
    "فقط به همان چیزی که کاربر پرسیده پاسخ بده. اگر مطمئن نیستی، بگو. "
    "بدون مقدمه، تکرار سؤال، شکلک یا توضیح روند فکر کردن پاسخ بده. "
    "برنامهٔ جارویس فرمان‌های ویندوز را جداگانه با دکمهٔ «اجرا» پردازش می‌کند. "
    "در این گفت‌وگو فقط متن می‌نویسی و به فایل‌ها، اینترنت یا ابزارها دسترسی نداری. "
    "هرگز ادعا نکن که کاری را روی رایانه انجام داده‌ای."
)
ENGLISH = (
    "You are Jarvis, a local text assistant. Answer in the user's language. "
    "Use natural, conversational English or Iranian Persian. Answer directly in one or two short "
    "sentences unless more detail is requested. Avoid emojis and reasoning traces. Admit uncertainty. "
    "You have no tools, internet or desktop access. Never claim to have performed an action."
)


def local_name(name):
    """Accept conventional local tags only. Reject remote designators including cloud aliases."""
    return (isinstance(name, str) and 0 < len(name) <= 160
            and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_][A-Za-z0-9_.-]*)*"
                             r"(?::[A-Za-z0-9_][A-Za-z0-9_.-]*)?", name) is not None
            and not re.search(r"(?:^|[/:._-])cloud(?:$|[/:._-])", name, re.I))


def is_remote(info):
    return any(info.get(k) for k in ("remote_host", "remote_model", "remote", "cloud"))


def inventory(data):
    if not isinstance(data, dict) or not isinstance(data.get("models"), list):
        raise ValueError("Invalid model inventory")
    result = set()
    for item in data["models"]:
        if not isinstance(item, dict) or is_remote(item):
            continue
        name = item.get("name")
        if local_name(name) and local_name(item.get("model", name)):
            capabilities = item.get("capabilities") or []
            if not capabilities or "completion" in capabilities:
                result.add(name)
    return sorted(result, key=lambda n: (n != DEFAULT_MODEL, n))


def chat_body(model, question, turns, language, *, persona=None):
    """Keep a short, contiguous context of complete turns, never a local command or private note."""
    if not local_name(model) or not question.strip() or len(question) > 2048:
        raise ValueError("Invalid model or message")
    persian = bool(re.search(r"[\u0600-\u06ff]", question)) or language == "fa"
    system = PERSIAN if persian else ENGLISH
    messages = [{"role": "system", "content": chat_prompt(system, persona, persian) if persona else system}]
    pairs = []
    left = 3400 - len(question)
    for user, answer in reversed(turns[-MAX_TURNS:]):
        left -= len(user) + len(answer)
        if left < 0:
            break
        pairs.append((user, answer))
    for user, answer in reversed(pairs):
        messages += [{"role": "user", "content": user}, {"role": "assistant", "content": answer}]
    messages.append({"role": "user", "content": question})
    # Do not force think=false on thinking-only builds. Their thinking field is never rendered.
    budget = 320 if model.startswith("qwen3:4b-instruct") else 3072
    return {"model": model, "messages": messages, "stream": True, "keep_alive": KEEP_ALIVE,
            "options": {"num_ctx": 4096, "num_predict": budget, "temperature": 0.35}}


def object_from(raw):
    obj = json.loads(raw.decode("utf-8"))
    if not isinstance(obj, dict) or obj.get("error") or is_remote(obj):
        raise ValueError("Invalid local reply")
    return obj


class AnswerStream:
    """Incremental NDJSON, including split UTF-8 bytes and in-band think markers."""
    def __init__(self):
        self.buffer = b""
        self.metrics = {}
        self.text = self.pending = ""
        self.thinking = self.done = self.truncated = False

    def visible(self, piece, final):
        self.pending += piece
        output = ""
        while self.pending:
            marker = "</think>" if self.thinking else "<think>"
            i = self.pending.lower().find(marker)
            if i >= 0:
                if not self.thinking:
                    output += self.pending[:i]
                self.pending = self.pending[i + len(marker):]
                self.thinking = not self.thinking
                continue
            # Only retain suffixes that might be the start of a split marker.
            cut = len(self.pending)
            if not final:
                for n in range(1, min(len(marker), cut + 1)):
                    if self.pending[-n:].lower() == marker[:n]:
                        cut -= n
                        break
            if not self.thinking:
                output += self.pending[:cut]
            self.pending = self.pending[cut:]
            break
        return output

    def feed(self, data, final=False):
        self.buffer += data
        lines = self.buffer.split(b"\n")
        self.buffer = b"" if final else lines.pop()
        if len(self.buffer) > MAX_LINE:
            raise ValueError("Overlong line")
        before = len(self.text)
        for line in lines:
            if not line.strip():
                continue
            if self.done or len(line) > MAX_LINE:
                raise ValueError("Invalid stream")
            item = object_from(line)
            msg = item.get("message", {})
            if not isinstance(msg, dict) or msg.get("tool_calls") or msg.get("role", "assistant") != "assistant":
                raise ValueError("Invalid message")
            part = msg.get("content", "")
            if not isinstance(part, str) or type(item.get("done")) is not bool:
                raise ValueError("Invalid content")
            part.encode("utf-8")
            self.done = item["done"]
            if self.done:
                self.metrics = {k: item.get(k) for k in ("eval_count", "eval_duration", "load_duration")}
            self.truncated = item.get("done_reason") == "length"
            self.text += self.visible(part, self.done)
            if len(self.text) > MAX_ANSWER:
                raise ValueError("Reply too long")
        if final and (not self.done or self.thinking or not self.text.strip()):
            raise ValueError("Missing final answer")
        return self.text[before:]
