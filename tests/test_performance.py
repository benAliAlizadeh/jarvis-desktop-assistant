"""Performance paths using local fixtures only. No hardware or real provider needed."""
from dataclasses import replace
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer

from jarvis import benchmark_voice, performance as perf
from jarvis.language import current, select
from jarvis.memory import Memory
from jarvis.performance_ui import PerformanceDialog
from jarvis.ui import Window, configure
from tests.test_providers import Handler, item


class Readings(unittest.TestCase):
    def test_thresholds_and_absent_data(self):
        result = perf.Result("idle", 10, None, .99, 250_000_000, None, None, "—", "—")
        self.assertTrue(result.meets_target)
        self.assertFalse(replace(result, cpu=1).meets_target)
        self.assertFalse(replace(result, peak=250_000_001).meets_target)
        for change in [dict(mode="model"), dict(seconds=9.99), dict(peak=None)]:
            self.assertIsNone(replace(result, **change).meets_target)
        self.assertEqual(result.cells()[1], "—")
        self.assertEqual(perf.usage((1, 1), (5, 4)), 25)
        for value in [None, (1, 0), (2, 4), (1, 1)]:
            self.assertIsNone(perf.usage((1, 1), value))

    def test_power_and_missing_sensors(self):
        with patch("psutil.sensors_battery", side_effect=[None, OSError(), SimpleNamespace(percent=72, power_plugged=True)]):
            self.assertEqual(perf.battery(), "—")
            self.assertEqual(perf.battery(), "—")
            self.assertEqual(perf.battery(), "72% AC")
        with patch("psutil.Process", side_effect=OSError), patch("psutil.cpu_times", side_effect=OSError):
            item = perf.Sample("idle").finish()
            self.assertIsNone(item.peak)
            self.assertIsNone(item.host_cpu)

    def test_synthetic_audio_stays_in_memory(self):
        with patch.object(benchmark_voice, "synthesize", return_value=[(16000, b"\x01\x00" * 1024)]), \
                patch.object(benchmark_voice, "recognize", return_value="private transcript") as decode, \
                patch.object(benchmark_voice, "send") as send:
            benchmark_voice.run("fa", "small")
            self.assertEqual(decode.call_args.kwargs, {"model_name": "small"})
            self.assertEqual([c.args[0] for c in send.call_args_list], ["first", "done"])
            self.assertNotIn("private transcript", str(send.call_args_list))
            decode.return_value = ""
            with self.assertRaises(RuntimeError):
                benchmark_voice.run("fa", "base")


