"""Text in, explicit action out. Planning never starts a process or uses the network."""
from .language import tr
from .personal import welcome, assistant
from .schedule import reminder_text
from .intents import local_intent
from .media_commands import SOUNDCLOUD, transport, media_label
from .live_desk import camera_request
from .video_search import saved_video
from .proxy_control import proxy_label, proxy_mode
import difflib
import re
import unicodedata
from dataclasses import dataclass
from pathlib import PureWindowsPath
from urllib.parse import urlencode, urlsplit

ENGINES = {
    "google": ("Google", "https://www.google.com/search", "q"),
    "bing": ("Bing", "https://www.bing.com/search", "q"),
    "duck": ("DuckDuckGo", "https://duckduckgo.com/", "q"),
    "soundcloud": ("SoundCloud", "https://soundcloud.com/search/sounds", "q"),
    "youtube": ("YouTube", "https://www.youtube.com/results", "search_query"),
}
# Canonical Windows labels in priority order, website, alternative spellings.
SERVICES = (
    (("ChatGPT", "Chat GPT"), "https://chatgpt.com/", "چت جی پی تی|چت جیپیتی|چتجیپیتی|چت جیپی تی|چت جی پی‌تی"),
    (("YouTube", "You Tube"), "https://www.youtube.com/", "یوتیوب|یو تیوب|یوتوب|یو توب"),
    (("Telegram Desktop", "Telegram"), "https://web.telegram.org/", "تلگرام"),
    (("WhatsApp",), "https://web.whatsapp.com/", "واتساپ|واتس اپ"),
    (("SoundCloud", "Sound Cloud"), "https://soundcloud.com/", "ساندکلود|ساند کلود|ساندکلاود|سان کلود|ساوندکلاود"),
    (("Spotify",), "https://open.spotify.com/", "اسپاتیفای|اسپاتی فای"),
    (("Gmail",), "https://mail.google.com/", "جیمیل|جی میل"),
    (("Google",), "https://www.google.com/", "گوگل"),
    (("Digikala",), "https://www.digikala.com/", "دیجی کالا|دیجیکالا"),
    (("Google Chrome", "Chrome"), "", "کروم|گوگل کروم|مرورگر|korom"),
    (("Visual Studio Code", "VS Code"), "", "vscode|وی اس کد"),
    (("Calculator",), "", "ماشین حساب|ماشینحساب"),
    (("Notepad",), "", "نوت پد|نوتپد|دفترچه یادداشت"),
)
TRANSLATE = str.maketrans("يكى", "یکی")


def clean(text):
    s = unicodedata.normalize("NFKC", text).translate(TRANSLATE)
    s = re.sub(r"[\u064b-\u065f\u200b-\u200f\u202a-\u202e\u2066-\u2069ـ]", "", s)
    return " ".join(s.split()).strip(" ،!؟?")


def key(text):
    return clean(text).casefold()


def valid_url(text):
    if any(c.isspace() or ord(c) < 32 or c == "\\" for c in text):
        return False
    try:
        u = urlsplit(text)
        return bool(u.scheme in ("https", "http") and u.hostname and u.username is None
                    and u.port != 0 and '"' not in text)
    except ValueError:
        return False


def check_shortcut(name, kind, target):
    alias = key(name)
    if not alias or len(alias) > 80 or "://" in alias:
        raise ValueError(tr("Enter a short name.", "یک نام کوتاه برای میانبر بنویس."))
    target = target.strip()
    if kind == "web":
        if not valid_url(target):
            raise ValueError(tr("Enter a complete https:// or http:// link.", "لینک کامل با https:// یا http:// وارد کن."))
    elif kind in ("exe", "folder"):
        p = PureWindowsPath(target)
        if not p.is_absolute() or not re.fullmatch(r"[A-Za-z]:", p.drive) or ":" in target[2:]:
            raise ValueError(tr("Choose a local Windows path.", "مسیر محلی ویندوز را انتخاب کن."))
        if kind == "exe" and p.suffix.lower() != ".exe":
            raise ValueError(tr("Select an .exe file.", "فقط فایل اجرایی با پسوند exe را انتخاب کن."))
    elif kind == "command":
        target = key(target)
        if target not in PERSONAL_COMMANDS:
            raise ValueError(tr("Choose a command from the list.", "یک فرمان از فهرست انتخاب کن."))
    elif kind == "alias":
        target = key(target)
        if not target or target == alias:
            raise ValueError(tr("Choose different names for the shortcut and target.", "نام و مقصد باید متفاوت باشند."))
    else:
        raise ValueError(tr("Unsupported shortcut type.", "نوع میانبر پشتیبانی نمی‌شود."))
    return alias, kind, target


