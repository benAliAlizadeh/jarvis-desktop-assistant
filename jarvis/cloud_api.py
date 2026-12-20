"""Build self-contained requests from explicit text only. No network or desktop access."""
from dataclasses import dataclass
import json
import re
from urllib.parse import urlsplit

from .language import tr

SERVICES = {
    "openai": ("OpenAI API", "https://api.openai.com/v1/responses"),
    "claude": ("Anthropic Claude", "https://api.anthropic.com/v1/messages"),
    "gemini": ("Google Gemini", "https://generativelanguage.googleapis.com/v1beta/models/"),
    "deepseek": ("DeepSeek", "https://api.deepseek.com/chat/completions"),
    "grok": ("xAI Grok", "https://api.grok.com/v1/chat/completions"),
    "groq": ("Groq", "https://api.groq.com/openai/v1/chat/completions"),
    "mistral": ("Mistral", "https://api.mistral.ai/v1/chat/completions"),
    "router": ("OpenRouter", "https://openrouter.ai/api/v1/chat/completions"),
    "custom": ("Custom HTTPS", ""),
    "eleven": ("ElevenLabs", "https://api.elevenlabs.io/v1/text-to-speech/"),
}
TASKS = {
    "ask": ("Question", "پرسش", "Answer directly in the language of the user."),
    "summary": ("Summary", "خلاصه‌سازی", "Summarize the supplied text in its original language."),
    "rewrite": ("Rewrite", "بازنویسی", "Rewrite the supplied text clearly, preserving meaning and language."),
    "fa": ("Translate to Persian", "ترجمه به فارسی", "Translate the supplied text into natural Persian."),
    "en": ("Translate to English", "ترجمه به انگلیسی", "Translate the supplied text into natural English."),
    "speech": ("Read aloud", "خواندن متن", ""),
}
OUTPUT = 512
MAX_AUDIO = 6 * 1024 * 1024
MAX_JSON = 1024 * 1024


class Blocked(Exception):
    """Only messages authored by Jarvis may be shown to the user."""


def validate_endpoint(url):
    bad = Blocked(tr("Use a full HTTPS endpoint ending in /chat/completions.",
                     "نشانی کامل HTTPS با پایان /chat/completions را وارد کن."))
    if (not isinstance(url, str) or len(url) > 320 or not url.isascii() or
            not re.fullmatch(r"https://[A-Za-z0-9.-]+(?::[1-9][0-9]{0,4})?(?:/[A-Za-z0-9_~-][A-Za-z0-9._~-]*)*/chat/completions", url)):
        raise bad
    try:
        parts = urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError:
        raise bad from None
    if (not host or len(host) > 253 or not re.fullmatch(r"[a-z]{2,63}", host.split(".")[-1])
            or "." not in host or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part)
                                      for part in host.split("."))
            or host.split(".")[-1] in ("local", "internal", "localhost", "lan", "onion")
            or any(host == h or host.endswith("." + h) for h in ("openai.com", "chatgpt.com", "codex.com"))
            or re.search("chatgpt|codex", url, re.I)):
        raise bad
    return "https://" + host + (f":{port}" if port and port != 443 else "") + parts.path


def validate_key(secret):
    if (not isinstance(secret, str) or not re.fullmatch(r"[!-~]{8,2048}", secret)
            or secret.startswith(("eyJ", "sess-", "Bearer ")) or ";" in secret):
        raise Blocked(tr("Enter a dedicated API key. Session tokens and cookies are unsupported.",
                         "کلید مستقل API وارد کن. توکن نشست و کوکی پشتیبانی نمی‌شوند."))
    return secret


@dataclass(frozen=True)
class Profile:
    service: str
    model: str
    endpoint: str = ""
    voice: str = ""

    def __post_init__(self):
        if (self.service not in SERVICES or not isinstance(self.model, str) or len(self.model) > 150
                or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*(?:/[a-zA-Z0-9][a-zA-Z0-9._-]*)?", self.model)
                or re.search(r"codex|chatgpt", self.model, re.I)
                or (self.service == "gemini" and "/" in self.model)
                or (self.service == "router" and ("/" not in self.model or self.model.startswith("openrouter/")))):
            raise Blocked(tr("Enter a specific API model ID.", "شناسهٔ دقیق مدل API را وارد کن."))
        if self.service == "custom":
            object.__setattr__(self, "endpoint", validate_endpoint(self.endpoint))
        elif self.endpoint:
            raise Blocked(tr("Unexpected endpoint.", "نشانی سرویس معتبر نیست."))
        if self.service == "eleven":
            if not re.fullmatch(r"[A-Za-z0-9_-]{4,100}", self.voice):
                raise Blocked(tr("Enter the ElevenLabs voice ID.", "شناسهٔ صدای ElevenLabs را وارد کن."))
        elif self.voice:
            raise Blocked(tr("Unexpected voice ID.", "شناسهٔ صدا معتبر نیست."))

    @property
    def url(self):
        base = SERVICES[self.service][1]
        if self.service == "gemini":
            return base + self.model + ":generateContent"
        if self.service == "eleven":
            return base + self.voice + "?output_format=pcm_24000"
        return self.endpoint or base

    @property
    def account(self):
        # WinCred target names are case-insensitive. Hex preserves path case.
        return self.service if not self.endpoint else "custom-" + self.endpoint.encode("ascii").hex()

    @property
    def title(self):
        return "  ·  ".join(x for x in (SERVICES[self.service][0], self.model, self.voice, self.endpoint) if x)


