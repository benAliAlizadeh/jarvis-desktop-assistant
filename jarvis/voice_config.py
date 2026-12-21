"""Shared voice settings. No audio dependencies in the desktop process."""
import json
import re
from pathlib import Path
from .runtime import worker_env
from .memory import data_dir

ASSETS = json.loads(Path(__file__).with_name("voice_assets.json").read_text(encoding="utf-8"))
PYTHON = worker_env("voice") / "Scripts" / "python.exe"
MODELS = data_dir() / "voice-models"
PIPER = {"fa": "fa_IR-amir-medium", "en": "en_US-lessac-medium"}


def installed(group, folder=None):
    folder = folder or MODELS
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


def quick_action(text, planner):
    """Allow only exact built-in commands, never a custom alias, routine, URL or search."""
    from .commands import key, strip_request, open_name, greeting
    request = strip_request(text, planner.memory.settings())
    if key(request) in planner.memory.shortcuts() or key(request) in planner.memory.routines():
        return False
    action = planner.plan(text)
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