@dataclass(frozen=True)
class Action:
    kind: str
    label: str
    target: str = ""
    # URL used only when an identified local app fails to launch.
    fallback: str = ""


BRIEFING_COMMANDS = {
    "brief": ("give me an update", "my briefing", "daily briefing", "یه آپدیت بده", "یه گزارش بده", "گزارش من", "گزارش امروز"),
    "weather": ("give me a world update", "world weather", "city weather report", "گزارش آب و هوای شهرها",
                "گزارش آب وهوای شهرها", "یه آپدیت از دنیا بده", "گزارش جهان", "هوای شهرها رو بگو"),
    "details": ("briefing details", "show memory usage", "more details", "جزئیات گزارش", "جزئیاتش رو بگو"),
    "close": ("close the briefing", "close briefing", "گزارش رو ببند", "ببندش"),
}


def desk_command(normalized):
    phrase = normalized.rstrip(".!")
    for operation, phrases in BRIEFING_COMMANDS.items():
        if phrase in phrases:
            return "briefing", operation
    camera = camera_request(phrase)
    if camera:
        return "live_camera", camera
    return None


PERSONAL_COMMANDS = (
    "pause", "resume", "next track", "previous track", "now playing",
    "pause soundcloud", "resume soundcloud", "next track on soundcloud",
    "previous track on soundcloud", "now playing on soundcloud", "set proxy", "clear proxy",
)


DIRECT_COMMANDS = {
    "status": ("وضعیت سیستم", "وضعیت سیستم چطوره", "مصرف رم", "system status"),
    "up": ("صدا رو زیاد کن", "صدا را زیاد کن", "turn up the volume", "turn the volume up", "volume up"),
    "down": ("صدا رو کم کن", "صدا را کم کن", "turn down the volume", "turn the volume down", "volume down"),
    "mute": ("قطع و وصل صدا", "تغییر وضعیت صدا", "toggle mute"),
    "shutdown": ("سیستم رو خاموش کن", "کامپیوتر رو خاموش کن", "shutdown computer"),
}


def device_action(text):
    media = transport(text)
    if media:
        return Action("media", media_label(*media), ":".join(media))
    proxy = proxy_mode(text)
    if proxy:
        return Action("proxy", proxy_label(proxy), proxy)
    return None


def search(query, engine):
    name, base, param = ENGINES[engine]
    return Action("search", tr(f"Search {name} for “{query}”", f"جست‌وجو در {name} برای «{query}»"), base + "?" + urlencode({param: query}))


OBJ = r"(?:\s+(?:رو|را|ro|ra))?"
OPEN = r"(?:باز\s*(?:کن(?:ید)?|میکنی)|اجرا\s*کن|بیار(?:ش)?|نشون بده|بازش کن|baz kon|biar)"
SEARCH = r"(?:سرچ\s*کن|جستجو\s*کن|جستوجو\s*کن|پیدا\s*کن|بگرد|search kon)"
YT = r"(?:یوتیوب|یوتوب|یو تیوب|یو توب|youtube|you tube)"
PLACES = rf"(?:{YT}|{SOUNDCLOUD}|گوگل|google|کروم|chrome|وب|اینترنت)"
IN = r"(?:توی|تو|داخل|در|روی|in)"


def strip_request(text, prefs=None):
    # A custom prefix needs a comma so ordinary commands and app names stay intact.
    if prefs and prefs.get("assistant_name"):
        prefix = re.escape(clean(prefs["assistant_name"]))
        if prefix:
            text = re.sub(r"^" + prefix + r"\s*[,،]\s*", "", clean(text), count=1, flags=re.I)
    text = re.sub(r"^(?:(?:هی )?جارویس|جرویس|(?:(?:hey|wake up) )?jarvis)(?:[\s،,]+|$)", "", clean(text), flags=re.I)
    return re.sub(r"^(?:لطفا|میشه|please)\s+", "", text, flags=re.I).strip()


