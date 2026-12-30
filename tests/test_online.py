"""Online functionality with no outside services, real credentials or audio devices."""
import ctypes as c
from datetime import date
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QTimer, Qt
from PySide6.QtNetwork import QNetworkReply, QNetworkRequest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QPlainTextEdit

from jarvis import cloud_keys
from jarvis.cloud_api import (Blocked, MAX_AUDIO, MAX_JSON, Profile, SERVICES,
                              TASKS, payload, response_text, validate_key)
from jarvis.cloud_budget import Budget, UNIT, dollars, money
from jarvis.cloud_net import request_for
from jarvis.cloud_player import as_wave
from jarvis.cloud_ui import CloudDialog, preview
from jarvis.language import current, select
from jarvis.memory import Memory
from jarvis.ui import Window, configure

FAKE = "unusable-example-value"
TEXT = "یک متن آزمایشی کوتاه"
CHAT = {"choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": TEXT}}]}
SPEECH = Profile("eleven", "voice-model", voice="test_voice")
CUSTOM = "https://example.invalid/v1/chat/completions"


def encoded(value):
    return json.dumps(value, ensure_ascii=False).encode("utf-8")


def populate(b):
    first = b.save_model(Profile("openai", "demo"), UNIT, 2 * UNIT)
    second = b.save_model(Profile("groq", "test"), UNIT, UNIT)
    speech = b.save_model(SPEECH, 500000, 0)
    b.save_route("ask", first, second)
    b.save_route("speech", speech, None)
    b.set_limits(UNIT, 2 * UNIT)
    for account in ("openai", "groq", "eleven"):
        b.set_credit(account, UNIT)
    return first, second, speech


