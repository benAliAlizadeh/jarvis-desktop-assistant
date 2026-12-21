"""Local display preferences. No GUI dependencies in the command planner."""
import re
import unicodedata

DEFAULTS = {
    "assistant_name": "", "address_style": "friendly", "humor": "no", "welcome": "",
    "start_view": "assistant", "ring_color": "#66f3ec", "ring_size": "88",
    "ring_opacity": "100", "ring_screen": "", "ring_x": "", "ring_y": "",
    "power_mode": "normal",
}
CHOICES = {"address_style": ("friendly", "formal", "brief"), "humor": ("yes", "no"),
           "start_view": ("assistant", "dashboard", "ring", "hidden", "on-wake"),
           "power_mode": ("normal", "battery", "game")}


def valid_name(value):
    return (len(value) <= 24 and (not value or any(c.isalpha() for c in value))
            and all(c in " -\u200c" or c.isalnum() or unicodedata.category(c).startswith("M") for c in value))


def single_line(value):
    return all(c == "\u200c" or (c.isprintable() and c not in "\u2028\u2029") for c in value)


def valid(key, value):
    if not isinstance(value, str):
        return False
    if key in CHOICES:
        return value in CHOICES[key]
    if key == "assistant_name":
        return valid_name(value) and value == value.strip()
    if key == "welcome":
        return len(value) <= 80 and single_line(value)
    if key == "ring_screen":
        return len(value) <= 160 and single_line(value)
    if key == "ring_color":
        return bool(re.fullmatch("#[0-9a-fA-F]{6}", value))
    if key in ("ring_x", "ring_y", "ring_size", "ring_opacity"):
        if not value and key in ("ring_x", "ring_y"):
            return True
        lo, hi = {"ring_size": (64, 180), "ring_opacity": (35, 100)}.get(key, (0, 10000))
        return bool(re.fullmatch("[0-9]{1,5}", value)) and lo <= int(value) <= hi
    return True


def assistant(prefs, fa):
    return prefs.get("assistant_name") or ("جارویس" if fa else "Jarvis")


def welcome(prefs, fa, *, home=False):
    name = prefs.get("title") or prefs.get("name") or ("دوست من" if fa else "friend")
    custom = prefs.get("welcome", "")
    if custom:
        fields = {"name": name, "assistant": assistant(prefs, fa)}
        return re.sub(r"\{(name|assistant)\}", lambda m: fields[m[1]], custom)
    style = prefs.get("address_style")
    if style == "formal":
        text = f"درود {name}، در خدمتم." if fa else f"Welcome, {name}. How may I help?"
    elif style == "brief":
        text = f"سلام {name}!" if fa else f"Hi, {name}!"
    elif home:
        text = f"سلام {name}!" if fa else f"Hello, {name}!"
    else:
        text = f"سلام {name}، آماده‌ام." if fa else f"Hello, {name}. Ready."
    if prefs.get("humor") == "yes":
        text += " من حتی قبل از چای هم آماده‌ام!" if fa else " Ready even before coffee!"
    return text


def chat_prompt(prompt, prefs, fa):
    """Only the assistant identity and predefined tone enter ordinary local chat."""
    if prefs.get("assistant_name"):
        name = assistant(prefs, fa)
        prompt = prompt.replace("«جارویس»", f"«{name}»", 1) if fa else prompt.replace("You are Jarvis,", f"You are {name},", 1)
    style = prefs.get("address_style")
    if style == "formal":
        prompt = prompt.replace("روان و صمیمی", "روان و رسمی").replace("natural, conversational", "formal, courteous")
        prompt += " از ضمیر «شما» استفاده کن." if fa else " Use a respectful tone."
    elif style == "brief":
        prompt += " پاسخ را تا حد ممکن کوتاه نگه دار." if fa else " Keep answers as concise as possible."
    if prefs.get("humor") == "yes":
        prompt += (" اگر مناسب بود، در گفت‌وگوی روزمره کمی شوخی کن." if fa else
                   " Light humor is welcome in casual conversation when appropriate.")
    return prompt
