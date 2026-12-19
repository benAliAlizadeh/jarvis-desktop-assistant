"""Local wall-clock reminder planning. No OS jobs or action execution."""
from datetime import datetime, timedelta
from dataclasses import dataclass
import re

from .language import tr


@dataclass(frozen=True)
class Draft:
    text: str
    when: datetime | None
    repeat: str = "once"
    ambiguous: bool = False
    tomorrow: bool = False


def stamp(when):
    return when.isoformat(timespec="seconds")


def next_occurrence(due, repeat, now):
    if repeat == "once":
        return None
    period = timedelta(days={"daily": 1, "weekly": 7}[repeat])
    return due + period * (max(0, (now - due) // period) + 1)


def local_time(now, hour, minute, tomorrow=False):
    when = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return when + timedelta(days=int(tomorrow or when <= now))


def reminder_text(text):
    return bool(re.match(r"^(?:remind me\b|(?:امروز |فردا |هر روز |هر هفته )?(?:ساعت .*|.*دیگه )?یادم (?:بنداز|بینداز)|یادآوری(?: |$))",
                         text, re.I) or re.search(r"یادم (?:بنداز|بینداز)", text))


def parse(text, now=None):
    """Accept conservative time expressions. The user reviews every draft."""
    now = now or datetime.now()
    text = text.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))
    text = re.sub(r"^remind me\b|یادم (?:بنداز|بینداز)|^یادآوری", " ", text, count=1, flags=re.I)
    text = " ".join(text.split()).strip(" ،,")
    # Move common trailing English time phrases to the front.
    trailing = re.fullmatch(r"to (.+?) ((?:(?:tomorrow|daily|weekly) )?(?:at \d{1,2}(?::\d{2})?(?:\s*(?:am|pm))?(?: tomorrow)?|in \d+ (?:minutes?|hours?)))", text, re.I)
    if trailing:
        text = f"{trailing[2]} to {trailing[1]}"
    text = re.sub(r"^(at \d{1,2}(?::\d{2})?(?:\s*(?:am|pm))?) tomorrow\b", r"tomorrow \1", text, flags=re.I)
    relative = re.fullmatch(r"(?:in |تا )?(\d{1,5})\s*(minutes?|mins?|hours?|دقیقه|ساعت)(?: دیگه| دیگر)?(?:[،, ]+(.*))?", text, re.I)
    if relative:
        amount, unit, title = relative.groups()
        amount = int(amount)
        if amount < 1:
            raise ValueError(tr("Enter a positive delay.", "مدت باید مثبت باشد."))
        minutes = amount * (60 if unit.casefold().startswith(("h", "ساعت")) else 1)
        return Draft(clean_title(title), (now + timedelta(minutes=minutes)).replace(microsecond=0))
    repeat = "once"
    for pattern, code in ((r"(?:every day|daily|هر روز|هرروز)", "daily"),
                          (r"(?:every week|weekly|هر هفته)", "weekly")):
        if re.search(rf"^{pattern}\s+|\s+{pattern}$", text, re.I):
            repeat = code
            text = re.sub(rf"^{pattern}\s+|\s+{pattern}$", "", text, flags=re.I)
    tomorrow = bool(re.match(r"^(tomorrow|فردا)\s+", text, re.I))
    text = re.sub(r"^(tomorrow|فردا|امروز)\s+", "", text, flags=re.I)
    clock = re.fullmatch(r"(?:at |ساعت )?(\d{1,2})(?::(\d{2}))?\s*(am\b|pm\b|صبح|ظهر|عصر|شب|بعد از ظهر)?(?:[،, ]+(.*))?", text, re.I)
    if not clock:
        return Draft(clean_title(text), None, repeat, tomorrow=tomorrow)
    h, m, suffix, title = clock.groups()
    hour, minute = int(h), int(m or 0)
    if hour > 23 or minute > 59 or (suffix and not 1 <= hour <= 12):
        raise ValueError(tr("Invalid time. Use 00:00–23:59.", "زمان نامعتبر است. از ۰۰:۰۰ تا ۲۳:۵۹ استفاده کن."))
    ambiguous = not suffix and m is None and 1 <= hour <= 12
    if suffix:
        hour = hour % 12 + (12 if suffix.casefold() in ("pm", "عصر", "شب", "ظهر", "بعد از ظهر") else 0)
    return Draft(clean_title(title), local_time(now, hour, minute, tomorrow), repeat, ambiguous, tomorrow)


def clean_title(text):
    return re.sub(r"^(?:to|که)\s+", "", (text or "").strip(), flags=re.I)