class ProviderTests(unittest.TestCase):
    def test_destinations_headers_and_shapes(self):
        hosts = {"openai": "api.openai.com", "claude": "api.anthropic.com",
                 "gemini": "generativelanguage.googleapis.com", "deepseek": "api.deepseek.com",
                 "grok": "api.grok.com", "groq": "api.groq.com", "mistral": "api.mistral.ai",
                 "router": "openrouter.ai", "custom": "example.invalid", "eleven": "api.elevenlabs.io"}
        self.assertEqual(set(hosts), set(SERVICES))
        for service in SERVICES:
            with self.subTest(service=service):
                model = "vendor/model" if service == "router" else "demo"
                p = SPEECH if service == "eleven" else Profile(service, model, CUSTOM if service == "custom" else "")
                req = request_for(p, FAKE)
                self.assertEqual(req.url().host(), hosts[service])
                self.assertEqual(req.url().scheme(), "https")
                self.assertNotIn(FAKE, p.url)
                self.assertEqual(req.attribute(QNetworkRequest.RedirectPolicyAttribute),
                                 QNetworkRequest.ManualRedirectPolicy)
                for attr in (QNetworkRequest.CookieLoadControlAttribute, QNetworkRequest.CookieSaveControlAttribute,
                             QNetworkRequest.AuthenticationReuseAttribute):
                    self.assertEqual(req.attribute(attr), QNetworkRequest.Manual)
                header = {"eleven": "xi-api-key", "claude": "x-api-key", "gemini": "x-goog-api-key"}.get(
                    service, "Authorization")
                self.assertIn(FAKE.encode(), bytes(req.rawHeader(header)))
                body = payload(p, "speech" if p == SPEECH else "summary", TEXT)
                self.assertNotIn(FAKE.encode(), body)
                self.assertIn(TEXT.encode(), body)
                data = json.loads(body)
                if p == SPEECH:
                    self.assertEqual(data, {"text": TEXT, "model_id": p.model})
                    self.assertTrue(p.url.endswith("test_voice?output_format=pcm_24000"))
                elif service == "openai":
                    self.assertFalse(data["store"])
                    self.assertEqual(data["input"], TEXT)
                    self.assertEqual(data["max_output_tokens"], 512)
                elif service == "gemini":
                    self.assertTrue(p.url.endswith("/demo:generateContent"))
                    self.assertEqual(data["generationConfig"]["maxOutputTokens"], 512)
                else:
                    self.assertEqual(data["messages"][-1], {"role": "user", "content": TEXT})
                    self.assertEqual(data.get("max_completion_tokens", data.get("max_tokens")), 512)
                    if service == "router":
                        self.assertFalse(data["provider"]["allow_fallbacks"])

    def test_custom_destination_binding_and_rejections(self):
        p = Profile("custom", "demo", CUSTOM)
        self.assertEqual(p.account, Profile("custom", "two", CUSTOM.replace("invalid", "INVALID:443")).account)
        self.assertNotEqual(p.account, Profile("custom", "demo", CUSTOM.replace("v1", "V1")).account)
        self.assertNotEqual(p.account, Profile("openai", "demo").account)
        for bad in ("http://host.invalid", "https://localhost", "https://127.0.0.1", "https://[::1]",
                    "https://user:pass@host.invalid", "https://host.invalid/..", "https://host.invalid:65536",
                    "https://api.openai.com", "https://chatgpt.com", "https://host.invalid/codex",
                    "https://host.invalid?secret", "https://host.invalid#x", "https://bad.lan"):
            with self.assertRaises(Blocked):
                Profile("custom", "demo", bad + "/chat/completions")
        for value in ("demo\nx", "../key", "gpt-codex", "chatgpt-4", "model?secret", ""):
            with self.assertRaises(Blocked):
                Profile("openai", value)
        for key in ("", "sess-secret", "eyJabcdefgh", "cookie=abc; more", "x\r\nX-Header:", "Bearer token"):
            with self.assertRaises(Blocked):
                validate_key(key)
        with self.assertRaises(Blocked):
            Profile("openai", "demo", CUSTOM)
        with self.assertRaises(Blocked):
            Profile("eleven", "demo", voice="../x")
        with self.assertRaises(Blocked):
            Profile("router", "openrouter/auto")

    def test_task_limits(self):
        model = Profile("openai", "demo")
        for task, (_, _, prompt) in TASKS.items():
            if task != "speech":
                self.assertEqual(json.loads(payload(model, task, TEXT))["instructions"], prompt)
        for args in [(model, "ask", " "), (model, "ask", "x"*4001), (model, "no", TEXT),
                     (model, "speech", TEXT), (SPEECH, "ask", TEXT), (SPEECH, "speech", "x"*601)]:
            with self.assertRaises(Blocked):
                payload(*args)

    def test_text_parsers_reject_tools_and_incomplete_replies(self):
        for service in ("mistral", "groq", "deepseek", "grok", "router", "custom"):
            self.assertEqual(response_text(service, encoded(CHAT)), TEXT)
        for service, obj in {
            "openai": {"status": "completed", "output": [{"type": "reasoning"}, {"type": "message",
                       "role": "assistant", "content": [{"type": "output_text", "text": TEXT}]}]},
            "claude": {"role": "assistant", "stop_reason": "end_turn", "content": [
                {"type": "thinking", "thinking": "private"}, {"type": "text", "text": TEXT}]},
            "gemini": {"candidates": [{"finishReason": "STOP", "content": {"role": "model",
                       "parts": [{"thought": True, "text": "private"}, {"text": TEXT}]}}]}
        }.items():
            self.assertEqual(response_text(service, encoded(obj)), TEXT)
            obj["error"] = "blocked"
            with self.assertRaises(ValueError):
                response_text(service, encoded(obj))
        for bad in (encoded(CHAT).replace(b'"stop"', b'"length"'),
                    encoded(CHAT).replace(b'"content":', b'"tool_calls":[1],"content":'),
                    encoded(CHAT).replace(TEXT.encode(), b'<think>secret</think>answer'), b"[]", b"not json"):
            with self.assertRaises(ValueError):
                response_text("custom", bad)

    def test_windows_vault_uses_generic_scoped_entry_and_frees_it(self):
        ptr = c.POINTER(cloud_keys.Credential)

        class Stub:
            def CredWriteW(self, arg, flags):
                cred = c.cast(arg, ptr).contents
                self.name = cred.TargetName
                self.data = c.string_at(cred.CredentialBlob, cred.CredentialBlobSize)
                return cred.Persist == 2 and cred.Type == 1

            def CredReadW(self, name, kind, flags, ref):
                self.buf = c.create_string_buffer(self.data)
                self.cred = cloud_keys.Credential(TargetName=self.name, Type=kind,
                    CredentialBlob=c.addressof(self.buf), CredentialBlobSize=len(self.data))
                c.cast(ref, c.POINTER(ptr))[0] = c.pointer(self.cred)
                return True

            def CredFree(self, ref):
                self.freed = True

            def CredDeleteW(self, name, kind, flags):
                self.deleted = name
                return True

        v = Stub()
        with patch.object(cloud_keys, "vault", return_value=v):
            cloud_keys.save("claude", FAKE)
            self.assertEqual(cloud_keys.read("claude"), FAKE)
            self.assertTrue(v.freed)
            v.freed = False
            with self.assertRaises(Blocked):
                cloud_keys.read("groq")
            self.assertTrue(v.freed)
            cloud_keys.forget("claude")
            self.assertEqual(v.deleted, cloud_keys.PREFIX + "claude")
            with self.assertRaises(Blocked):
                cloud_keys.save("other", FAKE)

    def test_audio_conversion(self):
        sound = bytes(2400)
        with wave.open(io.BytesIO(as_wave(sound))) as wav:
            self.assertEqual((wav.getnchannels(), wav.getsampwidth(), wav.getframerate()), (1, 2, 24000))
            self.assertEqual(wav.readframes(1200), sound)
        for invalid in (bytes(12), bytes(555), bytes(MAX_AUDIO + 2)):
            with self.assertRaises(ValueError):
                as_wave(invalid)


class LedgerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "online.sqlite3"
        self.b = Budget(self.path)
        self.addCleanup(self.b.close)
        self.first, self.second, self.voice = populate(self.b)

    def test_dollars_and_missing_information(self):
        self.assertEqual(dollars("۱۲٫۰۰۰۰۰۱"), 12000001)
        self.assertEqual(money(12000001), "12.000001")
        for bad in ("0", "-1", "1.0000001", "1,500", "1e-6", "NaN", "inf", "1000001"):
            with self.assertRaises(Blocked):
                dollars(bad)
        self.b.clear_credit("openai")
        with self.assertRaises(Blocked):
            self.b.quote("ask", TEXT)
        self.b.set_credit("openai", UNIT)
        self.b.db.execute("DELETE FROM limits")
        with self.assertRaises(Blocked):
            self.b.quote("ask", TEXT)
        self.b.set_limits(UNIT, UNIT)
        with self.assertRaises(Blocked):
            self.b.save_model(Profile("groq", "test"), 0, UNIT)
        with self.assertRaises(Blocked):
            self.b.quote("rewrite", TEXT)

    def test_task_mapping_and_speech_cost(self):
        for first, second in ((self.first, self.first), (self.voice, None), (None, self.second),
                              (self.first, self.voice), (999, None)):
            with self.assertRaises(Blocked):
                self.b.save_route("ask", first, second)
        self.assertEqual(self.b.quote("speech", "آب").cost, 1000)
        self.assertEqual(self.first, self.b.save_model(Profile("openai", "demo"), UNIT, UNIT))
        self.b.remove(self.second)
        self.assertEqual(self.b.route("ask"), (self.first, None))
        self.b.remove(self.first)
        self.assertEqual(self.b.route("ask"), (None, None))

    def test_transaction_and_disk_contents(self):
        other = Budget(self.path)
        self.addCleanup(other.close)
        q = self.b.quote("ask", TEXT)
        self.assertEqual(q.cost, len(q.body) + 1024 + 512*2)
        with self.assertRaises(Blocked):
            self.b.reserve(q, "changed")
        other.reserve(q, TEXT)
        with self.assertRaises(Blocked):
            self.b.reserve(q, TEXT)
        self.assertEqual(self.b.available("openai", q.day), UNIT - q.cost)
        self.assertEqual(self.b.spent(q.day), (q.cost, q.cost))
        self.assertNotIn(TEXT.encode(), self.path.read_bytes())
        self.assertEqual(other.route("ask"), (self.first, self.second))

    def test_midnight_and_month_boundary(self):
        with patch("jarvis.cloud_budget.date") as clock:
            clock.today.return_value = date(2026, 4, 29)
            self.b.set_credit("openai", UNIT)
            q = self.b.quote("ask", TEXT)
            self.b.set_limits(q.cost, q.cost)
            self.b.reserve(self.b.quote("ask", TEXT), TEXT)
            with self.assertRaises(Blocked):
                self.b.quote("ask", TEXT)
            clock.today.return_value = date(2026, 4, 30)
            with self.assertRaises(Blocked):
                self.b.quote("ask", TEXT)
            self.b.set_credit("openai", UNIT)
            with self.assertRaises(Blocked):
                self.b.quote("ask", TEXT)
            clock.today.return_value = date(2026, 5, 1)
            self.b.set_credit("openai", UNIT)
            self.assertEqual(self.b.quote("ask", TEXT).cost, q.cost)

    def test_each_limit_and_revised_prices(self):
        q = self.b.quote("ask", TEXT)
        for daily, monthly, amount in ((UNIT, UNIT, 1), (UNIT, 1, UNIT), (1, UNIT, UNIT)):
            self.b.set_limits(daily, monthly)
            self.b.set_credit("openai", amount)
            with self.assertRaises(Blocked):
                self.b.quote("ask", TEXT)
        self.b.set_limits(UNIT, 2*UNIT)
        self.b.save_model(q.profile, UNIT, UNIT)
        with self.assertRaises(Blocked):
            self.b.reserve(q, TEXT)


