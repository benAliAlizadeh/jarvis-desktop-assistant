"""Headless acceptance checks for local personalization, sleep and screen changes."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch, MagicMock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from jarvis import personal
from jarvis.chat import chat_body, ENGLISH
from jarvis.commands import Planner
from jarvis.language import current, select
from jarvis.memory import Memory
from jarvis.orb import STATES, anchor, locate, caption
from jarvis.personal_ui import RenderCheck
from jarvis.ui import Window, configure
from jarvis.voice_config import quick_action


class PersonalData(unittest.TestCase):
    def setUp(self):
        self.db = Memory(":memory:")
        self.addCleanup(self.db.close)
        self.planner = Planner(self.db)

    def test_profile_and_custom_address_do_not_rename_the_user(self):
        self.db.save(name="نام تست", title="مدیر", assistant_name="نوا", welcome="سلام {name}، من {assistant} هستم")
        for text in ("سلام", "سلام نوا", "نوا، سلام"):
            self.assertEqual(self.planner.plan(text).label, "سلام مدیر، من نوا هستم")
        for text in ("سلام نوا خودتو معرفی کن", "نوا، اسمت چیه؟", "جارویس، خودتو معرفی کن"):
            self.assertIn("من نوا هستم", self.planner.plan(text).label)
        self.assertIn("نام تست", self.planner.plan("اسم من چیه").label)
        self.assertEqual(self.planner.plan("نوا، یوتیوب رو باز کن").kind, "web")
        self.assertNotEqual(self.planner.plan("نوا سیستم رو خاموش کن").kind, "shutdown")
        self.assertFalse(quick_action("نوا، سیستم رو خاموش کن", self.planner))
        self.db.save_routine("نوا کار", ["open youtube"])
        self.assertEqual(self.planner.plan("نوا کار").kind, "routine")

    def test_ordinary_local_chat_gets_only_display_identity_and_style(self):
        self.db.save(assistant_name="Nova", address_style="formal", name="PrivateName", title="PrivateTitle",
                     welcome="PrivateWelcome", humor="yes")
        prefs = self.db.settings()
        model = "qwen3:4b-instruct"
        default = chat_body(model, "example", [], "en")
        self.assertEqual(default["messages"][0]["content"], ENGLISH)
        for language, term in [("en", "formal"), ("fa", "رسمی")]:
            body = chat_body(model, "example", [], language, persona=prefs)
            system = body["messages"][0]["content"]
            self.assertIn("Nova", system)
            self.assertIn(term, system)
            self.assertNotIn("Private", str(body))
            self.assertEqual(body["messages"][1:], default["messages"][1:])
        self.assertIn("I am Nova", self.planner.plan("Nova, who are you?").label)
        self.db.save(address_style="brief", welcome="", title="")
        self.assertEqual(self.planner.plan("How are you?").label, "Well, thanks!")
        self.assertIn("coffee", self.planner.plan("Hello").label)
        self.db.save(welcome="{assistant} {name} {unknown} {name.upper()}")
        self.assertEqual(self.planner.plan("Hello").label, "Nova PrivateName {unknown} {name.upper()}")

    def test_bounds_and_old_database_defaults(self):
        for key, value in (("ring_color", "#fff;"), ("ring_size", "20000"), ("ring_opacity", "0"),
                           ("power_mode", "invalid"), ("assistant_name", "a\nb"), ("welcome", "\u202e"),
                           ("start_view", "login"), ("ring_x", "-1"), ("ring_y", "10001"), ("humor", "0")):
            with self.assertRaises(ValueError):
                self.db.save(**{key: value})
            self.db.db.execute("INSERT OR REPLACE INTO prefs VALUES (?,?)", (key, value))
            self.assertEqual(self.db.settings()[key], personal.DEFAULTS[key])
        self.db.save(name="local", title="test")
        self.assertTrue(self.db.needs_language())
        self.assertEqual(self.db.settings()["start_view"], "assistant")

    def test_snapshot_round_trip_and_invalid_snapshot_rejection(self):
        with TemporaryDirectory() as folder:
            p = Path(folder)
            db = Memory(p / "current.sqlite3")
            try:
                db.save(assistant_name="Iris", power_mode="battery", ring_x="431", ring_y="50",
                        ring_screen=r"\\.\DISPLAY2", start_view="dashboard")
                db.backup(p / "backup.sqlite3")
                db.save(assistant_name="Nova", power_mode="normal", controls="no")
                db.restore(p / "backup.sqlite3")
                s = db.settings()
                self.assertEqual([s[k] for k in ("assistant_name", "power_mode", "ring_x", "start_view", "controls")],
                                 ["Iris", "battery", "431", "dashboard", "no"])
                db.db.execute("UPDATE prefs SET value='1' WHERE key='ring_x'")
                db.db.execute("UPDATE prefs SET value='-5' WHERE key='ring_y'")
                db.db.commit()
                db.backup(p / "bad.sqlite3")
                db.save(ring_y="625")
                with self.assertRaises(ValueError):
                    db.restore(p / "bad.sqlite3")
                self.assertEqual(db.settings()["ring_y"], "625")
            finally:
                db.close()

    def test_screen_coordinates_follow_available_work_area_and_dpi_changes(self):
        def screen(name, rect):
            s = MagicMock()
            s.name.return_value = name
            s.availableGeometry.return_value = rect
            return s
        a = screen("Main", QRect(0, 0, 1280, 700))
        b = screen("Left", QRect(-1920, -225, 1920, 1040))
        screens = [a, b]
        prefs = anchor(screens, QPoint(-1700, -40), 88)
        self.assertEqual(prefs["ring_screen"], "Left")
        self.assertEqual(locate(screens, a, prefs, 88), QPoint(-1700, -40))
        b.availableGeometry.return_value = QRect(-1280, -100, 1280, 680)
        for available, expected in ((screens, b), ([a], a)):
            pos = locate(available, a, prefs, 180)
            self.assertTrue(expected.availableGeometry().contains(QRect(pos.x(), pos.y(), 180, 180)))
        snapped = anchor(screens, QPoint(-9900, 9000), 112)
        self.assertEqual(locate(screens, a, snapped, 112), QPoint(-1280, 468))


class Appearance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        configure(cls.app)

    def setUp(self):
        self.addCleanup(select, current())
        select("en")
        self.db = Memory(":memory:")
        self.addCleanup(self.db.close)
        self.w = Window(self.db, scan=False)
        self.addCleanup(self.w.close)
        self.w.present()
        self.app.processEvents()

    def test_draft_preview_save_and_reset(self):
        w = self.w
        w.personalize()
        w.name.setText("User")
        w.title.setText("Captain")
        w.assistant_name.setText("Nova")
        w.welcome.setText("Welcome {name} from {assistant}")
        self.assertEqual(w.hello_preview.text(), "Welcome Captain from Nova")
        w.settings_tabs.setCurrentIndex(2)
        w.ring_size.setValue(128)
        w.ring_opacity.setValue(68)
        w.power.setCurrentIndex(1)
        w.ring_color = "#bbaaff"
        w.update_preview()
        self.assertEqual(w.preview_ring.width(), 128)
        self.assertEqual(w.mini.width(), 88)
        self.assertEqual(self.db.settings()["assistant_name"], "")
        w.save_prefs()
        self.assertEqual(w.greeting.text(), w.hello_preview.text())
        self.assertEqual(w.mini.width(), 128)
        self.assertEqual(w.mini.timer.interval(), 125)
        self.assertEqual(w.mini.alpha, .68)
        self.assertEqual(w.orb.accent, "#bbaaff")
        self.assertEqual(w.dash_name.text(), "Nova")
        w.show_mini()
        w.mini.move(10, 15)
        w.mini.dropped.emit()
        self.assertTrue(self.db.settings()["ring_x"])
        w.show_main()
        w.show_mini()
        self.assertEqual(w.mini.pos(), QPoint(10, 15))
        w.show_main()
        w.ring_defaults()
        w.save_prefs()
        self.assertEqual(self.db.settings()["ring_x"], "")
        self.assertEqual(w.mini.width(), 88)

    def test_invalid_name_does_not_commit_other_fields(self):
        self.w.name.setText("new")
        self.w.assistant_name.setText("invalid<>")
        self.w.save_prefs()
        self.assertEqual(self.db.settings()["name"], "")
        self.assertTrue(self.w.prefs_message.text())

    def test_preview_is_visual_only_and_does_not_keep_ticking_when_hidden(self):
        w = self.w
        w.go(2)
        w.settings_tabs.setCurrentIndex(2)
        with patch.object(w, "launch_audio") as audio, patch.object(w.ai, "start") as model:
            for i, state in enumerate(STATES):
                w.preview_state.setCurrentIndex(i)
                self.assertEqual(w.preview_ring.state, state)
                self.assertFalse(w.preview_ring.grab().isNull())
                self.assertEqual(w.activity, "idle")
                self.assertTrue(caption(state))
            self.assertFalse(audio.called or model.called)
        w.preview_state.setCurrentIndex(w.preview_state.findData("speaking"))
        self.assertTrue(w.preview_ring.timer.isActive())
        w.power.setCurrentIndex(w.power.findData("game"))
        self.assertFalse(w.preview_ring.timer.isActive())
        w.power.setCurrentIndex(w.power.findData("normal"))
        self.assertTrue(w.preview_ring.timer.isActive())
        w.go(0)
        self.assertFalse(w.preview_ring.timer.isActive())

    def test_activity_events_and_hidden_state(self):
        w = self.w
        for phase, expected in (("armed", "armed"), ("listening", "listening"), ("decoding", "thinking"),
                                ("speaking", "speaking"), ("idle", "idle")):
            w.set_phase(phase)
            self.assertEqual(w.activity, expected)
            self.assertEqual(w.dash_ring.state, expected)
            self.assertFalse(w.dash_ring.timer.isActive())
        w.question = "local request"
        w.show_chat()
        self.assertEqual(w.activity, "thinking")
        self.assertTrue(w.activity_ring.timer.isActive())
        w.show_mini()
        self.assertFalse(w.activity_ring.timer.isActive())
        self.assertTrue(w.mini.timer.isActive())
        w.show_main()
        self.assertFalse(w.mini.timer.isActive())
        w.question = ""
        w.active = True
        w.sync_state()
        self.assertEqual(w.activity, "running")
        w.active = False
        w.chat_enabled = True
        w.ai.offline = True
        w.update_controls()
        self.assertEqual(w.activity, "idle")
        w.say("sample error", True)
        self.assertEqual(w.activity, "error")
        w.state_timer.stop()
        w.go(7)
        w.sync_state()
        self.assertEqual(w.activity, "offline")
        w.chat_enabled = False
        w.update_controls()
        self.assertEqual(w.activity, "idle")

    def test_sleep_stops_voice_blocks_submission_and_requires_manual_wake(self):
        w = self.w
        w.v_wake.setChecked(True)
        w.v_auto.setChecked(True)
        w.later_wake.start()
        w.audio = MagicMock()
        audio = w.audio
        w.op = "wake"
        w.set_phase("armed")
        w.toggle_sleep()
        self.assertTrue(w.asleep)
        self.assertFalse(w.v_wake.isChecked() or w.v_auto.isChecked() or w.later_wake.isActive())
        audio.kill.assert_called_once()
        self.assertEqual(w.activity, "sleep")
        self.assertTrue(w.due_timer.isActive())
        self.assertFalse(w.start_listen(False))
        w.show_main()
        self.assertEqual(w.pages.currentIndex(), 8)
        with patch.object(w, "dispatch") as launch, patch.object(w, "launch_audio") as speech:
            w.entry.setText("open youtube")
            w.submit()
            w.voice_reply("example", test=True)
            QTest.keyClick(w, Qt.Key_F8)
            launch.assert_not_called()
            speech.assert_not_called()
        w.sleep_btn.click()
        self.assertFalse(w.asleep or w.v_wake.isChecked() or w.v_auto.isChecked())
        self.assertEqual(w.entry.text(), "open youtube")
        self.assertEqual(w.activity, "idle")
        w.question = "busy"
        w.toggle_sleep()
        self.assertFalse(w.asleep)
        w.question = ""

    def test_dashboard_and_start_modes(self):
        w = self.w
        self.db.put("music", "alias", "spotify")
        self.db.save_routine("work", ["open youtube"])
        self.db.save(start_view="dashboard")
        w.present()
        self.assertEqual(w.pages.currentIndex(), 8)
        self.assertEqual([n.text() for n, _ in w.dash_counts], ["0", "1", "1"])
        w.dash_links[2].click()
        self.assertEqual(w.pages.currentIndex(), 3)
        self.db.save(start_view="ring")
        w.present()
        self.assertTrue(w.mini.isVisible())
        w.mini.clicked.emit()
        self.assertTrue(w.isVisible())
        self.db.save(start_view="hidden")
        with patch("jarvis.ui.QSystemTrayIcon.isSystemTrayAvailable", return_value=False):
            w.present()
            self.assertTrue(w.isVisible())

    def test_comparison_is_session_only_and_stops_on_close(self):
        w = self.w
        original = self.db.settings()
        dialog = RenderCheck(w)
        dialog.show()
        self.app.processEvents()
        self.assertTrue(dialog.delay.isActive())
        self.assertEqual(dialog.sample.timer.interval(), 42)
        dialog.advance()
        self.assertEqual(dialog.sample.timer.interval(), 125)
        dialog.advance()
        self.assertFalse(dialog.sample.timer.isActive())
        dialog.reject()
        self.assertFalse(dialog.delay.isActive())
        self.assertEqual(self.db.settings(), original)
