"""Local history, reminders and validated snapshot operations for Memory."""
import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from .language import tr
from . import personal
from .schedule import stamp, next_occurrence

SCHEMA = """
CREATE TABLE IF NOT EXISTS reminders(
 id INTEGER PRIMARY KEY, text TEXT NOT NULL, due TEXT, repeat TEXT NOT NULL,
 pending TEXT, snooze TEXT);
CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY, text TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS activity(id INTEGER PRIMARY KEY, name TEXT NOT NULL, at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS due_time ON reminders(due);
CREATE INDEX IF NOT EXISTS activity_time ON activity(at);
"""
COLUMNS = {"prefs": "key,value", "shortcuts": "key,kind,target", "routines": "key,steps",
           "reminders": "id,text,due,repeat,pending,snooze", "notes": "id,text", "activity": "id,name,at"}
OPTIONS = {"browser": ("chrome", "system"), "engine": ("google", "bing", "duck"),
           "language": ("en", "fa"), "retention": ("1", "7", "30", "90"),
           **{k: ("yes", "no") for k in ("controls", "hotkeys", "history", "habits", "motion", "confirm")}}


def snapshot(db, destination):
    """Create a consistent SQLite copy without overwriting an existing file."""
    target = Path(destination)
    with target.open("xb"):
        pass
    try:
        copy = sqlite3.connect(target)
        try:
            db.backup(copy)
            if copy.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise ValueError(tr("Backup check failed.", "بررسی نسخهٔ پشتیبان ناموفق بود."))
        finally:
            copy.close()
    except Exception:
        target.unlink(missing_ok=True)
        raise


def unique_backup(path, suffix):
    return path.with_name(f"jarvis-{suffix}-{datetime.now():%Y%m%d-%H%M%S-%f}.sqlite3")


def read_snapshot(path):
    """Only copy expected data columns. Never import schema, triggers or SQL."""
    from .commands import check_shortcut
    source = Path(path).resolve()
    invalid = tr("Invalid Jarvis backup.", "نسخهٔ پشتیبان معتبر نیست.")
    if source.stat().st_size > 64 * 1024 * 1024:
        raise ValueError(invalid)
    conn = sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)
    try:
        conn.execute("PRAGMA trusted_schema=OFF")
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version not in (1, 2):
            raise ValueError(invalid)
        expected = list(COLUMNS)[:3 if version == 1 else 6]
        actual = conn.execute("SELECT name,type,sql FROM sqlite_master WHERE type!='index'").fetchall()
        if {a for a, _, _ in actual} != set(expected) or any(
                typ != "table" or not sql.upper().startswith("CREATE TABLE ") for _, typ, sql in actual):
            raise ValueError(invalid)
        if conn.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise ValueError(invalid)
        rows = {k: conn.execute(f"SELECT {COLUMNS[k]} FROM {k}").fetchall() for k in expected}
    finally:
        conn.close()
    for table, records in rows.items():
        for row in records:
            for i, val in enumerate(row):
                if val is None and table == "reminders" and i in (2, 4, 5):
                    continue
                if i == 0 and table in ("reminders", "activity", "notes") and type(val) is int:
                    continue
                if not isinstance(val, str) or len(val) > 65536:
                    raise ValueError(invalid)
            if table == "prefs" and row[0] in personal.DEFAULTS and not personal.valid(*row):
                raise ValueError(invalid)
            if table == "prefs" and row[0] in OPTIONS and row[1] not in OPTIONS[row[0]]:
                raise ValueError(invalid)
            if table == "shortcuts":
                check_shortcut(*row)
            if table == "routines":
                steps = json.loads(row[1])
                if not isinstance(steps, list) or not 1 <= len(steps) <= 20 or not all(isinstance(x, str) for x in steps):
                    raise ValueError(invalid)
            if table == "reminders":
                if row[3] not in ("once", "daily", "weekly") or not any((row[2], row[4], row[5])):
                    raise ValueError(invalid)
                dates = (row[2], row[4], row[5])
            else:
                dates = (row[2],) if table == "activity" else ()
            for date in dates:
                if date is not None:
                    dt = datetime.fromisoformat(date)
                    if dt.tzinfo or date != stamp(dt) or dt.year > 9998:
                        raise ValueError(invalid)
    return rows