def headers(service, secret):
    key = validate_key(secret).encode("ascii")
    if service == "claude":
        return {b"x-api-key": key, b"anthropic-version": b"2023-06-01"}
    if service == "gemini":
        return {b"x-goog-api-key": key}
    if service == "eleven":
        return {b"xi-api-key": key}
    if service not in SERVICES:
        raise Blocked(tr("Unknown service.", "سرویس ناشناخته است."))
    return {b"Authorization": b"Bearer " + key}


def payload(profile, task, text):
    service, model = profile.service, profile.model
    if task not in TASKS or (task == "speech") != (service == "eleven"):
        raise Blocked(tr("Choose a matching task and model.", "نوع کار و مدل سازگار را انتخاب کن."))
    limit = 600 if task == "speech" else 4000
    if not text.strip() or len(text) > limit or "\0" in text:
        raise Blocked(tr(f"Enter 1–{limit} characters.", f"متن بین ۱ تا {limit} نویسه وارد کن."))
    system = TASKS[task][2]
    user = {"role": "user", "content": text}
    if service == "eleven":
        body = {"text": text, "model_id": model}
    elif service == "openai":
        body = {"model": model, "instructions": system, "input": text, "max_output_tokens": OUTPUT, "store": False}
    elif service == "claude":
        body = {"model": model, "system": system, "messages": [user], "max_tokens": OUTPUT}
    elif service == "gemini":
        body = {"systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": text}]}],
                "generationConfig": {"maxOutputTokens": OUTPUT, "candidateCount": 1}}
    else:
        body = {"model": model, "messages": [{"role": "system", "content": system}, user], "stream": False}
        body["max_completion_tokens" if service in ("groq", "grok") else "max_tokens"] = OUTPUT
        if service == "router":
            body["provider"] = {"allow_fallbacks": False, "require_parameters": True}
    return json.dumps(body, ensure_ascii=False, indent=2).encode("utf-8")


def response_text(service, raw):
    """Accept final prose only, never tools, partial responses or reasoning fields."""
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict) or data.get("error") or data.get("tool_calls"):
        raise ValueError
    parts = []
    if service == "openai":
        if data.get("status") != "completed":
            raise ValueError
        for message in data["output"]:
            if message["type"] == "reasoning":
                continue
            if message["type"] != "message" or message.get("role") != "assistant":
                raise ValueError
            for obj in message["content"]:
                if obj["type"] != "output_text":
                    raise ValueError
                parts.append(obj["text"])
    elif service == "claude":
        if data.get("role") != "assistant" or data.get("stop_reason") not in ("end_turn", "stop_sequence"):
            raise ValueError
        for obj in data["content"]:
            if obj["type"] in ("thinking", "redacted_thinking"):
                continue
            if obj["type"] != "text":
                raise ValueError
            parts.append(obj["text"])
    elif service == "gemini":
        candidate, = data["candidates"]
        if candidate.get("finishReason") != "STOP" or candidate["content"].get("role") != "model":
            raise ValueError
        for obj in candidate["content"]["parts"]:
            if "text" not in obj or obj.get("functionCall"):
                raise ValueError
            if not obj.get("thought"):
                parts.append(obj["text"])
    elif service in ("deepseek", "grok", "groq", "mistral", "router", "custom"):
        choice, = data["choices"]
        msg = choice["message"]
        if (choice.get("finish_reason") != "stop" or msg.get("role") != "assistant"
                or msg.get("tool_calls") or msg.get("function_call") or msg.get("refusal")):
            raise ValueError
        parts.append(msg["content"])
    answer = "\n".join(parts).strip()
    if not answer or len(answer) > 16000 or re.search(r"</?think>", answer, re.I):
        raise ValueError
    answer.encode("utf-8")
    return answer
