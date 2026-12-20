"""Local provider protocol and GUI integration tests using disposable loopback servers."""
import json
import os
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

from jarvis.chat import DEFAULT_MODEL
from jarvis.commands import Action
from jarvis.comparison import CompareDialog, LIGHT, PROMPTS, footprint, throughput
from jarvis.language import current, select
from jarvis.memory import Memory
from jarvis.studio import StudioStream, studio_models
from jarvis.ui import Window, configure

KEY = "qwen/qwen3-4b"


def encoded(data):
    return json.dumps(data, ensure_ascii=False).encode("utf-8")


def chunk(delta, reason=None):
    return b"data: " + encoded({"choices": [{"index": 0, "delta": delta, "finish_reason": reason}]}) + b"\r\n\r\n"


DONE = b"data: [DONE]\n\n"


def item(key=KEY, ids=("local-1",), **fields):
    return {"type": "llm", "format": "gguf", "key": key,
            "loaded_instances": [{"id": i} for i in ids], **fields}


class Protocol(unittest.TestCase):
    def test_inventory_excludes_nontext_remote_and_ambiguous(self):
        items = [item(), item("other", ()), item("test", type="embedding"), item("invalid", format=None),
                 item("a", remote=True), item("b", lm_link=True), item("c", cloud=True),
                 item("d:cloud"), item("e", loaded_instances=[{"id": "ok", "is_remote": True}]),
                 item("x"), item("x", remote=True), item("http://not-local"), item("z", ("bad id",))]
        self.assertEqual(studio_models({"models": items}), {KEY: ["local-1"], "other": []})

    def test_fragmented_sse_and_end_markers(self):
        stream = StudioStream()
        raw = (b": keepalive\n" + chunk({"role": "assistant", "reasoning_content": "hidden"}) +
               chunk({"content": "<thi"}) + chunk({"content": "nk>hidden</think>سلام"}) +
               chunk({"content": " دنیا!"}, "stop") + b'data: {"choices":[],"usage":{}}\n\n' + DONE)
        text = "".join(stream.feed(bytes([x])) for x in raw) + stream.feed(b"", True)
        self.assertEqual(text, "سلام دنیا!")
        self.assertFalse(stream.truncated)
        stream = StudioStream()
        stream.feed(chunk({"content": "partial"}, "length") + DONE, True)
        self.assertTrue(stream.truncated)

    def test_incomplete_tool_and_remote_responses_fail_closed(self):
        last = chunk({"content": "hello"}, "stop")
        for raw in (last, last + DONE + DONE, last + last + DONE, DONE, b"bad\n",
                    chunk({"content": "hi"}) + DONE, chunk({"content": "<think>hi"}, "stop") + DONE,
                    chunk({"tool_calls": [{}]}, "stop") + DONE, chunk({"remote": True}, "stop") + DONE,
                    chunk({"content": "text"}, "tool_calls") + DONE, b"data: " + b"x" * 65537):
            with self.assertRaises(ValueError):
                StudioStream().feed(raw, True)

    def test_measurements_do_not_infer_cpu_or_speed_from_missing_data(self):
        self.assertEqual(throughput({"eval_count": 12, "eval_duration": 1000000000}), "12.00 tok/s")
        for invalid in (0, None, -5, True, "10000", 10**100):
            self.assertEqual(throughput({"eval_count": 6, "eval_duration": invalid}), "—")
        self.assertIn("CPU", footprint({"size": 2**30, "size_vram": 0}))
        self.assertIn("GPU", footprint({"size": 2**30, "size_vram": 2**29}))
        self.assertNotIn("CPU", footprint({"size": 2**30}))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def record(self, body):
        self.server.calls.append((self.path, body, self.headers.get("Authorization")))

    def reply(self, payload, status=200):
        try:
            data = payload if isinstance(payload, bytes) else encoded(payload)
            self.send_response(status)
            if status == 302:
                self.send_header("Location", "/must-not-follow")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except ConnectionError:
            pass

    def do_GET(self):
        self.record(None)
        srv = self.server
        if srv.mode == "redirect":
            self.reply({}, 302)
        elif srv.mode == "auth" and not self.headers.get("Authorization"):
            self.reply({}, 401)
        elif self.path == "/api/v1/models":
            self.reply({"models": srv.models})
        elif self.path == "/api/tags":
            self.reply({"models": [{"name": x} for x in srv.tags]})
        elif self.path == "/api/ps":
            self.reply({"models": [{"name": x, "size": 2**30, "size_vram": 0} for x in srv.tags]})
        else:
            self.reply({}, 404)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.record(body)
        srv = self.server
        if self.path == "/api/v1/models/unload":
            self.reply({"instance_id": body["instance_id"]})
        elif self.path == "/v1/chat/completions":
            if body.get("response_format"):
                msg = {"intent": "calculator"}
                if srv.mode == "bad":
                    msg["args"] = "ignored"
                self.reply({"choices": [{"finish_reason": "stop",
                                        "message": {"role": "assistant", "content": json.dumps(msg)}}]})
                return
            if srv.mode == "slow":
                srv.release.wait(3)
            self.reply(chunk({"role": "assistant", "reasoning_content": "hidden"}) +
                       chunk({"content": "جواب"}) + chunk({}, "stop") + DONE)
        elif self.path == "/api/generate":
            self.reply({"done": True, "done_reason": "load"})
        elif self.path == "/api/chat":
            if srv.mode == "slow":
                srv.release.wait(3)
            self.reply({"message": {"content": "جواب تست"}, "eval_count": 16,
                        "eval_duration": 2000000000, "done": True, "done_reason": "stop"})
        else:
            self.reply({}, 404)