def open_name(text, known=()):
    m = re.fullmatch(rf"(.+?){OBJ}\s+{OPEN}[.。]*", text, re.I)
    if m:
        return m[1]
    english = re.fullmatch(r"(?:open|launch|start)\s+(.+?)\.*", text, re.I)
    if english:
        name = english[1]
        article = re.fullmatch(r"the\s+(.+)", name, re.I)
        if article and key(name) not in known:
            target = key(article[1])
            if target in known or any(target in map(key, (*labels, *aliases.split("|")))
                                      for labels, _, aliases in SERVICES):
                return article[1]
        return name
    return re.sub(r"^(?:open|launch|start|باز کن|برو توی?|برو به|برو)\s+", "", text, flags=re.I)


def identity(text, prefs):
    """Answer name questions from this profile only, without adding to chat context."""
    s = key(text).rstrip(".")
    name = prefs["name"]
    if name in ("friend", "دوست من"):  # Older versions saved these placeholders.
        name = ""
    if s in ("اسم من چیه", "اسمم چیه", "اسم من چیست", "من کیم", "من کی هستم"):
        return f"اسمت {name} است." if name else "هنوز اسمت رو نمی‌دونم. در تنظیمات، «اسم من» رو وارد کن."
    if s in ("what is my name", "what's my name", "who am i"):
        return f"Your name is {name}." if name else "Set your name in Settings under My name."
    return ""


def spoken_words(text):
    return " ".join(re.sub(r"[،,.!؟?؛:]+", " ", key(text)).split())


FA_CHECK_IN = r"(?:خوبی|خوب هستی|چطوری|حالت چطوره|حالت خوبه|چه خبر)"


def introduction(text, prefs=None):
    """Match complete requests only. Keep speech variants out of command parsing."""
    prefs = prefs or {}
    style = prefs.get("address_style")
    words = spoken_words(text)
    if prefs.get("assistant_name"):
        words = re.sub(r"^(سلام|درود|hello|hi|hey) " + re.escape(spoken_words(prefs["assistant_name"])) + r" ", r"\1 ", words)
    # Whisper can split خودتو or transcribe the object marker as شو.
    fa = re.fullmatch(
        rf"(?:(سلام|درود) )?(?:جارویس )?(?:({FA_CHECK_IN}) )?(?:لطفا |میشه )?"
        r"(?:خودت(?: ?(?:رو|را|و|شو))? (?:(?:به فارسی|به من|در یک جمله|کوتاه) ){0,2}"
        r"معرفی (?:کن|میکنی|می کنی)|(?:تو )?(?:کی هستی|کیستی|کی ?ای|کیی|اسمت چیه|اسمت چیست)"
        r"|اسم تو چیه|چه کارهایی میتونی انجام بدی|چه کارهایی میکنی|چه کمکی میکنی)", words)
    if fa:
        name = assistant(prefs, True)
        if style == "brief":
            return f"من {name} هستم، دستیار ویندوز شما."
        if style == "formal":
            return f"من {name} هستم، دستیار شما برای اجرای برنامه‌ها و تنظیم یادآورها در ویندوز."
        if "در یک جمله" in words or "کوتاه" in words:
            return f"من {name} هستم، دستیار ویندوزت برای اجرای برنامه‌ها و تنظیم یادآورها."
        hello = "سلام، خوبم، ممنون! " if fa[2] else "سلام! " if fa[1] else ""
        return hello + f"من {name} هستم، دستیار ویندوزت. می‌تونم برنامه‌ها رو باز کنم و برات یادآور بذارم."
    if re.fullmatch(r"(?:(?:hi|hello|hey) )?(?:jarvis )?(?:how are you )?(?:please )?"
                    r"(?:introduce yourself|who are you|what(?:'s| is) your name|what can you do)", words):
        name = assistant(prefs, False)
        if style == "brief":
            return f"I'm {name}, your Windows assistant."
        if style == "formal":
            return f"I am {name}, your Windows assistant. I can open applications and manage reminders."
        return f"I'm {name}, your Windows assistant. I can open apps, take notes and set reminders."
    return ""