class Reply(QNetworkReply):
    """Simulate the Qt signals and headers without opening any socket."""
    def __init__(self):
        super().__init__()
        self.aborted = False
        self.data = b""

    def readAll(self):
        chunk, self.data = self.data, b""
        return chunk

    def abort(self):
        self.aborted = True
        self.setFinished(True)
        self.finished.emit()

    def complete(self, data, code=200, mime=b"application/json"):
        self.setAttribute(QNetworkRequest.HttpStatusCodeAttribute, code)
        self.setRawHeader(b"Content-Type", mime)
        self.data = data
        self.setFinished(True)
        self.finished.emit()


class OnlineWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        configure(cls.app)

    def setUp(self):
        self.addCleanup(select, current())
        select("en")
        self.memory = Memory(":memory:")
        self.addCleanup(self.memory.close)
        self.win = Window(self.memory, scan=False)
        self.addCleanup(self.win.close)
        self.win.entry.setText("private local draft")
        self.b = Budget(":memory:")
        self.addCleanup(self.b.close)
        self.first, self.second, self.voice = populate(self.b)
        self.d = CloudDialog(self.win, self.b)
        self.addCleanup(self.d.shutdown)
        self.d.source.setPlainText(TEXT)
        self.replies = []
        self.posts = self.enterContext(patch.object(self.d.net.net, "post", side_effect=self.send))
        self.key = self.enterContext(patch.object(cloud_keys, "read", return_value=FAKE))
        self.approve = self.enterContext(patch("jarvis.cloud_ui.preview", return_value=True))
        self.audio = self.enterContext(patch.object(self.d.player, "play"))
        self.today = date.today().isoformat()

    def send(self, req, body):
        self.assertGreater(self.b.spent(self.today)[0], 0)
        self.assertNotIn(b"private local draft", body)
        self.assertNotIn(FAKE.encode(), body)
        self.replies.append(Reply())
        return self.replies[-1]

    def test_off_by_default_explicit_draft_and_no_implicit_send(self):
        d = self.d
        self.assertFalse(d.allow.isChecked())
        self.assertFalse(d.review_btn.isEnabled())
        d.review()
        d.use_draft()
        self.assertEqual(d.source.toPlainText(), self.win.entry.text())
        d.allow.setChecked(True)
        self.assertTrue(d.review_btn.isEnabled())
        d.source.setPlainText(TEXT)
        d.review(1)
        self.approve.assert_not_called()
        self.approve.return_value = False
        d.review()
        self.approve.assert_called_once()
        self.key.assert_not_called()
        self.posts.assert_not_called()
        self.assertIsNone(d.backup)
        self.assertEqual(self.b.spent(self.today), (0, 0))

    def test_preview_contains_payload_no_key_and_enter_cancels(self):
        q = self.b.quote("ask", TEXT)
        shown = []

        def check():
            dialog = self.app.activeModalWidget()
            shown.extend(edit.toPlainText() for edit in dialog.findChildren(QPlainTextEdit))
            QTest.keyClick(dialog, Qt.Key_Return)
            if dialog.isVisible():
                shown.append("Return did not cancel")
                dialog.reject()

        QTimer.singleShot(0, check)
        self.assertFalse(preview(self.d, q))
        self.assertEqual(shown, [q.profile.url + "\n" + q.profile.model, q.body.decode("utf-8")])
        self.key.assert_not_called()
        self.posts.assert_not_called()

    def test_changed_text_and_revoked_permission_block_send(self):
        d = self.d
        d.allow.setChecked(True)
        for change in (lambda: d.source.setPlainText("changed"), lambda: d.allow.setChecked(False)):
            self.approve.side_effect = lambda *_: (change(), True)[1]
            d.review()
        self.posts.assert_not_called()
        self.key.assert_not_called()
        self.assertEqual(self.b.spent(self.today)[0], 0)

    def test_missing_key_and_credit_do_not_charge(self):
        d = self.d
        d.allow.setChecked(True)
        self.key.side_effect = Blocked("No key")
        d.review()
        self.assertEqual(d.status.text(), "No key")
        self.b.clear_credit("openai")
        d.review()
        self.approve.assert_called_once()
        self.key.assert_called_once()
        self.posts.assert_not_called()
        self.assertEqual(self.b.spent(self.today)[0], 0)
        self.assertIsNotNone(d.backup)

    def test_plain_answer_cannot_run_or_speak(self):
        d = self.d
        d.allow.setChecked(True)
        with patch.object(self.win, "say") as say, patch("jarvis.windows.launch") as launch:
            d.review_btn.click()
            d.review()
            self.assertTrue(d.busy)
            self.posts.assert_called_once()
            self.assertEqual(self.posts.call_args.args[1], self.approve.call_args.args[1].body)
            self.key.assert_called_once_with("openai")
            action = "open youtube <a href='https://example.invalid'>click</a>"
            data = encoded({"status": "completed", "output": [{"type": "message", "role": "assistant",
                            "content": [{"type": "output_text", "text": action}]}]})
            self.replies[0].data = data[:22]
            self.replies[0].readyRead.emit()
            self.replies[0].complete(data[22:])
            self.assertEqual(d.output.toPlainText(), action)
            self.assertFalse(d.busy)
            self.assertEqual(self.win.entry.text(), "private local draft")
            d.prepare_speech()
            self.assertEqual(d.task.currentData(), "speech")
            self.assertEqual(d.source.toPlainText(), action)
            self.posts.assert_called_once()
            self.audio.assert_not_called()
            say.assert_not_called()
            launch.assert_not_called()
        d.reject()
        self.assertEqual(d.output.toPlainText(), "")
        self.assertFalse(d.allow.isChecked())

    def test_backup_has_its_own_approval_and_budget(self):
        d = self.d
        d.allow.setChecked(True)
        d.review()
        self.replies[0].complete(FAKE.encode(), 401)
        self.assertEqual(self.b.available("openai", self.today), 0)
        self.assertNotIn(FAKE, d.status.text())
        self.assertIsNotNone(d.backup)
        self.posts.assert_called_once()
        used = self.b.spent(self.today)[0]
        self.approve.return_value = False
        d.next_btn.click()
        self.assertEqual(self.approve.call_args.args[1].profile.service, "groq")
        self.posts.assert_called_once()
        self.assertEqual(self.b.spent(self.today)[0], used)
        self.approve.return_value = True
        d.next_btn.click()
        self.assertEqual(self.posts.call_count, 2)
        self.assertEqual(self.key.call_args.args, ("groq",))
        self.assertGreater(self.b.spent(self.today)[0], used)
        self.replies[1].complete(encoded(CHAT))
        self.assertEqual(d.output.toPlainText(), TEXT)
        self.assertIsNone(d.backup)
        self.assertFalse(d.busy)

    def test_no_auto_retry_rejected_or_oversize(self):
        d = self.d
        d.allow.setChecked(True)
        for status, data in [(302, encoded(CHAT)), (429, FAKE.encode()), (500, FAKE.encode()),
                             (200, b"{}"), (200, bytes(MAX_JSON + 1))]:
            before = self.posts.call_count
            d.review()
            self.replies[-1].complete(data, status)
            self.assertFalse(d.busy)
            self.assertIsNotNone(d.backup)
            self.assertNotIn(FAKE, d.status.text())
            self.assertEqual(d.output.toPlainText(), "")
            d.source.insertPlainText("x")
            d.review(1)
            self.assertEqual(self.posts.call_count, before + 1)
            self.assertIsNone(d.backup)

    def test_timeout_and_close_ignore_late_replies(self):
        d = self.d
        d.allow.setChecked(True)
        for action in (d.stop, d.net.timeout, lambda: d.allow.setChecked(False), d.reject):
            d.allow.setChecked(True)
            d.review()
            reply = self.replies[-1]
            action()
            self.assertTrue(reply.aborted)
            self.assertIsNone(d.net.reply)
            self.assertFalse(d.busy)
            reply.complete(encoded(CHAT))
            self.assertFalse(d.output.toPlainText())
        self.assertTrue(d.ended)
        self.assertFalse(d.allow.isChecked())
        self.assertEqual(self.posts.call_count, 4)

    def test_audio_replay_cancellation_and_wrong_format(self):
        d = self.d
        d.allow.setChecked(True)
        d.task.setCurrentIndex(d.task.findData("speech"))
        self.assertEqual(d.primary.count(), 2)
        for bad, mime in [(bytes(481), b"audio/pcm"), (bytes(480), b"application/json"),
                          (b"RIFF"+bytes(480), b"audio/pcm")]:
            d.review()
            self.replies[-1].complete(bad, mime=mime)
            self.audio.assert_not_called()
        d.review()
        self.replies[-1].complete(bytes(480), mime=b"audio/pcm;rate=24000")
        self.audio.assert_called_once_with(bytes(480))
        self.assertTrue(d.busy)
        d.player.finished.emit(True)
        d.play_btn.click()
        self.assertEqual(self.audio.call_count, 2)
        self.assertEqual(self.posts.call_count, 4)
        d.allow.setChecked(False)
        self.assertFalse(d.busy)
        self.assertEqual(d.audio, b"")

    def test_save_key_does_not_put_it_in_sqlite_and_resets_credit(self):
        d = self.d
        d.saved.setCurrentIndex(d.saved.findData(self.first))
        with patch("jarvis.cloud_ui.QInputDialog.getText", return_value=(FAKE, True)), \
                patch.object(cloud_keys, "save") as save:
            d.set_key()
            save.assert_called_once_with("openai", FAKE)
            self.assertEqual(self.b.available("openai", self.today), 0)
        self.assertNotIn(FAKE, " ".join(self.b.db.iterdump()))
        self.assertNotIn(FAKE, d.status.text())
        self.posts.assert_not_called()

    def test_regular_chat_handoff_opens_only_the_official_site(self):
        self.d.account_text.setPlainText("a question")
        with patch("jarvis.cloud_ui.QDesktopServices.openUrl", return_value=True) as opened, \
                patch("jarvis.cloud_ui.QApplication.clipboard") as clipboard:
            self.d.regular_chat()
            opened.assert_not_called()
            self.d.allow.setChecked(True)
            self.d.regular_chat()
            self.assertEqual(opened.call_args.args[0].toString(), "https://chatgpt.com/")
            clipboard.return_value.setText.assert_called_once_with("a question")
            self.posts.assert_not_called()

    def test_account_question_requires_permission_and_preview(self):
        self.d.account_text.setPlainText("فقط بنویس آماده")
        with patch.object(self.d.codex, "start") as start, patch("jarvis.cloud_ui.ask", return_value=False) as review:
            self.d.account_request(True)
            review.assert_not_called()
            self.d.allow.setChecked(True)
            self.d.account_request(True)
            start.assert_not_called()
            review.return_value = True
            self.d.account_request(True)
            start.assert_called_once_with("فقط بنویس آماده")
            self.d.codex.finished.emit(True, "آماده")
            self.assertFalse(self.d.busy)
            self.assertEqual(self.d.account_reply.toPlainText(), "آماده")
            self.posts.assert_not_called()

    def test_model_setup_and_task_scoping(self):
        d = self.d
        d.service.setCurrentIndex(d.service.findData("custom"))
        d.endpoint.setText(CUSTOM)
        d.model.setText("example")
        d.in_rate.setText("۱٫۲")
        d.out_rate.setText("۳")
        d.save_model()
        model = d.saved.currentData()
        self.assertEqual(self.b.models()[model][0].url, CUSTOM)
        d.allow.setChecked(True)
        d.primary.setCurrentIndex(d.primary.findData(model))
        d.review()
        self.approve.assert_not_called()
        d.save_route()
        self.assertEqual(self.b.route("ask"), (model, self.second))
        self.assertEqual(self.b.route("summary"), (None, None))
        d.review()
        self.approve.assert_not_called()
        self.posts.assert_not_called()

    def test_fresh_main_window_dialog_stays_local_and_preserves_draft(self):
        seen = []

        def inspect(dialog):
            seen.append((dialog.allow.isChecked(), dialog.source.toPlainText()))
            dialog.allow.setChecked(True)
            return QDialog.Rejected

        with patch.object(CloudDialog, "exec", inspect), patch("jarvis.cloud_net.Transport.post") as call:
            self.win.online_btn.click()
            self.win.online_btn.click()
            self.assertIsNone(self.win.online_dialog)
            self.win.demo = True
            self.win.open_online()
            call.assert_not_called()
        self.assertEqual(seen, [(False, ""), (False, "")])
        self.assertEqual(self.win.entry.text(), "private local draft")
