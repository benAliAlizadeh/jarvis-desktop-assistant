"""Whole-utterance grammar shared by typed and spoken media commands."""
import re

from .language import tr

SOUNDCLOUD = r"(?:sound\s?cloud|(?:ساوند|ساند|سان)\s?کل(?:ا?و|ا)د)"
PLAYER = r"(?:موسیقی|موزیک|آهنگ|پخش)"
TRANSPORT = {
    "pause": (r"pause(?: (?:the )?(?:music|track|song|playback))?",
              rf"(?:{PLAYER}(?: رو| را)? )?(?:مکث کن|متوقف کن|پاز کن|pause کن|نگه دار)"),
    "play": (r"(?:play|resume)(?: (?:the )?(?:music|track|song|playback))?",
             rf"(?:{PLAYER}(?: رو| را)? )?(?:پخش کن|پلی کن|play کن|ادامه بده|شروع کن)"),
    "next": (r"(?:next|skip)(?: (?:the )?(?:song|track|music|موزیک|آهنگ))?",
             r"(?:skip to|go to|play) (?:the )?next (?:song|track)",
             r"نکست(?: (?:موزیک|میوزیک|آهنگ|ترک|music))?",
             r"(?:برو (?:به |روی )?)?(?:آهنگ|موزیک|ترک) بعدی(?: (?:رو |را )?(?:برام )?(?:بذار|پخش کن|پلی کن))?",
             r"(?:آهنگ|موزیک)(?: رو| را)? عوض کن"),
    "previous": (r"(?:previous|last)(?: (?:the )?(?:song|track|music|موزیک|آهنگ))?|go back one track",
                 r"(?:go back to|play) (?:the )?previous (?:song|track)",
                 r"(?:برگرد (?:به |روی )?)?(?:آهنگ|موزیک|ترک) قبلی(?: (?:رو |را )?(?:برام )?(?:بذار|پخش کن|پلی کن))?"),
    "title": (r"now playing|current (?:song|track)", r"(?:اسم|نام) (?:آهنگ|موزیک) (?:فعلی|در حال پخش)"),
}
LABELS = {
    "pause": ("Pause", "مکث"), "play": ("Resume playback", "ادامهٔ پخش"),
    "next": ("Next track", "آهنگ بعدی"), "previous": ("Previous track", "آهنگ قبلی"),
    "title": ("Current track", "نام آهنگ فعلی"),
}


def transport(text):
    text = text.casefold().strip(" .!")
    target = "active"
    for pattern in (rf"(.+?) (?:(?:on|in|توی?|در) )?{SOUNDCLOUD}", rf"{SOUNDCLOUD}(?: رو| را)? (.+)",
                    rf"(?:توی?|در) {SOUNDCLOUD} (.+)"):
        match = re.fullmatch(pattern, text)
        if match:
            target, text = "soundcloud", match[1]
            break
    for operation, patterns in TRANSPORT.items():
        if any(re.fullmatch(pattern, text) for pattern in patterns):
            return target, operation
    return None


def media_label(target, operation):
    return tr(*LABELS[operation]) + (" • SoundCloud" if target == "soundcloud" else "")