def greeting(text, prefs):
    """Match the whole utterance, keeping questions after a greeting intact."""
    s = spoken_words(text)
    title = prefs['title'] or prefs['name'] or ("دوست من" if re.search("[آ-ی]", s) else "friend")
    if prefs.get("assistant_name"):
        s = re.sub(r"^(سلام|درود|hi|hey|hello) " + re.escape(spoken_words(prefs["assistant_name"])) + r"(?= |$)", r"\1", s)
    if s in ("سلام", "سلام جارویس", "درود", "درود جارویس"):
        return welcome(prefs, True)
    if s in ("hi", "hello", "hey", "hello jarvis"):
        return welcome(prefs, False)
    if re.fullmatch(rf"(?:(?:سلام|درود) (?:جارویس )?)?{FA_CHECK_IN}(?: جارویس)?", s):
        if prefs.get("address_style") == "formal":
            return f"سلام {title}، سپاسگزارم. حال شما چطور است؟"
        if prefs.get("address_style") == "brief":
            return "خوبم، ممنون!"
        return f"سلام {title}، خوبم، ممنون! تو چطوری؟"
    if re.fullmatch(r"(?:(?:hi|hey|hello) (?:jarvis )?)?how are you(?: doing)?", s):
        if prefs.get("address_style") == "formal":
            return "Very well, thank you. How are you?"
        if prefs.get("address_style") == "brief":
            return "Well, thanks!"
        return "I'm doing well, thanks! How are you?"
    if s in ("صبح بخیر", "صبح به خیر", "عصر بخیر", "شب بخیر", "وقت بخیر"):
        return f"{s} {title}!"
    if s in ("ممنون", "مرسی", "متشکرم", "خیلی ممنون", "دستت درد نکنه"):
        return "خواهش می‌کنم!"
    if s in ("خداحافظ", "خدانگهدار", "فعلا"):
        return "خداحافظ، روز خوبی داشته باشی!"
    if s in ("thanks", "thank you"):
        return "You're welcome!"
    return ""


def teaching(text):
    english = re.fullmatch(r"when i say (.+?)[,،]?\s+(?:open|launch) (.+)", text, re.I)
    if english:
        return english.groups()
    m = re.fullmatch(r"(?:از این به بعد\s+)?(?:هر وقت|هروقت|وقتی)\s+گفتم\s+(.+?)[،,]?\s+(.+?)"
                     + OBJ + r"\s+" + OPEN, text, re.I)
    if not m:
        return None
    # An explicit comma disambiguates multi-word aliases.
    body = re.split(r"گفتم\s+", text, maxsplit=1)[1]
    parts = re.split(r"[،,]\s*", body, maxsplit=1)
    if len(parts) == 2:
        return parts[0], open_name(parts[1])
    return m[1], m[2]


def playback_title(text):
    verb = r"(?:پخش کن|پلی کن|بذار|باز کن)"
    for pattern in (
            rf"(?:play|open) (.+?) (?:on|from) {YT}",
            rf"(?:برو )?(?:توی?|داخل|در|از) {YT}(?:\s*[,،]\s*|\s+)(.+?){OBJ} (?:(?:برام|برای من) )?{verb}",
            rf"(.+?){OBJ} (?:از|توی?|در) {YT}(?: رو| را)? (?:(?:برام|برای من) )?{verb}"):
        match = re.fullmatch(pattern, text.strip(" .!"), re.I)
        if match:
            title = re.sub(r"^(?:آهنگ|موزیک|ترانه|ویدیو|ویدئو|song|the song)\s+", "", match[1], flags=re.I)
            return title.strip() if 0 < len(title.strip()) <= 180 else ""
    return ""


def youtube_media_query(text):
    match = re.fullmatch(
        rf"(?:برو\s+)?(?:توی?|داخل|در)\s+{YT}(?:\s*[,،]\s*|\s+)"
        rf"(.+?){OBJ}\s+(?:(?:برام|برای من)\s+)?({SEARCH}|باز کن|پخش کن)", text, re.I)
    if not match:
        return ""
    query, verb = match.groups()
    if verb in ("باز کن", "پخش کن") and not re.match(r"(?:آهنگ|موزیک|ترانه|ویدیو|ویدئو|کلیپ)\s+\S", query):
        return ""
    return query.strip()


