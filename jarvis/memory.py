"""Small, per-user store. No command log or transcript is collected."""
import hashlib
import json
import os
import zipfile
import sqlite3
from pathlib import Path

DEFAULTS = {"name": "دوست من", "title": "قربان", "browser": "chrome",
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
                        raise RuntimeError("خرابی پایگاه دادهٔ قدیمی")
                finally:
                    dest.close()
            finally:
                src.close()
            tmp.replace(target)
        finally:
            tmp.unlink(missing_ok=True)


class Memory:
    def __init__(self, path=None):
        if path is None:
            folder = data_dir()
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / "memory.sqlite3"
            migrate_legacy(path)
        self.db = sqlite3.connect(path)
        if self.db.execute("PRAGMA user_version").fetchone()[0] > 1:
            self.close()
            raise RuntimeError("نسخهٔ پایگاه داده جدیدتر از این برنامه است.")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS prefs(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS shortcuts(
            key TEXT PRIMARY KEY, kind TEXT NOT NULL, target TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS routines(key TEXT PRIMARY KEY, steps TEXT NOT NULL);
        PRAGMA user_version = 1;
        """)

    def settings(self):
        return {**DEFAULTS, **dict(self.db.execute("SELECT key,value FROM prefs"))}

    def save(self, **values):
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