class Profile:
    def backup(self, destination):
        snapshot(self.db, destination)

    def restore(self, file):
        if not self.path or Path(file).resolve() == self.path.resolve():
            raise ValueError(tr("Choose a separate backup file.", "یک فایل پشتیبان جدا انتخاب کن."))
        rows = read_snapshot(file)
        previous = unique_backup(self.path, "before-restore")
        self.backup(previous)
        # Restoring data cannot grant desktop access or opt users into logging.
        keep = {k: self.settings()[k] for k in ("controls", "hotkeys", "history", "habits", "language",
                                               "ai_provider", "lm_model", "ai_enabled", "ai_model", "ai_keep", "speech_mode")}
        # A backup cannot supply consent, substitute a speaker pattern or redirect a
        # remembered listener. Ordinary playback preferences still round-trip.
        local = self.settings()
        protected = {"voice_remember", "voice_wake", "voice_auto", "voice_grants", "voice_patterns",
                     "voice_phrase_patterns", "voice_official", "voice_questions", "voice_review_log"}
        if local.get("voice_wake") == "yes":
            protected.update(("voice_mic", "voice_lang", "voice_model", "voice_threshold", "voice_pause", "voice_rules"))
        rows["prefs"] = [row for row in rows["prefs"] if row[0] not in protected]
        keep.update({k: local[k] for k in protected if k in local})
        with self.db:
            for table, fields in COLUMNS.items():
                self.db.execute(f"DELETE FROM {table}")
                params = ",".join("?" for _ in fields.split(","))
                self.db.executemany(f"INSERT INTO {table} ({fields}) VALUES ({params})", rows.get(table, []))
            self.db.executemany("INSERT OR REPLACE INTO prefs VALUES (?,?)", keep.items())
        self.prune()
        return previous

    def reminders(self):
        return self.db.execute("""SELECT id,text,due,repeat,pending,snooze FROM reminders
            ORDER BY pending IS NULL, COALESCE(pending,snooze,due),id""").fetchall()

    def schedule(self, title, when, repeat="once", ident=None):
        if not title.strip() or len(title) > 300 or repeat not in ("once", "daily", "weekly"):
            raise ValueError(tr("Enter a title (1–300 characters).", "عنوان ۱ تا ۳۰۰ نویسه‌ای وارد کن."))
        if when.tzinfo or when.year > 9998:
            raise ValueError(tr("Use local time.", "از زمان محلی استفاده کن."))
        with self.db:
            if ident is None:
                return self.db.execute("INSERT INTO reminders(text,due,repeat) VALUES (?,?,?)",
                                       (title.strip(), stamp(when), repeat)).lastrowid
            self.db.execute("UPDATE reminders SET text=?,due=?,repeat=?,pending=NULL,snooze=NULL WHERE id=?",
                            (title.strip(), stamp(when), repeat, ident))
            return ident

    def check_due(self, now=None):
        now = now or datetime.now()
        at = stamp(now)
        fired = []
        with self.db:
            rows = self.db.execute("""SELECT id,text,due,repeat,snooze FROM reminders
                WHERE (snooze IS NULL AND due<=?) OR snooze<=?""", (at, at)).fetchall()
            for ident, title, due, repeat, snooze in rows:
                if due and due <= at:
                    nxt = next_occurrence(datetime.fromisoformat(due), repeat, now)
                    due = stamp(nxt) if nxt else None
                self.db.execute("UPDATE reminders SET pending=?,due=?,snooze=NULL WHERE id=?", (at, due, ident))
                fired.append(title)
        return fired

    def acknowledge(self, ident, later=False, now=None):
        with self.db:
            if later:
                until = stamp((now or datetime.now()) + timedelta(minutes=10))
                self.db.execute("UPDATE reminders SET pending=NULL,snooze=? WHERE id=? AND pending IS NOT NULL",
                                (until, ident))
            else:
                self.db.execute("DELETE FROM reminders WHERE id=? AND pending IS NOT NULL AND due IS NULL", (ident,))
                self.db.execute("UPDATE reminders SET pending=NULL WHERE id=?", (ident,))

    def notes(self):
        return self.db.execute("SELECT id,text FROM notes ORDER BY id DESC").fetchall()

    def note(self, text, ident=None):
        if not 1 <= len(text.strip()) <= 1000:
            raise ValueError(tr("Enter a note of up to 1,000 characters.", "یادداشت تا ۱۰۰۰ نویسه وارد کن."))
        with self.db:
            if ident is None:
                return self.db.execute("INSERT INTO notes(text) VALUES (?)", (text.strip(),)).lastrowid
            self.db.execute("UPDATE notes SET text=? WHERE id=?", (text.strip(), ident))
            return ident

    def forget(self, table, ident):
        if table not in ("notes", "reminders", "activity"):
            raise ValueError(table)
        with self.db:
            self.db.execute(f"DELETE FROM {table} WHERE id=?", (ident,))

    def clear_history(self):
        with self.db:
            self.db.execute("DELETE FROM activity")

    def prune(self, now=None):
        days = int(self.settings()["retention"])
        cutoff = stamp((now or datetime.now()) - timedelta(days=days))
        with self.db:
            self.db.execute("DELETE FROM activity WHERE at < ?", (cutoff,))

    def record(self, action, now=None):
        if self.settings()["history"] != "yes" or action.kind not in ("exe", "link", "store", "web", "routine"):
            return
        # Never log raw queries, paths or ad-hoc URL hosts.
        if action.kind == "web":
            from .commands import SERVICES
            if action.label not in {labels[0] for labels, _, _ in SERVICES} | set(self.shortcuts()):
                return
        if any(c in action.label for c in ("/", "\\", ":", "?", "@")):
            return
        with self.db:
            self.db.execute("INSERT INTO activity(name,at) VALUES (?,?)", (action.label, stamp(now or datetime.now())))

    def history_rows(self):
        return self.db.execute("SELECT id,name,at FROM activity ORDER BY at DESC,id DESC LIMIT 300").fetchall()

    def suggestions(self):
        prefs = self.settings()
        if prefs["history"] != "yes" or prefs["habits"] != "yes":
            return []
        return self.db.execute("""SELECT name,count(*) FROM activity GROUP BY name
            HAVING count(*)>=3 ORDER BY count(*) DESC,max(at) DESC LIMIT 5""").fetchall()