def search_request(text, default):
    media = youtube_media_query(text)
    if media:
        return search(media, "youtube")
    # "توی یوتیوب سرچ کن پایتون" and "search YouTube for Python"
    direct = re.fullmatch(rf"(?:{IN}\s+)?({PLACES})\s+{SEARCH}\s+(.+)", text, re.I)
    english = re.fullmatch(rf"search\s+({PLACES})\s+for\s+(.+)", text, re.I)
    if direct or english:
        place, query = (direct or english).groups()
        text = f"در {place} {query} سرچ کن"
    # Remove the verb, then accept the destination at either end of the query.
    m = re.fullmatch(rf"(.+?){OBJ}\s+{SEARCH}", text, re.I)
    if m:
        query = m[1]
    else:
        m = re.fullmatch(rf"(?:search(?: for)?|{SEARCH})\s+(.+)", text, re.I)
        if not m:
            return None
        query = m[1]
    engine = default
    prefix = re.fullmatch(rf"{IN}\s+({PLACES})\s+(.+)", query, re.I)
    suffix = re.fullmatch(rf"(.+?){OBJ}\s+{IN}\s+({PLACES})", query, re.I)
    if prefix or suffix:
        place, query = prefix.groups() if prefix else suffix.groups()[::-1]
        if re.fullmatch(YT, place, re.I):
            engine = "youtube"
        elif re.fullmatch(SOUNDCLOUD, place, re.I):
            engine = "soundcloud"
        elif key(place) in ("گوگل", "google"):
            engine = "google"
    query = re.sub(OBJ + "$", "", query, flags=re.I).strip()
    if not query:
        return Action("info", tr("Include a search query.", "عبارت جست‌وجو رو هم بنویس."))
    return search(query, engine)


