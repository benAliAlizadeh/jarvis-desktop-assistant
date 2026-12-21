"""Data-only, opt-in command packs. No Python loading, shell or model-generated actions."""
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
import json
from pathlib import Path
import re
import sqlite3

from .commands import key
from .language import tr

LIMIT = 16384
MAX_PLUGINS = 32
PERMISSION = {"time": "clock.read", "date": "clock.read", "battery": "battery.read",
              "memory": "memory.read", "link": "browser.open", "text": "text.show"}
BUNDLES = Path(__file__).with_name("bundles")
URL = re.compile(r"https://(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}(?:/[a-zA-Z0-9_./~-]*)?")


class Rejected(ValueError):
    """A short message safe to show even for an untrusted manifest."""


def invalid():
    raise Rejected(tr("Invalid plugin. Check its fields, commands and permissions.",
                      "افزونه معتبر نیست. فیلدها، فرمان‌ها و دسترسی‌ها را بررسی کن."))


def distinct(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            invalid()
        result[name] = value
    return result


def line(value, limit):
    return (isinstance(value, str) and 0 < len(value) <= limit and value == value.strip()
            and all(c.isprintable() or c == "\u200c" for c in value))


def version(number):
    return tuple(map(int, number.split(".")))


@dataclass(frozen=True)
class Command:
    phrases: tuple
    action: str
    value: str

    @property
    def permission(self):
        return PERMISSION[self.action]


@dataclass(frozen=True)
class Plugin:
    id: str
    version: str
    name: str
    permissions: tuple
    commands: tuple
    source: str

    @property
    def bundled(self):
        return self.id.startswith("jarvis.")

    @property
    def title(self):
        return {"jarvis.clock": tr("Clock", "ساعت و تاریخ"),
                "jarvis.device": tr("Device", "وضعیت دستگاه")}.get(self.id, self.name)

    def match(self, phrase):
        return next((c for c in self.commands if any(key(p) == phrase for p in c.phrases)), None)


def from_file(path, *, bundled=False):
    with Path(path).open("rb") as stream:
        return parse(stream.read(LIMIT + 1), bundled=bundled)


def parse(raw, *, bundled=False):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= LIMIT:
        invalid()
    try:
        record = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=distinct)
    except (ValueError, RecursionError, OverflowError):
        invalid()
    if not isinstance(record, dict) or set(record) != {"api", "id", "name", "version", "commands", "permissions"}:
        invalid()
    if type(record["api"]) is not int or record["api"] != 1:
        raise Rejected(tr("Unsupported plugin API. This release accepts API 1.", "این نسخه فقط API شمارهٔ ۱ را می‌پذیرد."))
    ident, name, number = record["id"], record["name"], record["version"]
    if (not line(ident, 48) or not re.fullmatch(r"[a-z][a-z0-9-]*(?:\.[a-z0-9-]+)+", ident)
            or ident.startswith("jarvis.") != bundled or not line(name, 36)
            or not re.fullmatch(r"[\w \u200c.-]+", name) or not line(number, 17)
            or not re.fullmatch(r"(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}", number)):
        invalid()
    permissions, rows = record["permissions"], record["commands"]
    if (not isinstance(permissions, list) or not all(isinstance(p, str) for p in permissions)
            or len(set(permissions)) != len(permissions) or not isinstance(rows, list) or not 1 <= len(rows) <= 12):
        invalid()
    commands, seen = [], set()
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("action"), str) or row["action"] not in PERMISSION:
            invalid()
        action = row["action"]
        fields = {"action", "phrases"}
        if action in ("link", "text"):
            fields.add("value")
        if set(row) != fields:
            invalid()
        value = row.get("value", "")
        if action == "link" and not (line(value, 200) and URL.fullmatch(value)):
            invalid()
        if action == "text" and not line(value, 100):
            invalid()
        phrases = row["phrases"]
        if not isinstance(phrases, list) or not 1 <= len(phrases) <= 6:
            invalid()
        for phrase in phrases:
            if (not line(phrase, 48) or not re.fullmatch(r"[\w \u200c-]+", phrase)
                    or not key(phrase) or not re.fullmatch(r"[\w -]+", key(phrase)) or key(phrase) in seen):
                invalid()
            seen.add(key(phrase))
        commands.append(Command(tuple(phrases), action, value))
    if set(permissions) != {c.permission for c in commands}:
        invalid()
    return Plugin(ident, number, name, tuple(permissions), tuple(commands),
                  json.dumps(record, sort_keys=True, ensure_ascii=False, separators=(",", ":")))


