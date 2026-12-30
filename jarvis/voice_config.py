"""Shared voice settings. No audio dependencies in the desktop process."""
import json
import re
from dataclasses import dataclass
from pathlib import Path
from .runtime import worker_env
from .memory import data_dir

ASSETS = json.loads(Path(__file__).with_name("voice_assets.json").read_text(encoding="utf-8"))
PYTHON = worker_env("voice") / "Scripts" / "python.exe"
MODELS = data_dir() / "voice-models"
PAUSE_TIMES = (640, 960, 1280)
RECOGNIZERS = ("small", "large-v3-turbo", "medium", "base", "tinyasr")
LISTENING_MODES = (*RECOGNIZERS, "adaptive")
PIPER = {"fa": "fa_IR-amir-medium", "en": "en_US-lessac-medium"}


def installed(group, folder=None):
    folder = folder or MODELS
    if group == "adaptive":
        return installed("tinyasr", folder) and installed("large-v3-turbo", folder)
    files = [(folder / name, entry["bytes"]) for name, entry in ASSETS.items() if entry["group"] == group]
    try:
        return bool(files) and all(p.is_file() and p.stat().st_size == size for p, size in files)
    except OSError:
        return False


def correction_pairs(text):
    result = []
    for line in text.splitlines():
        if not line.strip():
            continue
        left, sep, right = line.partition("=>")
        if not sep or not 0 < len(left.strip()) <= 60 or not 0 < len(right.strip()) <= 60 or len(result) >= 24:
            raise ValueError("Use up to 24 lines like: you tube => YouTube")
        result.append((left.strip(), right.strip()))
    return result


def correct(text, rules):
    text = text.strip(" \n.!?؟،。")
    for left, right in correction_pairs(rules):
        text = re.sub(r"(?<!\w)" + re.escape(left) + r"(?!\w)", lambda m: right, text, flags=re.I)
        if len(text) > 500:
            raise ValueError("Correction exceeds command length")
    return text.strip()


def add_correction(rules, heard, left, right):
    if (not left or not right or left.casefold() == right.casefold() or "=>" in left + right
            or any(c in left + right for c in "\r\n") or protected_speech(heard) or protected_speech(right)
            or not re.search(r"(?<!\w)" + re.escape(left) + r"(?!\w)", heard, re.I)):
        raise ValueError("Invalid voice correction")
    pairs = [(left, right), *((a, b) for a, b in correction_pairs(rules) if a.casefold() != left.casefold())]
    updated = "\n".join(f"{a} => {b}" for a, b in pairs)
    correction_pairs(updated)
    return updated


def quick_action(text, planner, action=None):
    """Allow only exact built-in commands, never a custom alias, routine, URL or search."""
    from .commands import key, strip_request, open_name, greeting
    request = strip_request(text, planner.memory.settings())
    if key(request) in planner.memory.shortcuts() or key(request) in planner.memory.routines():
        return False
    action = action or planner.plan(text)
    if action.kind == "status" or (action.kind == "info" and greeting(request, planner.memory.settings())):
        return True
    target = key(open_name(request))
    if target in planner.memory.shortcuts():
        return False
    if target in ("youtube", "یوتیوب", "یو تیوب", "یوتوب"):
        return action.kind == "web" and action.target == "https://www.youtube.com/"
    from .windows import WIN
    from pathlib import PureWindowsPath
    if target in ("calculator", "ماشین حساب", "ماشینحساب"):
        exe, appid = "calc.exe", "microsoft.windowscalculator_8wekyb3d8bbwe!app"
    elif target in ("notepad", "نوت پد", "نوتپد"):
        exe, appid = "notepad.exe", "microsoft.windowsnotepad_8wekyb3d8bbwe!app"
    else:
        return False
    # A Start menu shortcut may share the same display name as a Windows app.
    return ((action.kind == "exe" and PureWindowsPath(action.target) == PureWindowsPath(WIN, "System32", exe))
            or (action.kind == "store" and action.target.casefold() == appid))


@dataclass(frozen=True)
class Decision:
    text: str
    action: object
    route: str


WAKE_PREFIX = r"^(?:(?:هی[\s،,]+)?جارویس|(?:(?:hey|wake up)[\s،,]+)?jarvis)(?:[\s،,]+|$)"
YOUTUBE_SPELLINGS = ("یوتیو", "یوتیوپ", "یو تیوپ")


def spoken_open_name(request):
    from .commands import YT
    match = re.fullmatch(
        rf"(?:برنامه(?: ی)?\s+)?({YT}|{'|'.join(YOUTUBE_SPELLINGS)}|ماشین حساب|نوت پد|کروم)(?:و|\s+(?:رو|را))?"
        r"\s+(?:(?:برام|برای من|لطفا)\s+)?باز (?:بکن|کن|کنی|کنید)", request, re.I)
    return match[1] if match else ""


