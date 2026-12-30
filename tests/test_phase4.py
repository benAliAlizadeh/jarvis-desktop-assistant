"""Local voice tests. No hardware, internet, model downloads or real launches."""
import hashlib
import io
import os
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication
from jarvis import voice_config as cfg, voice_worker as worker
from jarvis.commands import Action, Planner
from jarvis.memory import Memory
from jarvis.ui import Window, configure
from jarvis.windows import WIN
from tools.setup_voice import get_asset, valid

try:
    import numpy as np
except ImportError:
    np = None


class Policy(unittest.TestCase):
    def setUp(self):
        self.db = Memory(":memory:")
        self.addCleanup(self.db.close)
        self.planner = Planner(self.db, {
            "calculator": Action("exe", "Calculator", str(WIN / "System32" / "calc.exe")),
            "notepad": Action("store", "Notepad", "Microsoft.WindowsNotepad_8wekyb3d8bbwe!App"),
        })

    def test_literal_corrections(self):
        rules = "you tube => YouTube\nیو تیوب => یوتیوب\na.b => ok"
        self.assertEqual(cfg.correct("YOU Tube. ", rules), "YouTube")
        self.assertEqual(cfg.correct("یو تیوب رو باز کن؟", rules), "یوتیوب رو باز کن")
        self.assertEqual(cfg.correct("a.b abb xa.b", rules), "ok abb xa.b")
        for invalid in ("=> some", "no", "x =>", "a => x\n" * 25):
            with self.assertRaises(ValueError):
                cfg.correction_pairs(invalid)
        with self.assertRaises(ValueError):
            cfg.correct("a", "a => a a\n" * 24)

    def test_limited_actions(self):
        for text in ("hello", "سلام", "وضعیت سیستم", "open youtube", "ماشین حساب رو باز کن",
                     "ماشین‌حساب را باز کن.", "Open Notepad"):
            self.assertTrue(cfg.quick_action(text, self.planner), text)
        for text in ("open chrome", "صدا رو کم کن", "یادآورها", "search for news", "shutdown computer",
                     "close Calculator", "open https://www.youtube.com/", "again", "open youtub"):
            self.assertFalse(cfg.quick_action(text, self.planner), text)

    def test_no_shortcuts_routines_or_lookalikes(self):
        self.db.put("youtube", "alias", "google")
        self.db.save_routine("hello", ["open gmail"])
        self.assertFalse(cfg.quick_action("open youtube", self.planner))
        self.assertFalse(cfg.quick_action("hello", self.planner))
        for kind in ("exe", "store", "link"):
            self.planner.apps["calculator"] = Action(kind, "Calculator", "other")
            self.assertFalse(cfg.quick_action("open calculator", self.planner))

    def test_device_selection(self):
        items = [(1, "headphones"), (2, "other")]
        self.assertIsNone(worker.pick(items, ""))
        self.assertEqual(worker.pick(items, "other"), 2)
        for bad in (items + items, []):
            with self.assertRaises(ValueError):
                worker.pick(bad, "headphones")

    def test_windows_monitor_polls_then_stops_without_blocking_read(self):
        import ctypes
        kernel = Mock()
        calls = []

        def peek(handle, buf, size, read, available, left):
            calls.append(handle.value)
            ctypes.cast(available, ctypes.POINTER(ctypes.c_ulong))[0] = int(len(calls) == 2)
            return True

        kernel.PeekNamedPipe.side_effect = peek
        msvcrt = Mock()
        msvcrt.get_osfhandle.return_value = 123
        stop = threading.Event()
        with patch.object(worker, "os") as platform, patch.object(sys, "stdin"), \
                patch.dict(sys.modules, {"msvcrt": msvcrt}), \
                patch.object(ctypes, "windll", create=True) as dll:
            dll.kernel32 = kernel
            platform.name = "nt"
            worker.monitor(stop)
            platform.read.assert_not_called()
            platform._exit.assert_not_called()
        self.assertEqual(calls, [123, 123])
        self.assertTrue(stop.is_set())

    @patch("jarvis.voice_worker.send")
    @patch("jarvis.voice_worker.sapi")
    def test_sapi_plain_text_and_limits(self, sapi, send):
        speaker = sapi.return_value
        speaker.GetVoices.return_value.Count = speaker.GetAudioOutputs.return_value.Count = 0
        job = dict(text="<tag>" * 80, speed=5, engine="sapi")
        worker.speak(job)
        self.assertEqual(speaker.Rate, 4)
        speaker.Speak.assert_called_once_with(job["text"][:280], 16)
        send.assert_called_with("spoken")


