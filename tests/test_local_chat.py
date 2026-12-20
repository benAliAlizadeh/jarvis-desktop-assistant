"""No external services. A loopback fixture streams real, fragmented HTTP responses into Qt."""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from jarvis.chat import AnswerStream, DEFAULT_MODEL, PERSIAN, chat_body, inventory, local_name
from jarvis.commands import Planner
from jarvis.language import current, select
from jarvis.memory import Memory
from jarvis.ui import Window, configure
from jarvis.voice_config import quick_action, spoken_answer


def frame(content, done=False, **extra):
    data = {"message": {"role": "assistant", "content": content}, "done": done, **extra}
    return (json.dumps(data, ensure_ascii=False) + "\n").encode("utf-8")


class Policy(unittest.TestCase):
    def test_local_models_only(self):
        for name in ["", None, "cloud", "deepseek:cloud", "abc:4b-cloud", "x-cloud:latest",
                     "a@cloud", "a:cloud-foo", "http://localhost/", "bad\nname", "../a"]:
            self.assertFalse(local_name(name), name)
        models = [{"name": x} for x in ("qwen3:4b", "a/b:latest", DEFAULT_MODEL, "abc:cloud")]
        models += [{"name": "local", "remote_host": "example.org"}, {"name": "a", "remote_model": "bb"},
                   {"name": "x", "model": "x:cloud"}, {"name": "vec", "capabilities": ["embedding"]}]
        self.assertEqual(inventory({"models": models}), [DEFAULT_MODEL, "a/b:latest", "qwen3:4b"])

    def test_bounded_history_and_prompt(self):
        turns = [(str(i), "a") for i in range(8)]
        body = chat_body(DEFAULT_MODEL, "کمک کن", turns, "en")
        self.assertEqual(body["messages"][0]["content"], PERSIAN)
        self.assertEqual(body["messages"][1]["content"], "4")
        self.assertEqual(len(body["messages"]), 10)
        self.assertTrue(body["stream"])
        self.assertNotIn("tools", body)
        self.assertEqual(body["keep_alive"], "30m")
        self.assertEqual(body["options"]["num_ctx"], 4096)
        self.assertEqual(len(chat_body(DEFAULT_MODEL, "x" * 2000, [("y" * 1500, "z")], "fa")["messages"]), 2)
        with self.assertRaises(ValueError):
            chat_body("abc:cloud", "?", [], "fa")

    def test_fragmented_utf8_and_thinking(self):
        data = (frame("سلا") + frame("م <th") + frame("ink>skip") + frame(" hidden</thi") +
                frame("nk>دوست ") + b'{"message":{"thinking":"ignored"},"done":false}\n' +
                frame("من", True).rstrip())
        stream = AnswerStream()
        chunks = [stream.feed(bytes([b])) for b in data]
        self.assertIn("سلا", chunks)
        chunks.append(stream.feed(b"", True))
        self.assertEqual("".join(chunks), "سلام دوست من")

    def test_malformed_partial_or_remote_stream(self):
        for data in [b"not json", b"{}", frame("partial"), frame("", True), b'{"error":"oops"}',
                     frame("abc", True, remote_host="remote"), frame("x" * 6001, True),
                     frame("ok", True) + frame("more", True), b"x" * 65537,
                     b'{"message":{"tool_calls":[1]},"done":true}']:
            with self.assertRaises(ValueError):
                AnswerStream().feed(data, True)

    def test_limited_response_and_literal_markup(self):
        stream = AnswerStream()
        self.assertEqual(stream.feed(frame("x < 2 & y > 3", True, done_reason="length"), True), "x < 2 & y > 3")
        self.assertTrue(stream.truncated)

    def test_local_greetings_and_priority(self):
        db = Memory(":memory:")
        self.addCleanup(db.close)
        p = Planner(db)
        for phrase in ("سلام، خوبی؟", "جارویس، حالت چطوره؟", "سلام جارویس چطوری؟", "صبح بخیر",
                       "Hello, how are you?", "مرسی"):
            self.assertEqual(p.plan(phrase).kind, "info")
            self.assertTrue(quick_action(phrase, p))
        for phrase in ("سلام، چرا دریا آبیه؟", "خوبی، سیستم رو خاموش کن", "آب چیه؟"):
            self.assertFalse(quick_action(phrase, p))
            self.assertEqual(p.plan(phrase).kind, "unknown")
        db.put("چطوری", "alias", "youtube")
        self.assertEqual(p.plan("چطوری").kind, "web")
        self.assertFalse(quick_action("چطوری", p))
        db.save_routine("مرسی", ["open youtube"])
        self.assertEqual(p.plan("مرسی").kind, "routine")

    def test_introductions_are_complete_requests_only(self):
        db = Memory(":memory:")
        self.addCleanup(db.close)
        db.save(name="نام آزمایشی")
        p = Planner(db)
        for phrase in ("سلام خوب هستی خودت شو معرفی کن", "جارویس، خودتو معرفی کن.",
                       "خودت را به فارسی معرفی کن", "سلام، خوبی؟ خودت رو معرفی کن",
                       "تو کی‌ای؟", "اسمت چیه؟", "چه کمکی می‌کنی؟"):
            response = p.plan(phrase)
            self.assertEqual(response.kind, "about", phrase)
            self.assertIn("من جارویس هستم", response.label)
            self.assertNotIn("نام آزمایشی", response.label)
            self.assertLessEqual(len(response.label), 105)
            self.assertFalse(quick_action(phrase, p))
        self.assertIn("خوبم", p.plan("سلام خوب هستی؟").label)
        self.assertIn("نام آزمایشی", p.plan("اسم من چیه؟").label)
        self.assertIn("I'm Jarvis", p.plan("Hello, introduce yourself!").label)
        self.assertEqual(p.plan("خودت را در یک جمله به فارسی معرفی کن").label.count("."), 1)
        for phrase in ("خودتو معرفی کن و درباره باران توضیح بده", "سلام، خوبی؟ چرا دریا آبیه؟",
                       "خودت رو به انگلیسی معرفی کن", "Who are you talking about?"):
            self.assertEqual(p.plan(phrase).kind, "unknown", phrase)
        db.put("خودتو معرفی کن", "alias", "youtube")
        self.assertEqual(p.plan("خودتو معرفی کن").kind, "web")
        db.save_routine("اسمت چیه", ["open gmail"])
        self.assertEqual(p.plan("اسمت چیه").kind, "routine")

    def test_restore_preserves_local_ai_choices(self):
        d = self.enterContext(tempfile.TemporaryDirectory())
        db = Memory(Path(d) / "profile.db")
        self.addCleanup(db.close)
        db.save(ai_enabled="yes", ai_model="other:4b")
        other = Path(d) / "old.db"
        db.backup(other)
        db.save(ai_enabled="no", ai_model=DEFAULT_MODEL)
        db.restore(other)
        self.assertEqual(db.settings()["ai_enabled"], "no")
        self.assertEqual(db.settings()["ai_model"], DEFAULT_MODEL)

    def test_voice_cleaning(self):
        self.assertEqual(spoken_answer("**خوبم** 😊 ~~~code~~~ https://example.org/"), "خوبم")
        self.assertLessEqual(len(spoken_answer("الف " * 1000)), 1800)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, data, status=200, headers=()):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        for key, value in headers:
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.server.calls.append((self.path, None))
        if self.server.mode == "redirect":
            self.reply(b"", 302, [("Location", "/no-redirect")])
        else:
            self.reply(json.dumps({"models": self.server.items}).encode())

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.calls.append((self.path, body))
        if self.path == "/api/generate":
            self.reply(b'{"done":true,"done_reason":"load"}')
            return
        if self.server.mode == "partial":
            self.reply(frame("unfinished"))
            return
        if self.server.mode == "reject":
            self.reply(b'{"error":"no"}', 400)
            return
        if self.server.mode == "content":
            self.reply(frame("Open YouTube\n<img src='http://example.invalid'>\n" + "متن " * 85, True))
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.end_headers()
        try:
            self.wfile.write(frame("سلام "))
            self.wfile.flush()
            self.server.release.wait(4)
            self.wfile.write(frame("رفیق!") + frame("", True, done_reason="stop"))
        except OSError:
            pass  # the user cancelled