def colloquial_command(raw):
    """Normalize common transcription variants only within whole commands."""
    from .commands import YT
    raw = re.sub(r"^(next|previous) trek([.!]?)$", r"\1 track\2", raw, flags=re.I)
    # Here «بعد» names the next track; elsewhere it can join two commands.
    raw = re.sub(r"^((?:برو (?:به |روی )?)?(?:آهنگ|موزیک|ترک)) بعد([.!]?)$", r"\1 بعدی\2", raw)
    # Some decoders insert a comma before the object marker of an otherwise
    # complete request. Do not remove punctuation between separate actions.
    raw = re.sub(rf"^({YT})\s*[،,]\s*(ر[وا] باز کن)([.!]?)$", r"\1 \2\3", raw, flags=re.I)
    raw = re.sub(rf"^({YT})و (باز کن)([.!]?)$", r"\1 رو \2\3", raw, flags=re.I)
    raw = re.sub(rf"^({YT})(ر[وا]) (باز کن)([.!]?)$", r"\1 \2 \3\4", raw, flags=re.I)
    return re.sub(r"^(با هنگ|آ هنگ|و هنگ|اهنگ) (ر[وا] عوض کن)([.!]?)$", r"آهنگ \2\3",
                  re.sub(rf"^({YT}) و (باز کن)([.!]?)$", r"\1 رو \2\3", raw, flags=re.I))


def protected_speech(raw):
    from .commands import TRANSLATE, desk_command, key
    raw = raw.strip().translate(TRANSLATE).replace("\u200c", " ")
    unsafe = r"""[«»"'“”؟?؛;:\n]|(?:^|\s)(?:نه|نکن\w*|نمی\s*خوا\w*|گفتم|نگفتم|و|بعد|سپس|and|then|don't|not|never)(?=\s|[.!?,،؟]|$)"""
    question_text = re.sub(WAKE_PREFIX, "", raw, count=1, flags=re.I)
    question = (raw.endswith(("?", "؟")) or re.search(
        r"^(?:چرا|چطور|چگونه|آیا|چه|کی|کجا|how|why|what|when|who|where)\s", question_text, re.I))
    if question:
        return "question"
    if desk_command(key(question_text)):
        return ""
    return "repeat" if re.search(unsafe, raw, re.I) else ""


