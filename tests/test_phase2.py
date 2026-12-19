import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from jarvis.commands import Planner, Action
from jarvis.memory import Memory
from jarvis.routines import compile_steps, validate_name, preview
from jarvis.ui import Window, configure
from tools.check_ollama import available
from tools.export_public import export
from tools.update import write_manifest


class Planning(unittest.TestCase):
    def setUp(self):
        self.db = Memory(":memory:")
        self.addCleanup(self.db.close)
        self.p = Planner(self.db, {"google chrome": Action("exe", "Chrome", r"C:\Chrome\chrome.exe")})

    def test_persian_wait(self):
        steps = compile_steps(["کروم رو باز کن", "مکث ۲ ثانیه", "تلگرام رو بیار"], self.p)
        self.assertEqual(steps[1].seconds, 2)
        self.assertIn("chrome.exe", preview(steps))
        self.assertEqual(steps[2].action.kind, "web")

    def test_reject_unknown_sensitive_or_recursive_steps(self):
        self.db.save_routine("کار", ["یوتیوب"])
        for line in ["مکث ۰", "مکث ۶۱", "کروم رو ببند", "shutdown computer",
                     "سیستم رو خاموش کن", "کار", "foo.cmd /C foo", "یوتیوبب", "برنامه ناشناخته"]:
            with self.subTest(line=line), self.assertRaises(ValueError):
                compile_steps(["جیمیل", line], self.p)
        with self.assertRaises(ValueError):
            compile_steps(["جیمیل"] * 21, self.p)

    def test_control_parsing(self):
        for prompt, expected in [("کروم رو ببند", "close"), ("وضعیت سیستم چطوره؟", "status"),
                                 ("صدا رو کم کن", "down"), ("قطع و وصل صدا", "mute"),
                                 ("سیستم رو خاموش کن", "shutdown"), ("close unknown", "info")]:
            self.assertEqual(self.p.plan(prompt).kind, expected)

    def test_names(self):
        self.assertEqual(validate_name("برو سر کار", self.p), "برو سر کار")
        self.db.save_routine("برو سر کار", ["کروم"])
        self.assertEqual(self.p.plan("جارویس، برو سر کار").kind, "routine")
        for name in ["سلام", "سیستم رو خاموش کن", "یوتیوب", ""]:
            with self.assertRaises(ValueError):
                validate_name(name, self.p)

    def test_memory_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "profile"
            first = Memory(path)
            first.save_routine("شروع", ["یوتیوب"])
            first.close()
            second = Memory(path)
            self.assertEqual(second.routines()["شروع"], ["یوتیوب"])
            second.remove_routine("شروع")
            self.assertEqual(second.routines(), {})
            second.close()

    @patch("tools.check_ollama.http.client.HTTPConnection")
    def test_diagnostic(self, connect):
        reply = connect.return_value.getresponse.return_value
        reply.status = 200
        reply.read.return_value = json.dumps({"models": [{"name": "qwen3:4b"},
                                                          {"name": "remote", "remote_host": "cloud"}]}).encode()
        self.assertEqual(available(), {"qwen3:4b"})
        connect.assert_called_once_with("127.0.0.1", 11434, timeout=3)
        connect.return_value.request.assert_called_once_with("GET", "/api/tags")
        reply.status = 302
        with self.assertRaises(ValueError):
            available()

    def test_public_export_excludes_untracked(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "source"
            root.mkdir()
            for name in ["memory.sqlite3", "upgrade.patch", ".env", "mine.txt", "account.pem"]:
                (root / name).write_text("private")
            (root / "VERSION").write_text("0.2.0\n")
            write_manifest(root, ["VERSION"])
            destination = export(root)
            self.assertEqual({f.name for f in destination.iterdir()}, {"VERSION", "RELEASE.json"})
            with self.assertRaises(FileExistsError):
                export(root)


class FlowUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        configure(cls.app)

    def setUp(self):
        self.db = Memory(":memory:")
        self.win = Window(self.db, scan=False)
        self.win.show()
        self.app.processEvents()

    def tearDown(self):
        self.win.close()
        self.db.close()
        self.app.processEvents()

    @patch("jarvis.ui.ask", return_value=True)
    @patch("jarvis.ui.windows.launch", side_effect=lambda a, b: a)
    def test_cancel_during_wait(self, launch, confirm):
        self.win.start_flow(["جیمیل", "مکث ۲", "یوتیوب"])
        self.win.tick_flow()
        self.win.tick_flow()
        self.win.stop_flow()
        self.win.tick_flow()
        launch.assert_called_once()
        self.assertFalse(self.win.step_timer.isActive())

    @patch("jarvis.ui.ask", return_value=True)
    @patch("jarvis.ui.windows.launch", side_effect=lambda a, b: a)
    def test_execute_saved(self, launch, confirm):
        self.win.flow_name.setText("شروع کار")
        self.win.body.setPlainText("جیمیل\nیوتیوب")
        self.win.save_flow()
        self.win.example("شروع کار")
        self.win.submit()
        for _ in range(3):
            self.win.tick_flow()
        self.assertEqual([c.args[0].label for c in launch.call_args_list], ["Gmail", "YouTube"])
        self.assertFalse(self.win.active)

    @patch("jarvis.ui.ask", return_value=True)
    @patch("jarvis.ui.windows.launch", side_effect=OSError("test"))
    def test_stop_on_error(self, launch, confirm):
        self.win.start_flow(["جیمیل", "یوتیوب"])
        self.win.tick_flow()
        self.win.tick_flow()
        launch.assert_called_once()
        self.assertFalse(self.win.active)

    @patch("jarvis.ui.ask", return_value=False)
    @patch("jarvis.ui.desktop.control")
    def test_reject_shutdown(self, control, confirm):
        self.db.save(controls="yes")
        self.win.example("سیستم رو خاموش کن")
        self.win.submit()
        confirm.assert_called_once()
        control.assert_not_called()

    @patch("jarvis.ui.QMessageBox.information")
    @patch("jarvis.ui.desktop.control")
    def test_permissions(self, control, info):
        self.win.example("صدا رو کم کن")
        self.win.submit()
        control.assert_not_called()
        info.assert_called_once()
        self.db.save(controls="yes")
        self.win.submit()
        control.assert_called_once_with("down", "", None)

    @patch("jarvis.ui.desktop.focus", return_value=True)
    @patch("jarvis.ui.windows.launch")
    def test_focus(self, launch, focus):
        self.win.planner.apps = {"google chrome": Action("exe", "Chrome", r"C:\Chrome\chrome.exe")}
        self.win.example("کروم رو باز کن")
        self.win.submit()
        focus.assert_called_once()
        launch.assert_not_called()

    @patch("jarvis.ui.ask", return_value=True)
    @patch("jarvis.ui.windows.launch")
    @patch("jarvis.ui.desktop.control")
    def test_demo_never_dispatches(self, control, launch, ask):
        self.win.demo = True
        self.win.start_flow(["یوتیوب", "صدا رو کم کن"])
        self.win.tick_flow()
        self.win.tick_flow()
        self.win.run_control(Action("shutdown", "shutdown"))
        launch.assert_not_called()
        control.assert_not_called()