class Diagnostics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        configure(cls.app)

    def setUp(self):
        self.addCleanup(select, current())
        select("en")
        self.db = Memory(":memory:")
        self.addCleanup(self.db.close)
        self.db.save(name="PrivateName", welcome="PrivateGreeting", assistant_name="CustomName")
        self.w = Window(self.db, scan=False)
        self.addCleanup(self.w.close)
        self.w.show()
        self.w.turns = [("PrivateQuestion", "PrivateAnswer")]
        self.w.example("PrivateDraft")
        self.d = PerformanceDialog(self.w)
        self.addCleanup(self.d.reject)
        self.d.show()
        self.app.processEvents()

    def server(self, path="jarvis.ollama.PORT"):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.calls, server.tags, server.models = [], [self.w.model], [item()]
        server.mode, server.release = "", threading.Event()
        threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.addCleanup(server.release.set)
        self.enterContext(patch(path, server.server_port))
        return server

    def wait(self, condition):
        end = time.monotonic() + 7
        while not condition() and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.01)
        self.assertTrue(condition())

    def test_repeated_setup_preserves_running_application_style(self):
        self.assertTrue(self.app.styleSheet())
        with patch.object(self.app, "setStyle") as style, patch.object(self.app, "setStyleSheet") as theme:
            configure(self.app)
            style.assert_not_called()
            theme.assert_not_called()

    def test_disabled_modules_make_no_requests_or_audio(self):
        self.w.audio_ready = False
        with patch("jarvis.performance_ui.Ollama.start") as request, patch("jarvis.performance_ui.QProcess") as child:
            self.d.begin(("voice", "model"))
            self.wait(self.d.start.isEnabled)
            child.assert_not_called()
            request.assert_not_called()
        self.assertEqual(set(self.d.outcomes), {"voice", "model"})
        self.assertFalse(self.d.results)

    def test_idle_command_latency_is_planning_only(self):
        with patch.object(self.w, "dispatch") as dispatch, patch.object(self.w, "launch_audio") as audio:
            self.d.begin(("idle",))
            self.assertEqual(self.d.progress.maximum(), 10)
            self.d.sample.started -= 11
            self.d.observe()
            self.wait(self.d.start.isEnabled)
            self.assertGreaterEqual(self.d.results["idle"].latency_ms, 0)
            dispatch.assert_not_called()
            audio.assert_not_called()
            self.assertEqual(self.w.entry.text(), "PrivateDraft")

    def test_model_uses_only_fixed_data_and_copy_omits_content(self):
        srv = self.server()
        self.w.chat_enabled = True
        self.d.begin(("model",))
        self.wait(self.d.start.isEnabled)
        self.assertEqual([path for path, *_ in srv.calls], ["/api/tags", "/api/chat"])
        self.assertIn(perf.PROMPT, str(srv.calls))
        self.assertNotIn("Private", str(srv.calls))
        self.assertNotIn("CustomName", str(srv.calls))
        self.assertIsNotNone(self.d.results["model"].latency_ms)
        self.assertEqual(self.w.turns, [("PrivateQuestion", "PrivateAnswer")])
        self.assertEqual(self.w.entry.text(), "PrivateDraft")
        report = perf.report(self.d.results, self.d.outcomes)
        self.assertNotIn("Private", report)
        self.assertNotIn("جواب", report)
        self.assertNotIn(self.w.model, report)

    def test_studio_session_token_stays_with_selected_provider(self):
        srv = self.server("jarvis.studio.PORT")
        self.w.provider.setCurrentIndex(1)
        self.w.ai.set_token("test-only")
        self.w.model = srv.models[0]["key"]
        self.w.chat_enabled = True
        self.d.begin(("model",))
        self.wait(self.d.start.isEnabled)
        self.assertIn("model", self.d.results)
        self.assertEqual(srv.calls[-1][2], "Bearer test-only")
        self.assertNotIn("test-only", perf.report(self.d.results, self.d.outcomes))
        self.assertEqual(self.w.ai.token, "test-only")

    def test_missing_model_skips_inference_and_preserves_launcher(self):
        srv = self.server()
        srv.tags.clear()
        self.w.chat_enabled = True
        self.d.begin(("model",))
        self.wait(self.d.start.isEnabled)
        self.assertIn("model", self.d.outcomes)
        self.assertNotIn("model", self.d.results)
        self.assertEqual([c[0] for c in srv.calls], ["/api/tags"])
        self.assertEqual(self.w.planner.plan("open youtube").kind, "web")

    def test_cancel_model_then_ignore_late_result(self):
        srv = self.server()
        srv.mode = "slow"
        self.w.chat_enabled = True
        self.d.begin(("model", "idle"))
        self.wait(lambda: len(srv.calls) == 2)
        self.d.stop()
        srv.release.set()
        self.app.processEvents()
        self.assertFalse(self.d.results or self.d.queue or self.d.tick.isActive() or self.d.deadline.isActive())
        self.assertIsNone(self.d.client)
        self.assertTrue(self.d.start.isEnabled())

    def test_real_worker_pipe_with_a_stub_and_no_audio_environment(self):
        with TemporaryDirectory() as folder, patch("jarvis.performance_ui.ROOT", Path(folder)), \
                patch("jarvis.performance_ui.choose_voice", return_value=("fa", "small")), \
                patch("jarvis.voice_config.PYTHON", Path(sys.executable)):
            module = Path(folder) / "jarvis"
            module.mkdir()
            (module / "__init__.py").touch()
            (module / "benchmark_voice.py").write_text(
                """print('{"event":"first"}')\nprint('{"event":"done","cpu":0.001}')\n""", encoding="ascii")
            self.d.begin(("voice",))
            self.wait(self.d.start.isEnabled)
            self.assertIsNotNone(self.d.results["voice"].latency_ms)
            self.assertGreater(self.d.results["voice"].voice_cpu, 0)
            self.assertIsNone(self.d.worker)

    def test_stop_cancels_timers_and_queued_work(self):
        self.d.begin()
        self.d.reject()
        self.assertFalse(self.d.queue or self.d.next_test.isActive() or self.d.tick.isActive())
        self.assertFalse(self.d.start.isHidden())
        self.assertFalse(self.d.results)

    def test_windows_page_dialog_start_is_opt_in(self):
        self.d.reject()
        self.w.go(4)
        with patch("jarvis.performance_ui.Ollama.start") as client, patch("jarvis.performance_ui.QProcess") as worker:
            QTimer.singleShot(60, lambda: self.w.benchmark.reject() if self.w.benchmark else None)
            self.w.performance_btn.click()
            self.assertIsNone(self.w.benchmark)
            worker.assert_not_called()
            client.assert_not_called()