class Services(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        configure(cls.app)

    def server(self, path):
        srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        srv.mode, srv.calls, srv.tags, srv.models = "", [], [DEFAULT_MODEL, LIGHT], [item()]
        srv.release = threading.Event()
        threading.Thread(target=srv.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.addCleanup(srv.release.set)
        self.enterContext(patch(path, srv.server_port))
        return srv

    def setUp(self):
        self.addCleanup(select, current())
        select("fa")
        self.lm = self.server("jarvis.studio.PORT")
        self.ol = self.server("jarvis.ollama.PORT")
        self.db = Memory(":memory:")
        self.addCleanup(self.db.close)
        self.db.save(language="fa")
        self.w = Window(self.db, scan=False)
        self.addCleanup(self.w.close)
        self.w.show()
        self.app.processEvents()

    def wait(self, test):
        end = time.monotonic() + 7
        while not test() and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.008)
        self.assertTrue(test(), self.w.ai_state.text())

    def select_studio(self):
        w = self.w
        w.provider.setCurrentIndex(1)
        self.assertFalse(self.lm.calls or self.ol.calls)
        w.ai_toggle.click()
        self.wait(lambda: not w.ai.operation)
        self.assertEqual(w.models.currentData(), "")
        self.assertEqual(w.models.count(), 2)
        w.models.setCurrentIndex(1)
        w.pick_model()
        self.wait(lambda: not w.ai.operation)
        self.assertEqual(w.model, KEY)

    def test_models_are_explicit_and_switching_isolates_chats(self):
        w = self.w
        w.provider.setCurrentIndex(1)
        w.ai_toggle.click()
        self.wait(lambda: not w.ai.operation)
        w.entry.setText("یک سؤال برای آزمایش")
        w.ask_model()
        self.assertEqual(len(self.lm.calls), 1)
        self.assertFalse(w.question)
        w.models.setCurrentIndex(1)
        w.pick_model()
        self.wait(lambda: not w.ai.operation)
        w.keep.setCurrentIndex(0)
        w.ask_model()
        self.wait(lambda: not w.question)
        path, body, token = self.lm.calls[-1]
        self.assertEqual(path, "/v1/chat/completions")
        self.assertEqual(body["model"], "local-1")
        self.assertEqual(body["ttl"], 300)
        self.assertNotIn("tools", body)
        self.assertTrue(body["stream"])
        self.assertEqual(w.turns[0][1], "جواب")
        self.assertNotIn("hidden", w.dialogue.toPlainText())
        self.assertFalse(self.ol.calls)
        w.unload.click()
        self.wait(lambda: not w.ai.operation)
        self.assertEqual(self.lm.calls[-1][1], {"instance_id": "local-1"})
        w.provider.setCurrentIndex(0)
        self.wait(lambda: not w.ai.operation)
        self.assertEqual(w.model, DEFAULT_MODEL)
        self.assertFalse(w.turns or w.last_reply or w.dialogue.toPlainText())
        self.assertEqual(self.db.settings()["lm_model"], KEY)
        self.assertTrue(all("آزمایش" not in str(c) for c in self.ol.calls))
        w.provider.setCurrentIndex(1)
        self.wait(lambda: not w.ai.operation)
        self.assertEqual(w.model, KEY)
        self.assertEqual(self.db.settings()["ai_provider"], "studio")

    def test_studio_intent_needs_separate_approval(self):
        self.select_studio()
        w = self.w
        w.planner.apps["calculator"] = Action("exe", "Calculator", "calc.exe")
        w.entry.setText("یک ابزار برای محاسبات لازم دارم")
        with patch.object(w, "dispatch") as launch:
            w.suggest_btn.click()
            self.wait(lambda: not w.ai.operation)
            body = self.lm.calls[-1][1]
            self.assertEqual(body["response_format"]["type"], "json_schema")
            self.assertFalse(body["stream"])
            self.assertEqual(w.proposal[1].target, "calc.exe")
            w.reject.click()
            self.lm.mode = "bad"
            w.suggest_btn.click()
            self.wait(lambda: not w.ai.operation)
            self.assertFalse(w.proposal)
            launch.assert_not_called()

    def test_remote_removed_conflicting_or_redirected_model_gets_no_prompts(self):
        self.select_studio()
        w = self.w
        for mode, models in (("", [item(remote=True)]), ("", [item(ids=("a", "b"))]),
                             ("", []), ("redirect", [item()])):
            self.lm.mode, self.lm.models = mode, models
            w.entry.setText("یک سؤال برای بررسی مدل")
            w.ask_model()
            self.wait(lambda: not w.ai.operation)
            self.assertFalse(w.turns)
        self.assertFalse(self.ol.calls)
        self.assertTrue(all(path == "/api/v1/models" for path, _, _ in self.lm.calls))

    def test_token_is_session_only_and_never_crosses_services(self):
        w = self.w
        self.lm.mode = "auth"
        w.provider.setCurrentIndex(1)
        w.ai_toggle.click()
        self.wait(lambda: not w.ai.operation)
        self.assertIn("توکن", w.ai_state.text())
        with self.assertRaises(ValueError):
            w.ai.set_token("invalid\r\nvalue")
        with patch("jarvis.chat_ui.QInputDialog.getText", return_value=("test-session-only", True)):
            w.token_btn.click()
            self.wait(lambda: not w.ai.operation)
        self.assertEqual(self.lm.calls[-1][2], "Bearer test-session-only")
        self.assertNotIn("test-session-only", str(self.db.settings()))
        w.provider.setCurrentIndex(0)
        self.wait(lambda: not w.ai.operation)
        self.assertFalse(w.services["studio"].token)
        self.assertTrue(all(token is None for _, _, token in self.ol.calls))

    def test_switch_while_waiting_ignores_late_studio_response(self):
        self.select_studio()
        w = self.w
        self.lm.mode = "slow"
        w.entry.setText("یک سؤال قبل از تغییر سرویس")
        w.ask_model()
        self.wait(lambda: self.lm.calls[-1][0] == "/v1/chat/completions")
        w.provider.setCurrentIndex(0)
        self.lm.release.set()
        self.wait(lambda: not w.ai.operation)
        self.assertFalse(w.turns or w.question or w.retry_text or w.last_reply)
        self.assertFalse(w.services["studio"].operation)
        self.assertEqual(w.model, DEFAULT_MODEL)

    def test_missing_instance_uses_jit_and_unload_is_idempotent(self):
        self.lm.models = [item(ids=())]
        self.select_studio()
        self.w.entry.setText("سؤال آزمایشی")
        self.w.ask_model()
        self.wait(lambda: not self.w.ai.operation)
        self.assertEqual(self.lm.calls[-1][1]["model"], KEY)
        self.w.unload.click()
        self.wait(lambda: not self.w.ai.operation)
        self.assertEqual(self.lm.calls[-1][0], "/api/v1/models")

    def comparison(self):
        d = CompareDialog(self.w)
        self.addCleanup(d.close)
        self.assertEqual(d.layoutDirection(), self.w.layoutDirection())
        d.show()
        self.wait(lambda: not d.running)
        return d

    def test_compare_two_models_uses_fixed_prompts_and_records_real_response_fields(self):
        self.w.turns = [("private question", "private answer")]
        self.db.note("private note")
        d = self.comparison()
        self.assertEqual(d.cards[1].pick.currentData(), LIGHT)
        d.run_btn.click()
        self.wait(lambda: not d.running)
        chats = [b for path, b, _ in self.ol.calls if path == "/api/chat"]
        self.assertEqual([b["model"] for b in chats], [DEFAULT_MODEL] * 2 + [LIGHT] * 2)
        self.assertEqual([b["messages"][-1]["content"] for b in chats], list(PROMPTS) * 2)
        self.assertTrue(all(b["options"]["num_gpu"] == 0 and len(b["messages"]) == 2 for b in chats))
        self.assertNotIn("/no_think", chats[0]["messages"][0]["content"])
        self.assertIn("/no_think", chats[-1]["messages"][0]["content"])
        self.assertNotIn("private", str(self.ol.calls))
        self.assertEqual(d.progress.value(), 4)
        for card in d.cards:
            self.assertIn("CPU", card.place.text())
            self.assertIn("1.00 GiB", card.place.text())
            self.assertEqual(card.output.toPlainText().count("8.00 tok/s"), 2)
        self.assertTrue(d.copy_btn.isEnabled())
        self.assertFalse(self.lm.calls)

    def test_compare_single_model_stop_and_duplicate_selection(self):
        self.ol.tags = [DEFAULT_MODEL]
        d = self.comparison()
        d.cards[1].pick.setCurrentIndex(1)
        self.assertFalse(d.run_btn.isEnabled())
        d.cards[1].pick.setCurrentIndex(0)
        self.ol.mode = "slow"
        d.run_btn.click()
        self.wait(lambda: self.ol.calls[-1][0] == "/api/chat")
        d.stop_btn.click()
        self.ol.release.set()
        self.assertFalse(d.running or d.client.operation)
        self.assertTrue(d.run_btn.isEnabled())
        self.assertEqual(d.progress.maximum(), 2)
        self.assertEqual(self.db.settings()["ai_model"], DEFAULT_MODEL)

    def test_studio_restarts_with_same_model_and_no_token(self):
        self.select_studio()
        self.w.ai.set_token("example-only")
        self.w.close()
        self.assertFalse(self.w.ai.token)
        other = Window(self.db, scan=False)
        self.addCleanup(other.close)
        self.wait(lambda: not other.ai.operation)
        self.assertEqual(other.provider.currentData(), "studio")
        self.assertEqual(other.model, KEY)
        self.assertIsNone(self.lm.calls[-1][2])
        self.assertFalse(self.ol.calls)

    def test_model_disappears_during_comparison(self):
        d = self.comparison()
        self.ol.tags = [LIGHT]
        d.run_btn.click()
        self.wait(lambda: not d.running)
        self.assertTrue(d.incomplete)
        self.assertIn("ناقص", d.cards[0].place.text())
        chats = [b for path, b, _ in self.ol.calls if path == "/api/chat"]
        self.assertEqual([b["model"] for b in chats], [LIGHT, LIGHT])

    def test_voice_chat_with_studio_speaks_only_the_answer(self):
        self.select_studio()
        w = self.w
        w.audio_ready = True
        with patch.object(w, "launch_audio") as play, patch("jarvis.voice_ui.config.installed", return_value=True):
            w.transcript("چرا آسمان آبی است؟")
            play.assert_not_called()
            w.entry.returnPressed.emit()
            self.wait(lambda: not w.question)
            play.assert_called_once()
            self.assertEqual(play.call_args.args[0]["text"], "جواب")

    def test_studio_summary_and_private_note_are_isolated(self):
        self.select_studio()
        w = self.w
        w.turns = [("previous", "ordinary")]
        self.db.note("private note")
        w.summarize()
        self.wait(lambda: not w.ai.operation)
        self.assertIn("ordinary", str(self.lm.calls[-1][1]))
        self.assertNotIn("private note", str(self.lm.calls[-1][1]))
        w.entry.setText("یک سؤال")
        with patch("jarvis.chat_ui.QInputDialog.getItem", side_effect=lambda *args: (args[3][0], True)), \
                patch("jarvis.chat_ui.ask", return_value=True) as confirm:
            w.ask_with_note()
            self.wait(lambda: not w.ai.operation)
        self.assertIn("LM Studio", confirm.call_args.args[2])
        self.assertIn("private note", str(self.lm.calls[-1][1]))
        self.assertNotIn("ordinary", str(self.lm.calls[-1][1]))
        self.assertEqual(w.turns, [("previous", "ordinary")])
        self.assertFalse(self.ol.calls)
