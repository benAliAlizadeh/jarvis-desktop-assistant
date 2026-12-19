"""Validated, bounded, single-level routines. No string is passed to a shell."""
from .language import tr
from dataclasses import dataclass
import re

from .commands import Action, key, strip_request

VOLUME = {"up", "down", "mute"}
SENSITIVE = {"close", "shutdown"}
CONTROLS = VOLUME | SENSITIVE
ALLOWED = {"exe", "folder", "web", "store", "link", "search"} | VOLUME


@dataclass(frozen=True)
class Step:
    seconds: int
    action: Action | None
    text: str


def validate_name(text, planner):
    name = key(text)
    if not name or len(name) > 60 or name != key(strip_request(text)):
        raise ValueError(tr("Choose a short name without “Jarvis”.", "نام کوتاه بدون «جارویس» انتخاب کن."))
    if name in planner.memory.shortcuts() or name in planner.apps:
        raise ValueError(tr("A shortcut or app already uses that name.", "این نام قبلاً برای میانبر یا برنامه استفاده شده."))
    if planner.plan(name).kind not in ("routine", "unknown", "suggest"):
        raise ValueError(tr("This is already a command.", "این نام یک فرمان شناخته‌شده است."))
    return name


def compile_steps(lines, planner):
    if not 1 <= len(lines) <= 20:
        raise ValueError(tr("A routine must have 1–20 lines.", "هر روال باید بین ۱ تا ۲۰ سطر داشته باشد."))
    steps = []
    for n, line in enumerate(lines, 1):
        wait = re.fullmatch(r"(?:مکث|wait) (\d{1,2})(?: ثانیه|s)?", key(line))
        if wait:
            seconds = int(wait[1])
            if not 1 <= seconds <= 60:
                raise ValueError(tr(f"Line {n} • Wait must be between 1 and 60 seconds.", f"سطر {n} • مکث باید بین ۱ و ۶۰ ثانیه باشد."))
            steps.append(Step(seconds, None, tr(f"Wait {seconds} seconds", f"مکث {seconds} ثانیه")))
            continue
        action = planner.plan(line)
        if action.kind not in ALLOWED:
            raise ValueError(tr(f"Line {n} • Unsupported or unknown step\n{line[:80]}", f"سطر {n} • فرمان ناشناخته یا غیرمجاز در روال\n{line[:80]}"))
        steps.append(Step(0, action, action.label))
    if not any(step.action for step in steps):
        raise ValueError(tr("Include at least one action.", "حداقل یک دستور اجرایی لازم است."))
    return steps


def preview(steps):
    return "\n".join(f"{i} • {s.text}" + (f"\n{s.action.target}" if s.action and s.action.target else "")
                     for i, s in enumerate(steps, 1))
