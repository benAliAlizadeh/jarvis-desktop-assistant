"""Per-user SQLite storage. Activity recording is opt-in."""
from .language import tr
import hashlib
import json
import os
import zipfile
import sqlite3
from pathlib import Path
from .profile import Profile, SCHEMA, unique_backup, snapshot
from .chat import DEFAULT_MODEL
from . import personal

DEFAULTS = {**personal.DEFAULTS, "language": "en", "history": "no", "habits": "no", "retention": "30",
            "ai_provider": "ollama", "lm_model": "",
            "ai_enabled": "no", "ai_model": DEFAULT_MODEL, "ai_keep": "30m", "speech_mode": "voice",
            "voice_remember": "yes", "voice_auto": "yes", "voice_wake": "yes",
            "name": "", "title": "", "browser": "chrome",
            "engine": "google", "motion": "yes", "confirm": "no", "controls": "no", "hotkeys": "no"}


def data_dir():
    return Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local" / "share")) / "JarvisDesktop"


def migrate_legacy(target):
    """Copy a unique old profile only when the original updater left its release backup."""
    if target.exists():
        return
    matches = []
    for db in target.parent.parent.glob("Jarvis*/memory.sqlite3"):
        if db.is_symlink() or db.parent.is_symlink() or db.parent == target.parent:
            continue
        for backup in (db.parent / "backups").glob("Jarvis-0.1.0-*.zip"):
            try:
                with zipfile.ZipFile(backup) as archive:
                    if archive.getinfo("RELEASE.json").file_size > 8192:
                        continue
                    digest = hashlib.sha256(archive.read("RELEASE.json")).hexdigest()
                if digest == "b87a26f808e2c3b4de72cab9a6c45b4b48ac178b705f6a8c84e5e5635d9a3edf":
                    matches.append(db)
                    break
            except (OSError, zipfile.BadZipFile, KeyError):
                continue
    if len(matches) == 1:
        # Retain the original and install only a complete, healthy copy.
        tmp = target.with_suffix(".migrating")
        try:
            src = sqlite3.connect(matches[0].resolve().as_uri() + "?mode=ro", uri=True)
            try:
                dest = sqlite3.connect(tmp)
                try:
                    src.backup(dest)
                    if dest.execute("PRAGMA quick_check").fetchone() != ("ok",):
                        raise RuntimeError(tr("Damaged legacy database", "خرابی پایگاه دادهٔ قدیمی"))
                finally:
                    dest.close()
            finally:
                src.close()
            tmp.replace(target)
        finally:
            tmp.unlink(missing_ok=True)


class Memory(Profile):
    def __init__(self, path=None):
        if path is None:
            folder = data_dir()
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / "memory.sqlite3"
            migrate_legacy(path)
        self.path = None if str(path) == ":memory:" else Path(path)
        self.db = sqlite3.connect(path)
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        if version > 2:
            self.close()
            raise RuntimeError(tr("This profile requires a newer version of Jarvis.", "نسخهٔ پایگاه داده جدیدتر از این برنامه است."))
        if self.path and version == 1:
            snapshot(self.db, unique_backup(self.path, "before-v2"))
        self.db.executescript("""
        BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS prefs(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS shortcuts(
            key TEXT PRIMARY KEY, kind TEXT NOT NULL, target TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS routines(key TEXT PRIMARY KEY, steps TEXT NOT NULL);
        """ + SCHEMA + "PRAGMA user_version = 2; COMMIT;")
        self.prune()

    def needs_language(self):
        return not self.db.execute("SELECT 1 FROM prefs WHERE key='language'").fetchone()

    def settings(self):
        saved = dict(self.db.execute("SELECT key,value FROM prefs"))
        return {**DEFAULTS, **{k: v for k, v in saved.items() if k not in personal.DEFAULTS or personal.valid(k, v)}}

    def save(self, **values):
        if any(k in personal.DEFAULTS and not personal.valid(k, v) for k, v in values.items()):
            raise ValueError("Invalid personal settings")
        with self.db:
            self.db.executemany("INSERT OR REPLACE INTO prefs VALUES (?,?)", values.items())

    def shortcuts(self):
        return {k: (kind, target) for k, kind, target in
                self.db.execute("SELECT key,kind,target FROM shortcuts ORDER BY key")}

    def put(self, key, kind, target):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO shortcuts VALUES (?,?,?)", (key, kind, target))

    def delete(self, key):
        with self.db:
            self.db.execute("DELETE FROM shortcuts WHERE key=?", (key,))

    def routines(self):
        return {k: json.loads(steps) for k, steps in
                self.db.execute("SELECT key,steps FROM routines ORDER BY key")}

    def save_routine(self, name, steps):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO routines VALUES (?,?)",
                            (name, json.dumps(steps, ensure_ascii=False)))

    def remove_routine(self, name):
        with self.db:
            self.db.execute("DELETE FROM routines WHERE key=?", (name,))

    def close(self):
        self.db.close()
