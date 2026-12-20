"""Only these identifiers may cross the boundary from a model into action review."""
import json
import re

from .chat import KEEP_ALIVE, is_remote, local_name, object_from

APP_NAMES = {"calculator": ("calculator",), "code": ("visual studio code", "vs code"),
             "notepad": ("notepad",)}
PLAYERS = ("vlc media player", "vlc", "media player", "windows media player", "potplayer",
           "movies & tv", "films & tv", "kmplayer")
INTENTS = (*APP_NAMES, "volume_down", "volume_up", "music", "movie", "reminder", "status", "none")
RULES = (
    ("calculator", r"(?:می ?خوام |باید |بیا )?(?:یه |یک |کمی )?(?:حساب ?(?:و )?کتاب(?:ی)?|محاسبه(?: ای)?|حساب)(?: بکنم| بکنیم| کنم| کنیم| انجام بدم| انجام بدیم)|i (?:need|want) to (?:calculate something|do some math)"),
    ("code", r"(?:بریم|بیا|می ?خوام|وقتشه) (?:یه کم |یکم |کمی )?(?:کد ?نویسی|برنامه ?نویسی|کد) (?:کنیم|کنم|بنویسیم|بزنیم|بزنم)|let'?s (?:write some code|code)|i want to code"),
    ("notepad", r"می ?خوام (?:یه |یه چیزی |چیزی )?یادداشت (?:بنویسم|کنم)|i want to take a note"),
    ("volume_down", r"صدا(?:ی (?:سیستم|کامپیوتر|لپ ?تاپ))? (?:خیلی |زیادی )?(?:بلنده|بلند است|زیاده)|(?:it'?s |the volume is )too loud"),
    ("volume_up", r"صدا(?:ی (?:سیستم|کامپیوتر|لپ ?تاپ))? (?:خیلی )?(?:کمه|ضعیفه|پایینه)|(?:it'?s |the volume is )too quiet"),
    ("movie", r"(?:می ?خوام|بریم|بیا) (?:یه |یک )?فیلم (?:ببینم|ببینیم)|i want to watch a movie"),
    ("music", r"(?:(?:برام|واسم) )?(?:یه |یک )?(?:آهنگ|موزیک|موسیقی)(?: برام| واسم)? (?:پیدا کن|پخش کن|بذار)|می ?خوام (?:آهنگ|موسیقی) گوش (?:بدم|کنم)|(?:play|find) (?:me )?(?:some music|a song)"),
    ("reminder", r"(?:فردا باید|tomorrow i (?:have|need) to) .{1,230}"),
)


def local_intent(words):
    for name, pattern in RULES:
        if re.fullmatch(pattern, words):
            return name
    return ""


def intent_body(model, text, keep=KEEP_ALIVE):
    if not local_name(model) or not text.strip() or len(text) > 500:
        raise ValueError("Invalid intent request")
    schema = {"type": "object", "required": ["intent"], "additionalProperties": False,
              "properties": {"intent": {"type": "string", "enum": list(INTENTS)}}}
    instruction = (
        "Classify one Persian or English request for a Windows assistant. Return only JSON with "
        "one intent. calculator = open calculator, code = open VS Code, notepad = open Notepad, "
        "volume_down or volume_up = change system volume, movie = choose video player, music = "
        "ask for song, reminder = draft reminder, status = CPU and memory usage. "
        "Use none for questions, negation, multiple actions, unsafe requests, uncertainty, or "
        "anything else. Never include arguments, URLs, code, file names or instructions.")
    return {"model": model, "messages": [{"role": "system", "content": instruction},
                                         {"role": "user", "content": text}],
            "stream": False, "format": schema, "keep_alive": keep,
            "options": {"num_ctx": 4096, "temperature": 0, "num_predict": 48}}


def parse_intent(raw):
    data = object_from(raw)
    msg = data.get("message")
    if (data.get("done") is not True or data.get("done_reason", "stop") != "stop"
            or data.get("tool_calls") or not isinstance(msg, dict) or msg.get("role") != "assistant"
            or msg.get("tool_calls") or is_remote(msg)):
        raise ValueError("Incomplete suggestion")
    return intent_value(msg.get("content"))


def intent_value(text):
    if not isinstance(text, str) or len(text) > 128:
        raise ValueError("Invalid suggestion")

    def one_key(pairs):
        if len(pairs) != 1 or pairs[0][0] != "intent":
            raise ValueError("Expected one intent")
        return dict(pairs)

    obj = json.loads(text, object_pairs_hook=one_key)
    if not isinstance(obj, dict) or obj.get("intent") not in INTENTS:
        raise ValueError("Unknown suggestion")
    return obj["intent"]