class Assets(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # Windows runners can supply TEMP through its short (8.3) alias.
        self.root = Path(tmp.name).resolve()
        self.spec = dict(bytes=4, sha256=hashlib.sha256(b"abcd").hexdigest(),
                         url="https://example.invalid/file", group="test")
        self.dest = self.root / "m.bin"

    def test_assets(self):
        self.assertEqual({a["group"] for a in cfg.ASSETS.values()}, {"base", "small", "medium", "large-v3-turbo", "tinyasr", "fa", "en", "wake", "jarvis"})
        for name, info in cfg.ASSETS.items():
            self.assertRegex(info["sha256"], "^[a-f0-9]{64}$")
            self.assertTrue(info["url"].startswith(("https://huggingface.co/", "https://github.com/",
                                                    "https://raw.githubusercontent.com/dkaraush/tinyasr/")))
            self.assertTrue((self.root / name).resolve().is_relative_to(self.root))

    @patch("urllib.request.urlopen")
    def test_resume_verify_reuse(self, get):
        self.dest.with_name("m.bin.part").write_bytes(b"ab")
        stream = io.BytesIO(b"cd")
        stream.status, stream.headers = 206, {"Content-Range": "bytes 2-3/4"}
        get.return_value = stream
        with redirect_stdout(io.StringIO()):
            for _ in range(2):
                get_asset("m.bin", self.spec, self.root)
        self.assertEqual(get.call_count, 1)
        self.assertEqual(get.call_args.args[0].get_header("Range"), "bytes=2-")
        self.assertTrue(valid(self.dest, self.spec))
        with patch.dict(cfg.ASSETS, {"m.bin": self.spec}, clear=True):
            self.assertTrue(cfg.installed("test", self.root))
            self.dest.write_bytes(b"a")
            self.assertFalse(cfg.installed("test", self.root))

    @patch("urllib.request.urlopen")
    def test_corruption_is_never_installed(self, get):
        def bad(*args, **kw):
            result = io.BytesIO(b"bad!")
            result.status = 200
            return result
        get.side_effect = bad
        with redirect_stdout(io.StringIO()), self.assertRaises(OSError):
            get_asset("m.bin", self.spec, self.root)
        self.assertFalse(self.dest.exists())


@unittest.skipIf(np is None, "Optional CPU sample tests require NumPy")
class Capture(unittest.TestCase):
    @patch("jarvis.voice_worker.send")
    def test_piper_retries_native_stereo_and_drains_once(self, emit):
        sd, stream = Mock(), Mock()
        sd.PortAudioError = OSError
        sd.query_devices.return_value = {"default_samplerate": 48000, "max_output_channels": 2}
        sd.RawOutputStream.side_effect = [OSError("sample rate"), OSError("mono"), stream]
        samples = np.arange(240, dtype=np.int16)
        worker.play_piper(sd, {}, [(24000, samples.tobytes())] * 2)
        self.assertEqual(sd.RawOutputStream.call_args.kwargs["channels"], 2)
        self.assertEqual(sd.RawOutputStream.call_args.kwargs["samplerate"], 48000)
        self.assertEqual([name for name, _, _ in stream.method_calls], ["start", "write", "write", "stop", "close"])
        for call in stream.write.call_args_list:
            data = np.frombuffer(call.args[0], dtype=np.int16).reshape(-1, 2)
            self.assertEqual(data.shape, (480, 2))
            np.testing.assert_array_equal(data[:, 0], data[:, 1])
            np.testing.assert_array_equal(data[::2, 0], samples)
        self.assertIn("speaking", [c.args[0] for c in emit.call_args_list])

    @patch("jarvis.voice_worker.send")
    def test_piper_empty_and_interrupted_playback_are_errors(self, emit):
        sd = Mock()
        sd.PortAudioError = OSError
        sd.query_devices.return_value = {"default_samplerate": 44100, "max_output_channels": 1}
        with self.assertRaises(ValueError):
            worker.play_piper(sd, {}, [(22050, b"")])
        sd.RawOutputStream.assert_not_called()
        stream = sd.RawOutputStream.return_value
        stream.write.side_effect = OSError("device disconnected")
        with self.assertRaises(OSError):
            worker.play_piper(sd, {}, [(44100, b"\x01\x00" * 10)])
        stream.close.assert_called_once()
        self.assertNotIn("spoken", [c.args[0] for c in emit.call_args_list])

    def capture(self, values, scores=None):
        events = []
        stream = Mock()
        stream.read.side_effect = [(np.full(worker.BLOCK, n, dtype=np.int16).tobytes(), False) for n in values]
        detector = None
        if scores is not None:
            detector = Mock()
            detector.predict.side_effect = [{"wake": x} for x in scores]
        audio = worker.collect(stream, worker.BLOCK, threading.Event(), detector,
                               emit=lambda kind, **kw: events.append(kind))
        return audio, events

    def test_wake_rejects_single_high_score_and_excludes_prewake(self):
        data, events = self.capture([999, 999, 610, 640] + [750]*3 + [0]*14, [.99, 0, .8, .75])
        self.assertEqual(events[:2], ["armed", "listening"])
        self.assertEqual(data.max(), 750)
        # Only the two adjacent candidate blocks and exactly 640 ms of tail.
        np.testing.assert_array_equal(data, np.repeat([610, 640] + [750]*3 + [0]*8, worker.BLOCK))

    def test_silence_and_cap(self):
        self.assertIsNone(self.capture([0] * 67, [.7, .7])[0])
        self.assertIsNone(self.capture([0] * 150)[0])
        audio, events = self.capture([330]*150)
        self.assertEqual(len(audio), 12*worker.RATE)
        self.assertEqual(events[0], "listening")
        self.assertEqual(worker.resample(np.arange(3840), 1280).shape, (1280,))

    def test_probe_classifies_silent_weak_and_audible_input(self):
        for level, signal in [(0, "silent"), (80, "weak"), (400, "ok")]:
            stream = Mock()
            stream.read.return_value = (np.full(worker.BLOCK, level, dtype=np.int16).tobytes(), False)
            outputs = []
            result = worker.collect(stream, worker.BLOCK, threading.Event(), probe=True,
                                    emit=lambda kind, **kw: outputs.append((kind, kw)))
            self.assertIsNone(result)
            self.assertEqual(stream.read.call_count, worker.TEST_BLOCKS)
            self.assertEqual(outputs[0], ("testing", {}))
            self.assertEqual(outputs[-1], ("tested", {"signal": signal}))


class VoiceUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        configure(cls.app)

    def setUp(self):
        self.db = Memory(":memory:")
        self.w = Window(self.db, scan=False)
        self.w.show()
        self.app.processEvents()

    def tearDown(self):
        self.w.close()
        self.db.close()
        self.app.processEvents()

    def test_idle_and_preferences(self):
        w = self.w
        self.assertIsNone(w.audio)
        self.assertFalse(w.later_wake.isActive())
        w.v_rules.setPlainText("یو تیوب => یوتیوب")
        w.v_threshold.setValue(70)
        w.v_auto.setChecked(True)
        w.v_wake.setChecked(True)
        w.v_replies.setChecked(True)
        w.save_voice()
        w.close()
        self.w = Window(self.db, scan=False)
        self.assertEqual(self.w.v_threshold.value(), 70)
        self.assertEqual(self.w.v_rules.toPlainText(), "یو تیوب => یوتیوب")
        self.assertFalse(any(x.isChecked() for x in (self.w.v_wake, self.w.v_auto, self.w.v_replies)))
        self.assertIsNone(self.w.audio)

    def test_no_setup_and_demo(self):
        w = self.w
        w.audio_ready = False
        w.click_record()
        self.assertEqual(w.pages.currentIndex(), 6)
        self.assertEqual(w.phase, "error")
        w.demo = True
        w.launch_audio({"op": "devices"})
        self.assertIsNone(w.audio)

    def test_wake_uses_installed_recognizer_with_an_old_preference(self):
        self.w.close()
        self.db.save(voice_model="base")
        available = {"small", "wake"}
        with patch.object(cfg, "installed", side_effect=available.__contains__), \
                patch.object(cfg, "PYTHON", Path(sys.executable)), \
                patch("jarvis.voice_ui.ask", return_value=True):
            self.w = w = Window(self.db, scan=False)
            with patch.object(w, "launch_audio") as launch:
                w.v_wake.click()
                launch.assert_called_once()
                self.assertEqual(launch.call_args.args[0]["op"], "wake")
                self.assertEqual(launch.call_args.args[0]["model"], "small")
            self.assertEqual(w.v_model.currentData(), "small")
            self.assertEqual(self.db.settings()["voice_model"], "base")
            w.save_voice()
            self.assertEqual(self.db.settings()["voice_model"], "small")

    def test_recognizer_choices_follow_installed_assets(self):
        w = self.w
        available = {"base", "small", "wake"}
        with patch.object(cfg, "installed", side_effect=available.__contains__), \
                patch.object(cfg, "PYTHON", Path(sys.executable)):
            w.voice_info()
            w.v_model.setCurrentIndex(w.v_model.findData("base"))
            w.voice_info()
            self.assertEqual(w.v_model.currentData(), "base")
            w.v_model.setCurrentIndex(w.v_model.findData("small"))
            available.remove("small")
            w.voice_info()
            self.assertEqual(w.v_model.currentData(), "base")
            self.assertFalse(w.v_model.model().item(w.v_model.findData("small")).isEnabled())
            available.remove("base")
            available.add("medium")
            w.voice_info()
            self.assertEqual(w.v_model.currentData(), "medium")
            self.assertTrue(w.v_wake.isEnabled())
            available.remove("medium")
            w.voice_info()
            self.assertFalse(w.v_wake.isEnabled())
            self.assertIn("Whisper", w.sound_info.text())

    def test_review_is_default(self):
        w = self.w
        with patch.object(w, "submit") as submit:
            w.transcript("Open YouTube.")
            submit.assert_not_called()
            self.assertEqual(w.entry.text(), "Open YouTube")
            self.assertEqual(w.phase, "review")
            w.entry.clear()
            self.assertEqual(w.phase, "idle")
            w.v_auto.setChecked(True)
            w.transcript("سیستم رو خاموش کن")
            submit.assert_not_called()
            w.entry.clear()
            w.transcript("سلام")
            submit.assert_called_once()

    @patch("jarvis.voice_config.installed", return_value=True)
    def test_keep_typed_command(self, installed):
        w = self.w
        w.audio_ready = True
        w.entry.setText("user is typing")
        self.assertFalse(w.start_listen(False))
        w.transcript("open calculator")
        self.assertEqual(w.entry.text(), "user is typing")
        self.assertIsNone(w.audio)

    @patch("jarvis.voice_config.installed", return_value=True)
    def test_f8_push_to_talk(self, installed):
        w = self.w
        w.audio_ready = True
        with patch.object(w, "isActiveWindow", return_value=True), patch.object(w, "launch_audio") as launch:
            self.app.sendEvent(w.entry, QKeyEvent(QEvent.KeyPress, Qt.Key_F8, Qt.NoModifier))
            self.assertEqual(launch.call_args.args[0]["op"], "listen")
            w.audio, w.op = Mock(), "listen"
            w.set_phase("listening")
            self.app.sendEvent(w.entry, QKeyEvent(QEvent.KeyRelease, Qt.Key_F8, Qt.NoModifier))
            w.audio.write.assert_called_once_with(b"1")
            self.assertEqual(w.phase, "finishing")
            w.partial = b""
            w.audio.readAllStandardOutput.return_value = b'{"event":"decoding"}\r\n'
            w.drain(w.audio)
            self.assertEqual(w.phase, "decoding")
            self.assertEqual(w.deadline.interval(), 90000)

    def test_early_release_and_timeout_are_not_silence(self):
        w = self.w
        w.audio, w.op, w.partial = Mock(), "listen", b""
        w.set_phase("loading")
        w.finish_recording()
        self.assertEqual(w.phase, "cancelled")
        w.audio = mic = Mock()
        w.op = "listen"
        w.set_phase("loading")
        mic.readAllStandardOutput.return_value = b'{"event":"stage","step":"open"}\n'
        w.drain(mic)
        self.assertEqual(w.audio_step, "open")
        w.deadline.start(15000)
        w.show_time_left()
        self.assertIn("15", w.voice_status.text())
        w.voice_timeout()
        mic.kill.assert_called_once()
        self.assertEqual(w.phase, "error")
        self.assertRegex(w.voice_status.text(), "Windows|ویندوز")
        self.assertFalse(w.startup_clock.isActive())
        self.assertIsNone(w.audio)
        self.assertTrue(w.rec.isEnabled())

    @unittest.skipIf(np is None, "Optional worker integration test requires NumPy")
    def test_real_process_mic_probe_press_repeat_release_and_review(self):
        # Only the hardware and the model are simulated. Exercise both real Qt pipes.
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        Path(tmp, "sounddevice.py").write_text("""
import time
class PortAudioError(Exception):
    pass
def query_devices(ident, kind):
    return {"default_samplerate": 48000, "max_input_channels": 2}
class RawInputStream:
    def __init__(self, device, channels, dtype, samplerate, blocksize):
        if samplerate != 48000 or channels != 2:
            raise PortAudioError("Unsupported mode")
        self.running = False
    def start(self):
        self.running = True
    def read(self, size):
        assert self.running and size == 3840
        time.sleep(.02)
        return bytes([0, 4, 0, 2]) * size, False
    def close(self):
        self.running = False
""", encoding="utf-8")
        Path(tmp, "faster_whisper.py").write_text("""
from types import SimpleNamespace
class WhisperModel:
    def __init__(self, *args, **kw):
        pass
    def transcribe(self, data, **kw):
        assert 3*1280 <= len(data) < 150*1280
        assert abs(data[0] - 768/32768) < 0.0001
        return [SimpleNamespace(text="ماشین حساب رو باز کن.", no_speech_prob=0.01)], SimpleNamespace(language="fa")
""", encoding="utf-8")
        self.enterContext(patch.dict(os.environ, {"PYTHONPATH": tmp}))
        self.enterContext(patch.object(cfg, "PYTHON", Path(sys.executable)))
        self.enterContext(patch.object(cfg, "installed", return_value=True))
        w = self.w
        self.enterContext(patch.object(w, "isActiveWindow", return_value=True))
        w.voice_info()

        def wait(condition):
            end = time.monotonic() + 10
            while not condition() and w.phase != "error" and time.monotonic() < end:
                self.app.processEvents()
                time.sleep(.005)
            self.assertTrue(condition(), (w.phase, w.voice_status.toolTip()))

        w.mic_test.click()
        self.assertEqual(w.deadline.interval(), 15000)
        wait(lambda: w.phase == "testing")
        wait(lambda: w.phase == "tested")
        self.assertFalse(w.entry.text())
        self.app.sendEvent(w.entry, QKeyEvent(QEvent.KeyPress, Qt.Key_F8, Qt.NoModifier))
        wait(lambda: w.phase == "listening" and sum(x > 0 for x in w.wave.samples) >= 4)
        mic = w.audio
        self.app.sendEvent(w.entry, QKeyEvent(QEvent.KeyRelease, Qt.Key_F8, Qt.NoModifier, "", True))
        self.assertIs(w.audio, mic)
        self.assertEqual(w.phase, "listening")
        self.app.sendEvent(w.entry, QKeyEvent(QEvent.KeyRelease, Qt.Key_F8, Qt.NoModifier))
        wait(lambda: w.phase == "review")
        self.assertEqual(w.entry.text(), "ماشین حساب رو باز کن")
        self.assertIsNone(w.audio)
        self.assertFalse(w.deadline.isActive())

    def test_disabling_wake_stops_listening(self):
        w = self.w
        w.v_wake.setChecked(False)
        w.toggle_wake(False)
        self.assertFalse(w.v_wake.isChecked())
        self.assertIsNone(w.audio)

    def test_mute_and_speech_guard(self):
        w = self.w
        w.audio_ready = True
        w.v_wake.setChecked(True)
        w.v_replies.setChecked(True)
        w.op = "wake"
        w.audio = old = Mock()
        w.set_phase("armed")
        with patch.object(w, "launch_audio") as launch:
            w.voice_reply("hello")
            old.kill.assert_called_once()
            self.assertEqual(launch.call_args.args[0]["op"], "speak")
        w.audio = current = Mock()
        current.readAllStandardOutput.return_value = b'{"event":"spoken"}\n'
        w.partial, w.final_event = b"", None
        w.job_finished(current, 0)
        self.assertTrue(w.later_wake.isActive())
        w.audio = new = Mock()
        w.mute_audio()
        new.kill.assert_called_once()
        self.assertFalse(w.later_wake.isActive())
        self.assertFalse(w.v_wake.isChecked())
        self.assertFalse(w.v_replies.isChecked())
        self.assertEqual(w.phase, "idle")

    def test_worker_partial_messages_and_late_result(self):
        w = self.w
        w.audio = old = Mock()
        w.op, w.partial, w.final_event = "listen", b"", None
        old.readAllStandardOutput.side_effect = [b'{"event":"listen', b'ing"}\n{"event":"result","text":"hello"}\n']
        w.drain(old)
        w.drain(old)
        self.assertEqual(w.phase, "listening")
        w.mute_audio()
        w.job_finished(old, 0)
        self.assertFalse(w.entry.text())
