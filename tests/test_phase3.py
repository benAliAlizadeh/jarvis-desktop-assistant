import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timedelta
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from jarvis.commands import Planner, Action
from jarvis.memory import Memory
from jarvis.language import select
from jarvis.schedule import parse, stamp
from jarvis.ui import Window, configure

NOW = datetime(2026, 12, 31, 22, 25, 20)


class TimeExpressions(unittest.TestCase):
    def test_ambiguity(self):
        for text in ["ساعت ۸ یادم بنداز", "Remind me at 8 to read", "یادم بنداز ساعت ٨"]:
            self.assertTrue(parse(text, NOW).ambiguous)
        self.assertFalse(parse("remind me at 08:00 to read", NOW).ambiguous)

    def test_noon_and_midnight(self):
        for suffix, hour in [("pm", 12), ("am", 0)]:
            d = parse("Remind me at 12 " + suffix + " to read", NOW)
            self.assertEqual(d.when, datetime(2027, 1, 1, hour))

    def test_relative(self):
        for prompt in ["Remind me in 2 hours to walk", "۲ ساعت دیگه یادم بنداز که پیاده روی کنم",
                       "Remind me to walk in 2 hours"]:
            self.assertEqual(parse(prompt, NOW).when, NOW + timedelta(hours=2))

    def test_clock(self):
        self.assertEqual(parse("فردا ساعت ۸ شب یادم بنداز خرید", NOW).when, datetime(2027, 1, 1, 20))
        self.assertEqual(parse("Remind me to call Sam at 8 pm tomorrow", NOW).text, "call Sam")
        self.assertEqual(parse("هر روز ساعت ۱۰ صبح یادم بنداز ورزش", NOW).repeat, "daily")
        self.assertEqual(parse("remind me weekly at 09:00 to eat", NOW).repeat, "weekly")

    def test_invalid(self):
        for text in ["remind me at 23:69", "ساعت ۲۵ یادم بنداز", "remind me in 0 minutes to read"]:
            with self.assertRaises(ValueError):
                parse(text, NOW)


class ProfileTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.path = self.root/"profile.sqlite3"
        self.db = Memory(self.path)
        self.addCleanup(lambda: self.db.close())

    def restart(self):
        self.db.close()
        self.db = Memory(self.path)

    def test_migrate_once(self):
        self.db.save(name="Test")
        self.db.put("music", "alias", "spotify")
        self.db.save_routine("focus", ["open youtube"])
        self.db.db.executescript("DROP TABLE reminders; DROP TABLE notes; DROP TABLE activity; PRAGMA user_version=1;")
        self.restart()
        self.restart()
        self.assertEqual(self.db.settings()["name"], "Test")
        self.assertIn("music", self.db.shortcuts())
        self.assertIn("focus", self.db.routines())
        files = list(self.root.glob("jarvis-before-v2-*.sqlite3"))
        self.assertEqual(len(files), 1)
        backup = sqlite3.connect(files[0])
        self.assertEqual(backup.execute("PRAGMA user_version").fetchone(), (1,))
        backup.close()
        self.db.restore(files[0])
        self.assertIn("focus", self.db.routines())

    def test_one_shot_restart(self):
        item = self.db.schedule("buy bread", NOW)
        self.restart()
        self.assertEqual(self.db.check_due(NOW-timedelta(seconds=1)), [])
        self.assertEqual(self.db.check_due(NOW), ["buy bread"])
        self.restart()
        self.assertEqual(self.db.check_due(NOW + timedelta(minutes=20)), [])
        self.assertTrue(self.db.reminders()[0][4])
        self.db.acknowledge(item)
        self.assertFalse(self.db.reminders())

    def test_snooze(self):
        item = self.db.schedule("test", NOW)
        self.db.check_due(NOW)
        self.db.acknowledge(item, later=True, now=NOW)
        self.restart()
        self.assertFalse(self.db.check_due(NOW+timedelta(minutes=9)))
        self.assertEqual(self.db.check_due(NOW+timedelta(minutes=10)), ["test"])

    def test_repeats_catch_up_once(self):
        for repeat, days in [("daily", 1), ("weekly", 7)]:
            item = self.db.schedule("study", NOW, repeat)
            after = NOW + timedelta(days=21, hours=1)
            self.assertEqual(self.db.check_due(after), ["study"])
            self.assertFalse(self.db.check_due(after))
            self.db.acknowledge(item)
            self.assertEqual(self.db.reminders()[0][2], stamp(NOW+timedelta(days=21+days)))
            self.db.forget("reminders", item)

    def test_edit_pending(self):
        item = self.db.schedule("old", NOW)
        self.db.check_due(NOW)
        self.db.schedule("new", NOW+timedelta(minutes=30), "daily", item)
        self.assertIsNone(self.db.reminders()[0][4])
        self.assertEqual(self.db.reminders()[0][1], "new")

    def test_history_opt_in_and_redaction(self):
        app = Action("exe", "Editor", r"C:\my-secret\Editor.exe")
        self.db.record(app)
        self.assertEqual(self.db.history_rows(), [])
        self.db.save(history="yes")
        self.db.record(Action("search", "secret", "https://example.org/q"))
        self.db.record(Action("web", "example.org", "https://example.org/secret"))
        self.db.record(Action("folder", "private", "C:\\"))
        for _ in range(3):
            self.db.record(app)
        self.assertEqual(len(self.db.history_rows()), 3)
        self.assertNotIn("secret", str(self.db.history_rows()))
        self.assertFalse(self.db.suggestions())
        self.db.save(habits="yes")
        self.assertEqual(self.db.suggestions(), [("Editor", 3)])
        self.db.forget("activity", self.db.history_rows()[0][0])
        self.assertFalse(self.db.suggestions())
        self.db.clear_history()
        self.assertFalse(self.db.history_rows())

    def test_retention(self):
        self.db.save(history="yes", retention="7")
        self.db.record(Action("store", "Text"), NOW)
        self.db.prune(NOW+timedelta(days=6))
        self.assertTrue(self.db.history_rows())
        self.db.prune(NOW+timedelta(days=8))
        self.assertFalse(self.db.history_rows())

    def test_backup_restore_and_permissions(self):
        backup = self.root / "copy.sqlite3"
        self.db.save(controls="yes", language="fa", history="yes", name="Profile A")
        self.db.note("first note")
        self.db.schedule("test reminder", NOW)
        self.db.backup(backup)
        with self.assertRaises(FileExistsError):
            self.db.backup(backup)
        self.db.save(controls="no", language="en", history="no", name="Profile B")
        self.db.note("extra note")
        before = self.db.restore(backup)
        self.assertTrue(before.exists())
        self.assertEqual(self.db.settings()["name"], "Profile A")
        self.assertEqual(self.db.settings()["controls"], "no")
        self.assertEqual(self.db.settings()["history"], "no")
        self.assertEqual(self.db.settings()["language"], "en")
        self.assertEqual(len(self.db.notes()), 1)
        self.assertEqual(self.db.reminders()[0][1], "test reminder")
        self.db.restore(before)
        self.assertEqual(len(self.db.notes()), 2)

    def test_bad_snapshot_keeps_data(self):
        self.db.note("keep me")
        bad = self.root / "bad.sqlite3"
        self.db.backup(bad)
        other = sqlite3.connect(bad)
        other.execute("CREATE VIEW extra AS SELECT * FROM notes")
        other.close()
        with self.assertRaises(ValueError):
            self.db.restore(bad)
        self.assertEqual(self.db.notes()[0][1], "keep me")

    def test_bilingual_routing(self):
        engine = Planner(self.db)
        self.assertTrue(self.db.needs_language())
        for lang in ["en", "fa"]:
            self.db.save(language=lang)
            self.assertFalse(self.db.needs_language())
            for request in ["ساعت ۸ یادم بنداز", "remind me in 30 minutes to call"]:
                self.assertEqual(engine.plan(request).kind, "reminder")
            self.assertEqual(engine.plan("When I say music, open Spotify").label, "music")
            self.assertEqual(engine.plan("یوتیوب رو باز کن").target, engine.plan("open YouTube").target)


class OrganizerUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        configure(cls.app)

    def setUp(self):
        select("en")
        self.db = Memory(":memory:")
        self.db.save(language="en")
        self.w = Window(self.db, scan=False, demo=True)
        self.w.show()
        self.app.processEvents()

    def tearDown(self):
        self.w.close()
        self.db.close()
        self.app.processEvents()
        select("en")

    @patch("jarvis.organizer.QInputDialog.getItem", return_value=("PM", True))
    def test_ambiguous_prompt_and_review(self, choice):
        self.w.example("ساعت ۸ یادم بنداز کتاب بخونم")
        self.w.submit()
        choice.assert_called_once()
        self.assertFalse(self.db.reminders())
        self.assertEqual(self.w.when.dateTime().time().hour(), 20)
        self.assertEqual(self.w.subject.text(), "کتاب بخونم")
        self.w.save_reminder()
        self.assertEqual(len(self.db.reminders()), 1)

    def test_due_inbox(self):
        self.db.schedule("private", datetime.now()-timedelta(minutes=1))
        self.w.poll()
        self.assertTrue(self.w.alert.isVisible())
        self.assertNotIn("private", self.w.alert.text())
        self.w.open_inbox()
        self.w.finish_reminder()
        self.assertFalse(self.db.reminders())

    def test_note_editor(self):
        self.w.open_book(1)
        self.w.note_input.setText("remember")
        self.w.save_note()
        self.w.notebook.setCurrentRow(0)
        self.w.edit_note()
        self.w.note_input.setText("changed")
        self.w.save_note()
        self.assertEqual([n for _, n in self.db.notes()], ["changed"])

    @patch("jarvis.ui.windows.launch")
    def test_suggestion_does_not_launch(self, launch):
        self.db.save(history="yes", habits="yes")
        for _ in range(3):
            self.db.record(Action("web", "YouTube"))
        self.w.open_book(2)
        self.w.use_hint()
        launch.assert_not_called()
        self.assertEqual(self.w.entry.text(), "YouTube")

    def test_language_setting(self):
        self.assertEqual(self.w.nav.button(0).text(), "Assistant")
        self.w.lang.setCurrentIndex(self.w.lang.findData("fa"))
        self.w.save_prefs()
        self.assertEqual(self.db.settings()["language"], "fa")
        select("fa")
        other = Window(self.db, scan=False, demo=True)
        self.assertEqual(other.nav.button(0).text(), "دستیار")
        self.assertTrue(other.isRightToLeft())
        other.close()