class Planner:
    def __init__(self, memory, apps=None):
        self.memory = memory
        self.apps = apps or {}
        self.last = None

    def open_target(self, request):
        return open_name(request, self.apps.keys() | self.memory.shortcuts().keys() | self.memory.routines().keys())

    def resolve(self, name):
        shortcuts = self.memory.shortcuts()
        seen = set()
        while key(name) in shortcuts:
            k = key(name)
            if k in seen:
                return Action("info", tr("Shortcut cycle detected. Edit the target.", "این میانبر به خودش برمی‌گرده. مقصد رو اصلاح کن."))
            seen.add(k)
            kind, value = shortcuts[k]
            if kind == "alias":
                name = value
                continue
            try:
                check_shortcut(k, kind, value)
            except ValueError as e:
                return Action("info", str(e))
            if kind == "command":
                return device_action(key(value))
            return Action(kind, k, value)
        k = key(name)
        for labels, url, aliases in SERVICES:
            candidates = [key(s) for s in (*labels, *aliases.split("|"))]
            if k in candidates:
                for candidate in dict.fromkeys([k] + candidates):
                    if candidate in self.apps:
                        app = self.apps[candidate]
                        return Action(app.kind, app.label, app.target, url)
                if url:
                    return Action("web", labels[0], url)
                break
        if k in self.apps:
            return self.apps[k]
        if valid_url(name):
            return Action("web", urlsplit(name).hostname, name)
        if re.fullmatch(r"(?:[\w-]+\.)+[a-zA-Z]{2,}(?:[/?#].*)?", name) and valid_url("https://" + name):
            return Action("web", name, "https://" + name)
        if "://" in name or "\\" in name or k.startswith(("file:", "javascript:", "data:")):
            return Action("info", tr("Use Shortcuts to add a program or folder.", "برای برنامه یا پوشه از بخش میانبرها استفاده کن."))
        options = set(self.apps) | set(shortcuts)
        for labels, _, aliases in SERVICES:
            options.update(key(s) for s in (*labels, *aliases.split("|")))
        close = difflib.get_close_matches(k, sorted(options - {k}), n=1, cutoff=0.77)
        if close:
            suggestion = self.resolve_exact_suggestion(close[0])
            if suggestion:
                return Action("suggest", close[0], name)
        return Action("unknown", name)

    def resolve_exact_suggestion(self, name):
        # Only suggest known destinations. Never recursively run fuzzy matches.
        if name in self.apps or name in self.memory.shortcuts():
            return True
        return any(url and name in [key(v) for v in (*labels, *a.split("|"))]
                   for labels, url, a in SERVICES)

    def plan(self, raw, *, youtube_web=False):
        prefs = self.memory.settings()
        text = strip_request(raw, prefs)
        if not text:
            return Action("info", tr("Enter a command.", "یک دستور بنویس."))
        k = key(text)
        desk = desk_command(k)
        if desk and k not in self.memory.shortcuts() and k not in self.apps and k not in self.memory.routines():
            kind, target = desk
            return Action(kind, text, target)
        # Reserve an explicit local namespace, even for missing or disabled commands.
        # Existing exact shortcuts, apps and routines retain priority.
        if (k.split(" ", 1)[0] in ("plugin", "افزونه") and k not in self.memory.shortcuts()
                and k not in self.apps and k not in self.memory.routines()):
            return Action("plugin", k.partition(" ")[2])
        if k in ("reminders", "show reminders", "یادآورها", "یادآوریها"):
            return Action("inbox", text)
        if reminder_text(text):
            return Action("reminder", text)
        for op, phrases in DIRECT_COMMANDS.items():
            if k in phrases:
                return Action(op, tr(phrases[-1], phrases[0]))
        close = re.fullmatch(r"(.+?)(?: رو| را)? ببند", k) or re.fullmatch(r"close (.+)", k)
        if close:
            app = self.resolve(close[1])
            if app.kind not in ("exe", "link"):
                return Action("info", tr("To close a window, specify a recognized executable.", "برای بستن، نام یک برنامهٔ اجرایی شناخته‌شده را بده."))
            return Action("close", app.label, app.target)
        if k in self.memory.routines():
            return Action("routine", k)
        about = introduction(text, prefs)
        if about and k not in self.memory.shortcuts() and k not in self.apps:
            return Action("about", about)
        who = identity(text, prefs)
        if who and k not in self.memory.shortcuts() and k not in self.apps:
            return Action("info", who)
        hello = greeting(text, prefs)
        if hello and (k in ("سلام", "سلام جارویس", "hi", "hello") or
                      (k not in self.memory.shortcuts() and k not in self.apps)):
            return Action("info", hello)
        if key(text) in ("راهنما", "help"):
            return Action("info", tr("Try “open YouTube” or “search for Python tutorials”.", "مثلاً بنویس «یوتیوب رو باز کن» یا «آموزش پایتون رو سرچ کن»."))
        pair = teaching(text)
        if pair:
            return Action("teach", *pair)
        if key(text) in self.memory.shortcuts() or key(text) in self.apps:
            return self.resolve(text)
        device = device_action(k)
        if device:
            return device
        intent = local_intent(spoken_words(text))
        if intent:
            return Action("proposal", intent)
        title = playback_title(text)
        if title:
            kind, value = self.memory.shortcuts().get(key(title), ("", ""))
            url = saved_video(value) if kind == "web" else ""
            return Action("youtube_play", tr(f"Play “{title}” on YouTube", f"پخش «{title}» از یوتیوب"), title, url)
        result = search_request(text, prefs["engine"])
        if result:
            return result
        name = self.open_target(text)
        if youtube_web and re.fullmatch(YT, key(name), re.I):
            return Action("web", "YouTube", "https://www.youtube.com/")
        if key(name) in ("برنامه قبلی", "همون برنامه قبلی", "قبلی", "دوباره", "again"):
            return self.last or Action("info", tr("No previous destination in this session.", "هنوز برنامه یا سایتی در این نشست باز نکردم."))
        if key(name) in ("تب جدید", "یه تب جدید", "یک تب جدید", "new tab"):
            return Action("web", tr("New search tab", "تب جست‌وجوی جدید"), "https://" + urlsplit(ENGINES[prefs["engine"]][1]).netloc + "/")
        return self.resolve(name)