class Catalog:
    """Grants belong to an exact pack, outside portable profile backups."""
    def __init__(self, path=None, bundles=BUNDLES):
        self.path = path
        self.packs, self.grants = {}, {}
        self.issues = 0
        self.available = True
        for filename in ("clock.json", "device.json"):
            try:
                pack = from_file(bundles / filename, bundled=True)
                if pack.id != "jarvis." + filename[:-5]:
                    invalid()
                self.packs[pack.id] = pack
            except (OSError, Rejected):
                self.issues += 1
        if path and Path(path).exists():
            try:
                with closing(self.connect()) as db:
                    rows = db.execute("SELECT id, source, grants FROM plugins LIMIT ?", (MAX_PLUGINS + 1,))
                    for ident, source, grants in rows:
                        self.restore(ident, source, grants)
            except (sqlite3.Error, OSError, ValueError):
                self.available = False
                self.grants.clear()
                self.issues += 1

    def connect(self):
        db = sqlite3.connect(self.path, timeout=0.3)
        try:
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("CREATE TABLE IF NOT EXISTS plugins(id TEXT PRIMARY KEY, source TEXT, grants TEXT)")
        except sqlite3.Error:
            db.close()
            raise
        return db

    def restore(self, ident, source, grants):
        try:
            if not all(isinstance(s, str) for s in (ident, source, grants)) or len(grants) > 256:
                invalid()
            pack = self.packs.get(ident)
            if pack is None:
                pack = parse(source.encode("utf-8"))
                if ident != pack.id or len(self.packs) >= MAX_PLUGINS:
                    invalid()
                self.packs[ident] = pack
            if pack.source != source:
                invalid()
            selected = frozenset(grants.split())
            if selected:
                self.check_grants(pack, selected)
                self.grants[ident] = selected
        except (Rejected, UnicodeError):
            self.issues += 1

    def write(self, pack, selected, remove=False):
        if not self.available:
            raise Rejected(tr("Plugin storage unavailable.", "فضای ذخیرهٔ افزونه‌ها در دسترس نیست."))
        if self.path:
            try:
                with closing(self.connect()) as db, db:
                    if remove:
                        db.execute("DELETE FROM plugins WHERE id=?", (pack.id,))
                    else:
                        db.execute("INSERT OR REPLACE INTO plugins VALUES (?,?,?)",
                                   (pack.id, pack.source, " ".join(sorted(selected))))
            except (sqlite3.Error, OSError):
                raise Rejected(tr("Cannot save plugin settings.", "ذخیرهٔ تنظیمات افزونه ممکن نیست.")) from None
        self.grants.pop(pack.id, None)
        if remove:
            del self.packs[pack.id]
        else:
            self.packs[pack.id] = pack
            if selected:
                self.grants[pack.id] = frozenset(selected)

    def install(self, pack):
        previous = self.packs.get(pack.id)
        if pack.bundled or (previous and version(pack.version) <= version(previous.version)):
            raise Rejected(tr("Choose a newer plugin version.", "نسخهٔ جدیدتری از این افزونه را انتخاب کن."))
        if not previous and len(self.packs) >= MAX_PLUGINS:
            raise Rejected(tr("Plugin limit reached.", "ظرفیت افزونه‌ها تکمیل است."))
        self.write(pack, ())

    def remove(self, ident):
        pack = self.packs[ident]
        if pack.bundled:
            invalid()
        self.write(pack, (), remove=True)

    def check_grants(self, pack, selected):
        if not selected.issubset(pack.permissions):
            invalid()
        for other, grants in self.grants.items():
            if other == pack.id:
                continue
            for cmd in pack.commands:
                if cmd.permission in selected:
                    for phrase in cmd.phrases:
                        found = self.packs[other].match(key(phrase))
                        if found and found.permission in grants:
                            title = self.packs[other].title
                            raise Rejected(tr(f"“{phrase}” is already active in {title}.",
                                              f"«{phrase}» در افزونهٔ {title} فعال است."))

    def configure(self, ident, permissions):
        selected = frozenset(permissions)
        pack = self.packs[ident]
        self.check_grants(pack, selected)
        self.write(pack, selected)

    def resolve(self, phrase):
        for ident, grants in self.grants.items():
            command = self.packs[ident].match(key(phrase))
            if command and command.permission in grants:
                return self.packs[ident], command
        raise Rejected(tr("Command unavailable. Check Settings → Plugins and its permissions.",
                          "فرمان فعال نیست. «تنظیمات ← افزونه‌ها» و دسترسی‌های آن را بررسی کن."))


def answer(command):
    """Only data returned by the requested, granted handler is displayed."""
    if command.action == "text":
        return command.value
    if command.action == "time":
        return datetime.now().strftime("%H:%M")
    if command.action == "date":
        return datetime.now().strftime("%Y-%m-%d")
    import psutil
    try:
        if command.action == "memory":
            free = psutil.virtual_memory().available / 2**30
            return tr(f"Available memory • {free:.1f} GiB", f"حافظهٔ در دسترس • {free:.1f} GiB")
        if command.action == "battery":
            battery = psutil.sensors_battery()
            if battery is not None and 0 <= battery.percent <= 100:
                state = tr("Plugged in", "متصل به برق") if battery.power_plugged else tr("On battery", "روی باتری")
                return f"{battery.percent:.0f}%  •  {state}"
    except (psutil.Error, OSError, AttributeError, NotImplementedError, TypeError):
        pass
    raise Rejected(tr("Reading unavailable on this device.", "امکان خواندن این مقدار روی دستگاه وجود ندارد."))