class LocalChat(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        configure(cls.app)

    def setUp(self):
        self.addCleanup(select, current())
        select("fa")
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.srv.mode = ""
        self.srv.release = threading.Event()
        self.srv.items = [{"name": DEFAULT_MODEL}, {"name": "qwen3:4b"}, {"name": "x:cloud"}]
        self.srv.calls = []
        threading.Thread(target=self.srv.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.addCleanup(self.srv.release.set)
        self.enterContext(patch("jarvis.ollama.PORT", self.srv.server_port))
        self.db = Memory(":memory:")
        self.addCleanup(self.db.close)
        self.db.save(language="fa")
        self.enterContext(patch("jarvis.voice_ui.config.installed", return_value=True))
        self.enterContext(patch("jarvis.voice_ui.config.PYTHON")).is_file.return_value = True
        self.w = self.window()

    def window(self, demo=False):
        w = Window(self.db, scan=False, demo=demo)
        self.addCleanup(w.close)
        w.show()
        self.app.processEvents()
        return w

    def wait(self, test):
        limit = time.monotonic() + 5
        while not test() and time.monotonic() < limit:
            self.app.processEvents()
            time.sleep(0.005)
        self.assertTrue(test(), (self.w.ai_state.text(), self.srv.calls))

    def enable(self):
        self.w.ai_toggle.click()
        self.wait(lambda: not self.w.ai.operation)

    def send(self, question="چی می‌دونی؟"):
        self.w.entry.setText(question)
        self.w.submit()

    def test_off_demo_and_preload_after_restart(self):
        self.assertFalse(self.w.chat_enabled)
        self.assertEqual(self.srv.calls, [])
        self.enable()
        self.assertEqual([p for p, _ in self.srv.calls], ["/api/tags", "/api/generate"])
        body = self.srv.calls[-1][1]
        self.assertEqual(body["model"], DEFAULT_MODEL)
        self.assertEqual(body["keep_alive"], "30m")
        self.assertNotIn("prompt", body)
        self.assertEqual(self.w.models.count(), 2)
        self.w.close()
        demo = self.window(True)
        self.assertFalse(demo.chat_enabled)
        demo.close()
        other = self.window()
        self.wait(lambda: not other.ai.operation)
        self.assertEqual(len(self.srv.calls), 4)
        self.assertTrue(other.chat_enabled)
        self.assertFalse(other.v_replies.isChecked())

    def test_stream_display_history_persian_speech_and_clear(self):
        self.enable()
        w = self.w
        w.persian_speech.click()
        self.assertTrue(w.v_replies.isChecked())
        self.assertEqual(w.v_engine.currentData(), "fa")
        w.v_wake.setChecked(True)
        self.db.note("private note")
        with patch.object(w, "launch_audio") as play:
            self.send()
            self.wait(lambda: "سلام " in w.dialogue.toPlainText())
            self.assertTrue(w.question)
            self.assertFalse(w.later_wake.isActive())
            self.assertFalse(w.start_listen(False))
            play.assert_not_called()
            body = self.srv.calls[-1][1]
            self.assertEqual(self.srv.calls[-1][0], "/api/chat")
            self.assertTrue(body["stream"])
            self.assertEqual(body["keep_alive"], "30m")
            self.assertNotIn("private note", str(body))
            w.entry.setText("draft")
            self.srv.release.set()
            self.wait(lambda: not w.question)
            self.assertEqual(w.entry.text(), "draft")
            self.assertEqual(w.turns, [("چی می‌دونی؟", "سلام رفیق!")])
            play.assert_called_once()
            self.assertEqual(play.call_args.args[0]["text"], "سلام رفیق!")
            self.assertEqual(play.call_args.args[0]["engine"], "fa")
            w.mute_audio()
            self.assertFalse(w.persian_speech.isChecked())
            self.send("بیشتر بگو")
            self.wait(lambda: not w.question)
            messages = self.srv.calls[-1][1]["messages"]
            self.assertEqual([m["role"] for m in messages], ["system", "user", "assistant", "user"])
            self.assertEqual(play.call_count, 1)
            w.clear_chat()
            self.assertFalse(w.turns or w.dialogue.toPlainText())
            self.assertNotIn("چی می‌دونی", str(list(self.db.db.iterdump())))

    def test_greetings_commands_and_safe_question_button(self):
        self.enable()
        with patch.object(self.w, "dispatch", side_effect=lambda act, browser: act) as launch:
            self.send("سلام، خوبی؟")
            self.assertIn("خوبم", self.w.answer.text())
            self.send("Open YouTube")
            self.assertEqual(launch.call_count, 1)
            self.assertEqual(len(self.srv.calls), 2)
            self.srv.release.set()
            self.w.example("Open YouTube")
            self.w.ask_button.click()
            self.assertEqual(len(self.srv.calls), 2)
            self.assertEqual(self.w.entry.text(), "Open YouTube")
            self.assertIn("Enter", self.w.ai_badge.text())
            self.w.ask_button.click()
            self.wait(lambda: not self.w.question)
            self.assertEqual(launch.call_count, 1)
            self.assertEqual(self.srv.calls[-1][1]["messages"][-1]["content"], "Open YouTube")

    def test_local_profile_and_calculator_during_chat(self):
        from jarvis.commands import Action
        self.enterContext(patch("jarvis.ui.desktop.focus", return_value=False))
        self.enable()
        w = self.w
        self.db.save(name="نام آزمایشی")
        w.entry.setText("اسمم چیه؟")
        w.ask_button.click()
        self.assertIn("نام آزمایشی", w.answer.text())
        self.assertFalse(w.turns)
        w.planner.apps["calculator"] = Action("exe", "Calculator", "calc.exe")
        with patch.object(w, "dispatch", side_effect=lambda act, browser: act) as launch:
            w.entry.setText("ماشین حساب رو باز کن")
            w.ask_button.click()
            launch.assert_not_called()
            self.assertIn("Enter", w.ai_badge.text())
            w.entry.returnPressed.emit()
            self.assertEqual(launch.call_count, 1)
            self.assertEqual(launch.call_args.args[0].target, "calc.exe")
            self.send("ماشین‌حساب رو باز کن.")
            self.assertEqual(launch.call_count, 2)
            self.assertEqual(len(self.srv.calls), 2)

    def test_stop_and_late_data(self):
        self.enable()
        with patch.object(self.w, "voice_reply") as speak:
            self.send()
            self.wait(lambda: "سلام " in self.w.dialogue.toPlainText())
            QTest.keyClick(self.w.entry, Qt.Key_Escape)
            self.assertFalse(self.w.question)
            self.srv.release.set()
            QTest.qWait(50)
            self.assertNotIn("رفیق", self.w.dialogue.toPlainText())
            self.assertFalse(self.w.turns)
            speak.assert_not_called()
            self.w.retry_chat.click()
            self.wait(lambda: not self.w.question)
            self.assertEqual(len(self.w.turns), 1)

    def test_missing_remote_or_redirect_does_not_send_prompt(self):
        self.srv.items = [{"name": DEFAULT_MODEL, "remote_host": "untrusted"}]
        self.enable()
        self.send()
        self.wait(lambda: not self.w.question)
        self.srv.mode = "redirect"
        self.send("توضیح بده")
        self.wait(lambda: not self.w.question)
        self.assertEqual([p for p, _ in self.srv.calls], ["/api/tags"] * 3)
        self.assertFalse(self.w.turns)
        self.assertTrue(self.w.retry_text)

    def test_switch_model_and_disable(self):
        self.enable()
        w = self.w
        w.turns = [("x", "y")]
        w.models.setCurrentIndex(w.models.findData("qwen3:4b"))
        w.pick_model()
        self.wait(lambda: not w.ai.operation)
        self.assertEqual(self.srv.calls[-1][1]["model"], "qwen3:4b")
        self.assertFalse(w.turns)
        self.send()
        self.wait(lambda: "سلام " in w.dialogue.toPlainText())
        w.ai_toggle.click()
        self.assertFalse(w.question or w.ai.operation or w.dialogue.toPlainText())
        self.assertEqual(self.db.settings()["ai_enabled"], "no")
        self.assertEqual(self.db.settings()["ai_model"], "qwen3:4b")

    def test_untrusted_output_is_only_text(self):
        self.enable()
        self.srv.mode = "content"
        with patch.object(self.w, "dispatch") as launch:
            self.send()
            self.wait(lambda: not self.w.question)
            result = self.w.dialogue.toPlainText()
            self.assertIn("Open YouTube", result)
            self.assertIn("<img src=", result)
            self.assertGreater(len(result), 300)
            launch.assert_not_called()

    def test_timeout_mute_and_new_chat_ignore_late_results(self):
        self.enable()
        w = self.w
        with patch.object(w, "launch_audio") as play:
            w.persian_speech.click()
            self.send()
            self.wait(lambda: "سلام " in w.dialogue.toPlainText())
            w.ai.timeout()
            self.assertTrue(w.retry_text)
            w.mute_audio()
            w.clear_chat()
            self.assertFalse(w.question or w.turns or w.retry_text or w.ai.operation)
            self.srv.release.set()
            self.send()
            self.wait(lambda: not w.question)
            self.assertEqual(len(w.turns), 1)
            play.assert_not_called()

    def test_transcribed_question_waits_for_enter(self):
        self.enable()
        self.srv.release.set()
        w = self.w
        w.v_auto.setChecked(True)
        w.transcript("چرا آسمان آبی است؟")
        self.assertEqual(w.phase, "review")
        self.assertEqual(len(self.srv.calls), 2)
        w.submit()
        self.wait(lambda: not w.question)
        self.assertEqual(self.srv.calls[-1][1]["messages"][-1]["content"], "چرا آسمان آبی است")

    def test_spoken_intro_and_ask_ai_do_not_call_model(self):
        w = self.w
        self.send("خودتو معرفی کن")
        self.assertIn("من جارویس هستم", w.answer.text())
        self.assertFalse(w.entry.text())
        self.assertFalse(self.srv.calls)
        self.enable()
        w.v_auto.setChecked(True)
        w.persian_speech.click()
        text = "سلام خوب هستی خودت شو معرفی کن"
        with patch.object(w, "launch_audio") as speak, patch.object(w, "dispatch") as dispatch:
            w.transcript(text)
            self.assertEqual(w.phase, "review")
            self.assertEqual(w.entry.text(), text)
            speak.assert_not_called()
            w.entry.returnPressed.emit()
            answer = "سلام، خوبم، ممنون! من جارویس هستم، دستیار ویندوزت."
            self.assertIn(answer, w.dialogue.toPlainText())
            self.assertEqual(w.cards.currentWidget(), w.dialogue)
            self.assertEqual(speak.call_count, 1)
            self.assertIn(answer, speak.call_args.args[0]["text"])
            self.assertFalse(w.entry.text())
            w.entry.setText("اسمت چیه؟")
            w.ask_button.click()
            self.assertEqual(w.dialogue.toPlainText().count("من جارویس هستم"), 2)
            dispatch.assert_not_called()
            self.assertFalse(w.turns or w.question)
            self.assertEqual(len(self.srv.calls), 2)  # Inventory and warm-up only.
            w.clear_chat()
            self.assertFalse(w.dialogue.toPlainText())

    def test_broken_stream_never_opens_web_or_speaks(self):
        self.enable()
        with patch.object(self.w, "voice_reply") as speak, patch.object(self.w, "dispatch") as launch:
            for mode in ("partial", "reject"):
                self.srv.mode = mode
                self.send()
                self.wait(lambda: not self.w.question)
                self.assertFalse(self.w.turns)
                self.assertTrue(self.w.retry_text)
            speak.assert_not_called()
            launch.assert_not_called()
        self.send("سلام")
        self.assertIn("آماده", self.w.answer.text())