def speech_decision(raw, planner, rules="", official=True, grants=()):
    """Only a complete imperative can authorize a launch. Preserve questions verbatim."""
    from .commands import key, strip_request, search_request, Action, YT, SERVICES
    from .windows import chrome_path, service_chrome_app, WIN
    from pathlib import Path, PureWindowsPath
    raw = raw.strip()
    # The wake prefix is optional in transcripts and must not obscure an exact colloquial form.
    without_wake = re.sub(WAKE_PREFIX, "", raw, count=1, flags=re.I)
    normalized = colloquial_command(without_wake)
    if normalized != without_wake:
        raw = normalized
    protected = protected_speech(raw)
    if protected:
        return Decision(raw, None, protected)
    text = correct(raw, rules).replace("\u200c", " ")
    if protected_speech(text):
        return Decision(text, None, "repeat")
    text = re.sub(WAKE_PREFIX, "", key(text), count=1)
    text = re.sub(r"\s+باز\s+بکن[.!]*$", " باز کن", text)
    if not text or len(raw) > 500:
        return Decision(text, None, "repeat")
    prefs = planner.memory.settings()
    request = strip_request(text, prefs)
    # Handle conversational object markers only on this complete spoken imperative.
    # Exact shortcuts, apps and routines keep their normal precedence.
    if (key(request) not in planner.memory.shortcuts() and key(request) not in planner.apps
            and key(request) not in planner.memory.routines()):
        name = spoken_open_name(request)
        if name:
            if (name in YOUTUBE_SPELLINGS and name not in planner.apps
                    and name not in planner.memory.shortcuts() and name not in planner.memory.routines()):
                name = "یوتیوب"
            text = request = name + " رو باز کن"
    name = key(planner.open_target(request))
    explicit = name != key(request)
    action = planner.plan(text, youtube_web=official and explicit)
    if action.kind in ("info", "status") and quick_action(text, planner, action):
        return Decision(text, action, "allowed")
    if action.kind in ("up", "down", "mute", "inbox", "reminder", "briefing", "live_camera") or (action.kind == "info" and key(request) in ("help", "راهنما")):
        return Decision(text, action, "allowed")
    if action.kind == "proxy":
        from .proxy_control import proxy_mode
        shortcut = planner.memory.shortcuts().get(key(request))
        phrase = shortcut[1] if shortcut and shortcut[0] == "command" else request
        if prefs["controls"] == "yes" and proxy_mode(phrase) == action.target:
            return Decision(text, action, "allowed")
        return Decision(text, action, "confirm")
    if action.kind == "media":
        from .media_commands import transport
        media = transport(request)
        custom = planner.memory.shortcuts().get(key(request))
        if custom and custom[0] == "command":
            return Decision(text, action, "allowed")
        if media and ":".join(media) == action.target:
            return Decision(text, action, "allowed")
    if action.kind == "youtube_play":
        return Decision(text, action, "allowed")
    if action.kind == "search" and action == search_request(request, prefs["engine"]):
        return Decision(text, action, "allowed")
    if (action.kind == "web" and name in ("تب جدید", "یه تب جدید", "یک تب جدید", "new tab")
            and key(request) not in planner.memory.shortcuts() and key(request) not in planner.apps):
        return Decision(text, action, "allowed")
    if (not explicit or key(request) in planner.memory.shortcuts() or key(request) in planner.memory.routines()
            or key(request) in planner.apps or name in planner.memory.routines()):
        return Decision(text, action, "review" if action.kind not in ("unknown", "suggest") else "repeat")
    if official and re.fullmatch(YT, name) and action.kind == "web" and action.target == "https://www.youtube.com/":
        return Decision(text, action, "allowed")
    if name not in planner.memory.shortcuts() and not (official and re.fullmatch(YT, name)):
        installed_app = service_chrome_app(action, name)
        if installed_app:
            return Decision(text, installed_app, "allowed")
    if quick_action(text, planner, action):
        return Decision(text, action, "allowed")
    shortcut = planner.memory.shortcuts().get(name)
    if action.kind in ("web", "folder") and shortcut == (action.kind, action.target):
        return Decision(text, action, "allowed")
    if (shortcut == ("exe", action.target) and action.kind == "exe" and key(action.label) == name
            and [name, "shortcut-exe", action.target] in grants):
        return Decision(text, action, "allowed")
    if not shortcut:
        for labels, url, aliases in SERVICES:
            if not url or name not in map(key, (*labels, *aliases.split("|"))):
                continue
            if action.kind == "web" and action.target == url:
                return Decision(text, action, "allowed")
            if action.fallback != url:
                continue
            if re.fullmatch(YT, name):
                # Chrome apps were checked above. Only an identified native app
                # may bypass review for another installation named YouTube.
                if action.kind == "store" or (action.kind == "exe" and Path(action.target).is_absolute()
                                              and Path(action.target).is_file()):
                    return Decision(text, action, "allowed")
            elif action.kind in ("exe", "store", "link"):
                return Decision(text, action, "allowed")
        # Start-menu links may shadow the Windows binaries. Never authorize the link.
        system = {"ماشین حساب": "calc", "ماشینحساب": "calc", "calculator": "calc",
                  "نوت پد": "notepad", "نوتپد": "notepad", "notepad": "notepad"}
        if name in system:
            path = WIN / "System32" / (system[name] + ".exe")
            if path.is_file():
                return Decision(text, Action("exe", name, str(path)), "allowed")
        if name in ("chrome", "google chrome", "کروم", "گوگل کروم"):
            import os
            path = chrome_path()
            standard = {PureWindowsPath(os.environ[k], "Google/Chrome/Application/chrome.exe")
                        for k in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA") if os.environ.get(k)}
            if path and PureWindowsPath(path) in standard:
                return Decision(text, Action("exe", "Google Chrome", str(path)), "allowed")
        if action.kind in ("exe", "store") and name == key(action.label) and [name, action.kind, action.target] in grants:
            return Decision(text, action, "allowed")
    if action.kind in ("exe", "store") and name == key(action.label):
        return Decision(text, action, "confirm")
    return Decision(text, action, "review" if action.kind not in ("unknown", "suggest") else "repeat")


def spoken_answer(text):
    """Read prose only. Keep code and long web addresses out of synthesized speech."""
    prose = re.sub(r"~~~.*?(?:~~~|$)", " ", text, flags=re.S)
    prose = re.sub(r"\x60{3}.*?(?:\x60{3}|$)", " ", prose, flags=re.S)
    prose = re.sub(r"\[([^\]]+)\]\(https?://[^)]+\)", r"\1", prose)
    prose = re.sub(r"https?://\S+|[*#\x60_]+|[\U0001f000-\U0001faff]", " ", prose)
    prose = " ".join(prose.split())
    if len(prose) > 1800:
        prose = prose[:1799].rsplit(" ", 1)[0] + "…"
    return prose
