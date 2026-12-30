"""Hands-free regressions with a disposable profile and no device or desktop actions."""
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from jarvis.memory import Memory
from jarvis.ui import Window
from jarvis import voice_worker as worker, voice_config as config
from jarvis.commands import Action, Planner
try:
    import numpy as np
except ImportError:
    np = None


class Background(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.db = Memory(":memory:")
        self.addCleanup(self.db.close)
        self.w = Window(self.db, scan=False)
        self.w.playback_ducker = Mock()
        self.addCleanup(self.w.close)
        self.w.audio_ready = True
        self.w.v_wake.setChecked(True)
        self.w.v_auto.setChecked(True)
        self.process = self.enterContext(patch("jarvis.voice_ui.QProcess")).return_value
        self.enterContext(patch("jarvis.voice_config.installed", return_value=True))
        self.enterContext(patch("jarvis.windows.registered_chrome_apps", return_value=set()))
        self.dispatch = self.enterContext(patch.object(self.w, "dispatch", side_effect=lambda action, browser: action))
        self.reply = self.enterContext(patch.object(self.w, "voice_reply"))
        self.enterContext(patch("jarvis.desktop.focus", return_value=False))

    def event(self, name, **data):
        data.update(event=name, turn=getattr(self.w, "voice_serial", 0))
        self.process.readAllStandardOutput.return_value = (json.dumps(data) + "\n").encode()
        self.w.drain(self.process)
        self.process.readAllStandardOutput.return_value = b""

    def test_review_recurring_misheard_command_learn_and_reopen(self):
        w = self.w
        review = w.voice_review
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        review.path = folder / "test.voice-review.sqlite3"
        raw = "یوتوب رو باس کن"
        w.log_voice_result("diagnostic", {"event": "result", "text": raw}, False, None)
        self.assertFalse(review.path.exists())
        review.enabled.setChecked(True)
        event = dict(event="result", text="یوتیوب رو باز کن", first_pass=raw, review_only=True)
        for _ in range(2):
            w.log_voice_result("diagnostic", event, False, None)
        review.close()
        review.reload()
        self.assertEqual(review.entries.count(), 1)
        self.assertIn("×2", review.entries.currentText())
        self.assertEqual(review.heard.text(), raw)
        review.meant.setText("یوتیوب رو باز کن")
        review.apply()
        self.assertEqual(review.entries.count(), 0)
        self.assertEqual(w.assess_voice(raw).action.target, "https://www.youtube.com/")
        self.assertEqual(self.db.settings()["voice_rules"], raw + " => یوتیوب رو باز کن")
        self.assertTrue(w.start_listen(True))
        self.event("result", text=raw)
        w.job_finished(self.process, 0)
        self.assertEqual(self.dispatch.call_args.args[0].target, "https://www.youtube.com/")
        self.assertEqual(review.entries.count(), 0)
        review.close()

    def test_review_without_transcript_and_storage_cap(self):
        review = self.w.voice_review
        review.enabled.setChecked(True)
        self.w.log_voice_result("diagnostic", {"event": "silence", "signal": "weak"}, False, None)
        self.assertEqual(review.entries.count(), 1)
        self.assertFalse(review.learn.isEnabled())
        for n in range(105):
            review.record("test " + str(n), "unmatched")
        self.assertEqual(review.entries.count(), 100)
        review.enabled.setChecked(False)
        review.record("discard me", "uncertain")
        self.assertNotIn("discard me", [review.entries.itemData(i)[1] for i in range(review.entries.count())])
        with patch("jarvis.voice_review.ask", return_value=True):
            review.clear_log()
        self.assertEqual(review.entries.count(), 0)

    def test_saved_correction_recovers_weak_reading_for_review(self):
        w = self.w
        raw = "یوتوب رو باس کن"
        w.voice_prefs["voice_rules"] = raw + " => یوتیوب رو باز کن"
        self.assertTrue(w.start_listen(True))
        self.event("silence", signal="unclear", raw=raw)
        w.job_finished(self.process, 0)
        self.dispatch.assert_not_called()
        self.assertEqual(w.pending_review[1].action.target, "https://www.youtube.com/")

    def test_background_never_reveals_window(self):
        w = self.w
        for ring in (True, False):
            for event in ("listening", "result"):
                with self.subTest(ring=ring, event=event):
                    w.hide()
                    w.mini.setVisible(ring)
                    w.go(2)
                    self.assertTrue(w.start_listen(True))
                    with patch.object(w, "show_main", wraps=w.show_main) as reveal, \
                            patch.object(w, "activateWindow", wraps=w.activateWindow) as focus:
                        self.event(event, text="یوتیوب رو باز کن")
                        if event == "result":
                            w.job_finished(self.process, 0)
                        self.assertEqual((reveal.call_count, focus.call_count), (0, 0))
                        self.assertFalse(w.isVisible())
                        self.assertEqual(w.mini.isVisible(), ring)
                        self.assertEqual(w.pages.currentIndex(), 2)
                w.abort_job()
                w.entry.clear()

    def test_duck_only_for_live_wake_capture_and_release_before_dispatch(self):
        w = self.w
        self.assertTrue(w.duck_audio.isChecked())
        w.start_listen(True)
        self.event("armed")
        w.playback_ducker.begin.assert_not_called()
        self.event("listening")
        w.playback_ducker.begin.assert_called_once_with(config.PYTHON)
        self.event("decoding")
        w.playback_ducker.end.assert_called_once()
        self.dispatch.assert_not_called()
        w.abort_job()
        w.playback_ducker.reset_mock()
        w.duck_audio.setChecked(False)
        w.start_listen(True)
        self.event("listening")
        w.playback_ducker.begin.assert_not_called()

    def test_exactly_once_warm_turns_keep_draft_and_destination(self):
        w = self.w
        w.official.setChecked(True)
        w.entry.setText("unfinished draft")
        w.go(2)
        w.show_mini()
        position = w.mini.geometry()
        w.planner.apps["youtube"] = Action("link", "YouTube", "other.lnk")
        for count, words in enumerate(("یوتیوب رو باز کن", "هی جارویس یو تیوب رو باز بکن"), 1):
            self.assertTrue(w.start_listen(True))
            self.event("listening")
            self.reply.assert_not_called()
            self.event("result", text=words)
            self.event("result", text="open google")
            self.event("parked")
            self.assertEqual(self.dispatch.call_count, count)
            self.assertEqual(self.dispatch.call_args.args, (Action("web", "YouTube", "https://www.youtube.com/"), "chrome"))
            self.assertIs(w.parked, self.process)
            self.assertTrue(w.later_wake.isActive())
            self.reply.reset_mock()
        self.assertEqual(self.process.start.call_count, 1)
        self.assertEqual((w.entry.text(), w.pages.currentIndex(), w.mini.geometry()), ("unfinished draft", 2, position))

    def test_revocation_view_and_late_callbacks(self):
        w = self.w
        for change in (w.show_main, w.toggle_sleep, w.mute_audio, lambda: self.db.save(browser="system")):
            w.show_mini()
            w.v_wake.setChecked(True)
            w.v_auto.setChecked(True)
            w.start_listen(True)
            self.event("listening")
            self.event("result", text="open youtube")
            change()
            w.job_finished(self.process, 0)
            self.dispatch.assert_not_called()
            if w.asleep:
                w.resume_wake()
                self.assertIsNone(w.audio)
                w.toggle_sleep()

    def test_transient_ring_preserves_turn_and_rests_after_execution(self):
        w = self.w
        w.hide()
        w.transient_mode = True
        w.mini.motion = False
        with patch.object(w, "show_main") as restore:
            w.start_listen(True)
            self.event("armed")
            self.assertFalse(w.mini.isVisible())
            self.event("listening")
            self.assertTrue(w.mini.isVisible())
            self.assertEqual(w.view_mode(), "on-wake")
            self.event("result", text="open youtube")
            self.event("parked")
            self.dispatch.assert_called_once()
            self.assertIn("YouTube", w.heard_label.text())
            self.assertTrue(w.heard_label.isVisible())
            w.clear_caption()
            self.assertTrue(w.ring_rest.isActive())
            w.rest_transient()
            self.assertFalse(w.mini.isVisible())
            self.assertTrue(w.later_wake.isActive())
            restore.assert_not_called()

    def test_passive_caption_is_optional_plain_text_and_expires(self):
        w = self.w
        w.show_mini()
        with patch.object(w, "show_main") as reveal:
            w.caption_transcript("test")
            self.assertFalse(w.heard_label.isVisible())
            w.show_heard.setChecked(True)
            w.caption_transcript("<b>یوتیوب</b>")
            self.assertTrue(w.heard_label.isVisible())
            self.assertIn("<b>یوتیوب</b>", w.heard_label.text())
            self.assertTrue(w.caption_clock.isActive())
            w.clear_caption()
            self.assertFalse(w.heard_label.isVisible())
            w.mini.hide()
            w.caption_transcript("tray")
            self.assertFalse(w.heard_label.isVisible())
            w.mute_audio()
            self.assertEqual(w.heard_label.text(), "")
            reveal.assert_not_called()

    def test_review_expiry_and_global_confirm(self):
        w = self.w
        self.db.save(confirm="yes")
        for complete in (w.expire_voice_review, w.accept_voice_review):
            w.start_listen(True)
            self.event("result", text="open youtube")
            self.event("parked")
            self.assertTrue(w.pending_review)
            self.assertFalse(w.later_wake.isActive())
            self.dispatch.assert_not_called()
            complete()
            self.assertTrue(w.later_wake.isActive())
        w.accept_voice_review()
        self.dispatch.assert_called_once()
        self.assertEqual(self.db.settings()["confirm"], "yes")

    def test_song_search_uses_recognized_title_once(self):
        w = self.w
        w.show_mini()
        w.start_listen(True)
        with patch.object(w, "show_main") as reveal:
            self.event("result", text="برو توی یوتیوب، آهنگ باران رو پیدا کن")
            self.event("parked")
            expected = w.planner.plan("برو توی یوتیوب، آهنگ باران رو پیدا کن")
            self.assertIn("آهنگ باران", expected.label)
            self.assertIsNone(w.pending_review)
            w.accept_voice_review()
            self.dispatch.assert_called_once_with(expected, "chrome")
            reveal.assert_not_called()

    def test_everyday_commands_dispatch_from_hidden_ring(self):
        w = self.w
        w.show_mini()
        self.db.save(controls="yes")
        with patch.object(w, "start_device_action") as media, patch("jarvis.desktop.control") as volume:
            for words, method, target in (
                ("Play the music.", media, "active:play"),
                ("ساندکلود رو مکث کن", media, "soundcloud:pause"),
                ("previous track on soundcloud", media, "soundcloud:previous"),
                ("آهنگ رو عوض کن", media, "active:next"),
                ("open the YouTube.", self.dispatch, "https://www.youtube.com/"),
                ("جیمیل رو باز کن", self.dispatch, "https://mail.google.com/"),
                ("search for jazz", self.dispatch, "https://www.google.com/search?q=jazz"),
                ("turn the volume down", volume, "down"),
                ("صدا رو زیاد کن", volume, "up"),
            ):
                with self.subTest(words=words):
                    method.reset_mock()
                    self.assertTrue(w.start_listen(True))
                    self.event("result", text=words)
                    self.event("parked")
                    method.assert_called_once()
                    value = method.call_args.args[0]
                    self.assertEqual(value if method is volume else value.target, target)
                    self.assertIsNone(w.pending_review)
                    self.assertFalse(w.isVisible())
        self.db.save(controls="no")
        with patch("jarvis.desktop.control") as volume:
            w.start_listen(True)
            self.event("result", text="volume up")
            self.event("parked")
            volume.assert_not_called()
            self.assertTrue(w.heard_label.text())

    def test_personal_command_round_trip_and_permissions(self):
        w = self.w
        w.go(1)
        w.kind.setCurrentIndex(w.kind.findData("command"))
        w.alias.setText("وقت سکوت")
        w.command_target.setCurrentIndex(w.command_target.findData("pause soundcloud"))
        w.save_shortcut()
        self.assertEqual(self.db.shortcuts()["وقت سکوت"], ("command", "pause soundcloud"))
        decision = w.assess_voice("وقت سکوت")
        self.assertEqual((decision.route, decision.action.target), ("allowed", "soundcloud:pause"))
        w.load_shortcut(w.listing.item(0))
        self.assertEqual(w.command_target.currentData(), "pause soundcloud")
        self.db.put("اتصال من", "command", "set proxy")
        self.assertEqual(w.assess_voice("اتصال من").route, "confirm")
        self.db.put("broken", "command", "unsupported")
        self.assertEqual(w.planner.plan("broken").kind, "info")

    def test_proxy_requires_one_specific_approval(self):
        w = self.w
        with patch.object(w, "start_device_action") as change:
            w.show_mini()
            w.start_listen(True)
            self.event("result", text="clear proxy")
            self.event("parked")
            self.assertEqual(w.pending_review[1].route, "confirm")
            change.assert_not_called()
            w.accept_voice_review()
            w.accept_voice_review()
            change.assert_called_once()
            self.assertEqual(change.call_args.args[0].target, "clear")
        with patch("jarvis.ui.ask", return_value=False), patch.object(w, "start_device_action") as change:
            w.entry.setText("پروکسی سیستم رو ست کن")
            w.submit()
            change.assert_not_called()

    def test_authorized_spoken_proxy_controls_follow_quick_actions(self):
        w = self.w
        self.db.save(controls="yes")
        self.db.put("اتصال من", "command", "set proxy")
        w.show_mini()
        with patch.object(w, "start_device_action") as change, patch("jarvis.ui.ask") as approve:
            for phrase, target in (("اتصال من", "set"), ("clear proxy", "clear")):
                w.start_listen(True)
                self.event("result", text=phrase)
                self.event("parked")
                self.assertIsNone(w.pending_review)
                self.assertEqual(change.call_args.args[0].target, target)
            w.transcript("set proxy")
            self.assertEqual(change.call_count, 3)
            approve.assert_not_called()

    def test_editable_command_uses_the_same_spoken_form_as_wake(self):
        w = self.w
        with patch.object(w, "submit") as dispatch:
            w.transcript("یوتوبو باز کن", review_only=True, first_pass="YouTube example")
        dispatch.assert_not_called()
        self.assertEqual(w.planner.plan(w.entry.text()).target, "https://www.youtube.com/")
        self.assertIn("YouTube example", w.voice_status.text())

    def test_secondary_speech_requires_review_even_when_auto_is_on(self):
        w = self.w
        self.enterContext(patch("jarvis.windows.registered_chrome_apps", return_value={("Default", "a" * 32)}))
        w.show_mini()
        w.start_listen(True)
        self.event("result", text="YouTube باز کن.", review_only=True)
        self.event("parked")
        self.dispatch.assert_not_called()
        self.assertEqual(w.pending_review[1].route, "confirm")
        self.assertFalse(w.review_button.isHidden())
        self.assertIn("YouTube", w.review_button.text())
        self.assertNotIn("Default", w.review_button.text())
        self.assertNotIn("Enter", w.voice_status.text())
        w.review_button.click()
        self.dispatch.assert_called_once()
        self.assertEqual(self.dispatch.call_args.args[0].kind, "chrome_app")
        self.assertTrue(w.review_button.isHidden())

    def test_local_briefing_follows_up_without_showing_main_window(self):
        w = self.w
        w.show_mini()
        for phrase, visible in (("give me an update", True), ("جزئیاتش رو بگو", True), ("گزارش رو ببند", False)):
            w.start_listen(True)
            self.event("result", text=phrase)
            self.event("parked")
            self.assertEqual(w.briefing_panel.isVisible(), visible)
            self.assertFalse(w.isVisible())
            if phrase.startswith("جزئیات"):
                self.assertIn("پردازنده", w.briefing_panel.system.text())
        self.dispatch.assert_not_called()
        self.assertEqual(self.reply.call_count, 3)

    def test_world_weather_routes_and_missing_readings(self):
        from jarvis.briefing import weather_summary
        import json

        for phrase in ("give me a world update", "یه آپدیت از دنیا بده", "هوای شهرها رو بگو"):
            decision = self.w.assess_voice(phrase)
            self.assertEqual((decision.route, decision.action.target), ("allowed", "weather"))
        data = [{"current": {"time": "2025-01-20T15:00", "temperature_2m": t}} for t in (3.5, -2, 11)]
        display, spoken = weather_summary(json.dumps(data), True)
        self.assertIn("UTC", display)
        self.assertIn("هلسینکی -2 درجه", spoken)
        data[0]["current"]["temperature_2m"] = None
        with self.assertRaises(ValueError):
            weather_summary(json.dumps(data), False)

    def test_installed_chrome_service_then_official_site(self):
        from jarvis import windows
        from subprocess import Popen
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        app_id = "a" * 32
        shortcut = root / "Chrome Apps" / "YouTube.lnk"
        shortcut.parent.mkdir()
        shortcut.touch()
        self.w.planner.apps["youtube"] = Action("link", "YouTube", str(shortcut))
        url = "https://www.youtube.com/"
        installed = {("Profile 2", app_id)}
        with patch.object(windows, "menu_roots", return_value=[root]), \
                patch.object(windows, "registered_chrome_apps", return_value=installed), \
                patch.object(windows, "chrome_path", return_value=root / "chrome.exe"), \
                patch.object(windows.subprocess, "Popen", spec=Popen) as launch, \
                patch.object(windows, "open_url") as web:
            for phrase in ("Open the YouTube.", "یوتیوب رو باز کن"):
                choice = self.w.assess_voice(phrase)
                self.assertEqual((choice.route, choice.action.kind), ("allowed", "chrome_app"))
            if os.name == "nt":
                windows.launch(choice.action, "chrome")
                launch.assert_called_once_with([str(root / "chrome.exe"), "--profile-directory=Profile 2",
                                                "--app-id=" + app_id])
                web.assert_not_called()
            installed.clear()
            self.assertEqual(self.w.assess_voice("open YouTube").action, Action("web", "YouTube", url))
            if os.name == "nt":
                self.assertEqual(windows.launch(choice.action, "chrome").kind, "web")
                web.assert_called_once_with(url, "chrome")
            self.w.planner.apps.clear()
            self.assertEqual(self.w.assess_voice("open YouTube").action.target, url)

    def test_saved_video_and_keyless_search(self):
        from jarvis.cloud_api import Blocked
        w = self.w
        self.db.put("rain", "web", "https://youtu.be/AbCdefG_123")
        with patch("jarvis.cloud_keys.read", side_effect=Blocked) as lookup:
            w.entry.setText("play Rain on YouTube")
            w.submit()
            self.assertEqual(self.dispatch.call_args.args[0].target, "https://www.youtube.com/watch?v=AbCdefG_123&autoplay=1")
            lookup.assert_not_called()
            w.show_mini()
            w.start_listen(True)
            self.event("result", text="play sunshine on YouTube")
            self.event("parked")
            self.assertEqual(self.dispatch.call_args.args[0].target, "https://www.youtube.com/results?search_query=sunshine")
            self.assertEqual(self.dispatch.call_count, 2)
            lookup.assert_called_once_with("youtube-catalogue")

    def test_silence_and_persistent_device_error(self):
        w = self.w
        w.start_listen(True)
        self.event("silence", signal="silent")
        self.event("parked")
        self.assertTrue(w.later_wake.isActive())
        for retry in (True, False):
            w.start_listen(True)
            self.event("error", step="input")
            w.job_finished(self.process, 1)
            self.assertEqual(w.later_wake.isActive(), retry)
        self.dispatch.assert_not_called()
        self.assertFalse(w.v_wake.isChecked())

    def test_background_question_and_diagnostic_do_not_submit(self):
        w = self.w
        w.chat_enabled, w.model = True, "local"
        w.allow_questions.setChecked(True)
        w.start_listen(True)
        with patch.object(w.ai, "start") as ask:
            self.event("result", text="چرا آسمان آبی است؟")
            self.event("parked")
            self.assertEqual(ask.call_args.args[0], "chat")
        w.chat_finished("chat", "open youtube", False)
        self.reply.assert_called_once_with("open youtube", chat=True, from_voice=True)
        w.voice_experiment("diagnostic")
        self.event("result", text="هی جارویس یو تیوب رو باز بکن")
        w.job_finished(self.process, 0)
        self.assertIn("https://www.youtube.com/", w.diagnostic.toPlainText())
        self.dispatch.assert_not_called()

    def test_sensitive_and_negative_turns_after_wake_never_dispatch(self):
        w = self.w
        for phrase in ("یوتیوب رو باز نکن", "گفتم یوتیوب رو باز کن؟", "هی جارویس", "open youtub", "shutdown computer"):
            w.start_listen(True)
            self.event("result", text=phrase)
            self.event("parked")
            w.expire_voice_review()
        self.dispatch.assert_not_called()
        w.voice_prefs["voice_rules"] = "باز نکن => باز کن"
        w.transcript("یوتیوب رو باز نکن")
        self.assertEqual(w.entry.text(), "یوتیوب رو باز نکن")
        self.dispatch.assert_not_called()

    def test_stale_serial_and_changed_review_target(self):
        w = self.w
        w.start_listen(True)
        original_serial = w.voice_serial
        self.event("silence", signal="silent")
        self.event("parked")
        self.db.save(confirm="yes")
        w.start_listen(True)
        self.process.readAllStandardOutput.return_value = (json.dumps(dict(
            event="result", turn=original_serial, text="open youtube"))+"\n").encode()
        w.drain(self.process)
        self.assertIsNone(w.final_event)
        self.event("result", text="open youtube")
        self.event("parked")
        self.db.save(browser="system")
        w.accept_voice_review()
        self.dispatch.assert_not_called()

    def test_destination_change_during_planning_cancels_turn(self):
        w = self.w
        plan = w.planner.plan
        def changed(raw, **kwargs):
            action = plan(raw, **kwargs)
            self.db.save(browser="system")
            return action
        w.start_listen(True)
        with patch.object(w.planner, "plan", side_effect=changed) as planner:
            self.event("result", text="open youtube")
            self.event("parked")
        planner.assert_called_once()
        self.dispatch.assert_not_called()

    def test_enrollment_requires_consent_and_can_be_deleted(self):
        w = self.w
        with patch("jarvis.voice_ui.ask", return_value=False):
            w.voice_experiment("enroll")
        self.assertIsNone(w.audio)
        for i in range(3):
            with patch("jarvis.voice_ui.ask", return_value=True):
                w.voice_experiment("enroll")
            self.event("pattern", match=True, sample=[[i]])
            w.job_finished(self.process, 0)
        self.assertEqual(len(json.loads(self.db.settings()["voice_patterns"])), 3)
        w.delete_patterns()
        self.assertFalse(w.patterns or w.samples_in_progress)
        self.assertEqual(self.db.settings()["voice_patterns"], "[]")

    def test_ready_profile_starts_hands_free_and_mute_survives_restart(self):
        w = self.w
        self.assertTrue(w.remember_voice.isChecked())
        self.assertEqual(self.db.settings()["voice_wake"], "yes")
        w.close()
        other = Window(self.db, scan=False)
        self.addCleanup(other.close)
        other.audio_ready = True
        other.v_wake.setEnabled(True)
        other.restore_voice()
        self.assertTrue(other.v_wake.isChecked() and other.v_auto.isChecked() and other.later_wake.isActive())
        other.mute_audio()
        self.assertEqual(self.db.settings()["voice_wake"], "no")
        reopened = Window(self.db, scan=False)
        self.addCleanup(reopened.close)
        reopened.present()
        self.assertFalse(reopened.v_wake.isChecked() or reopened.v_auto.isChecked())

    def test_stopping_a_turn_keeps_listening_and_speech_preferences(self):
        w = self.w
        w.choose_speech("voice")
        w.v_auto.setChecked(True)
        w.v_wake.setChecked(True)
        w.persist_voice()
        w.start_listen(True)
        w.stop_voice_turn()
        self.assertIsNone(w.audio)
        self.assertTrue(w.later_wake.isActive())
        w.close()
        saved = self.db.settings()
        self.assertEqual((saved["voice_wake"], saved["voice_auto"], saved["speech_mode"]), ("yes", "yes", "voice"))


class SpeechPolicy(unittest.TestCase):
    def setUp(self):
        self.db = Memory(":memory:")
        self.addCleanup(self.db.close)
        self.planner = Planner(self.db)

    def test_negation_quote_question_multiple_commands_and_near_names(self):
        for text in ("یوتیوب رو باز نکن", "گفتم یوتیوب رو باز کن؟", "جارویس", "هی جارویس", "«یوتیوب رو باز کن»",
                     "نه، یوتیوب رو باز کن", "نمی‌خوام یوتیوب رو باز کن", "open youtube and open google",
                     "open youtub", "shutdown computer", "open https://www.youtube.com/", "again", "توی یوتیوب"):
            with self.subTest(text=text):
                result = config.speech_decision(text, self.planner, "باز نکن => باز کن")
                self.assertNotEqual(result.route, "allowed")
        self.assertEqual(config.speech_decision("چرا آسمان آبی است؟", self.planner).text, "چرا آسمان آبی است؟")

    def test_normalization_and_explicit_web_pin(self):
        self.planner.apps["youtube"] = Action("exe", "YouTube", "local.exe")
        for words in ("هی جارویس، يو تيوب رو باز بكن.", "Hey Jarvis, open YouTube", "جارویس یوتوب رو باز کن"):
            self.assertEqual(config.speech_decision(words, self.planner).action.target, "https://www.youtube.com/")
            self.assertNotEqual(config.speech_decision(words, self.planner, official=False).route, "allowed")
        self.assertEqual(self.planner.plan("یوتیوب رو باز کن").target, "local.exe")

    def test_conversational_open_and_youtube_titles(self):
        from urllib.parse import urlsplit, parse_qs
        for words in ("لطفاً یوتیوبو باز کن", "هی جارویس، برنامه یو توب رو برام باز کن", "کروم رو باز نکن"):
            result = config.speech_decision(words, self.planner)
            if "نکن" in words:
                self.assertEqual(result.route, "repeat")
            else:
                self.assertEqual((result.route, result.action.target), ("allowed", "https://www.youtube.com/"))
        for words in ("برو توی یوتیوب، آهنگ باران رو باز کن", "داخل یو تیوب آهنگ باران را برای من پخش کن",
                      "آهنگ باران رو از یوتیوب پخش کن", "play باران on YouTube"):
            result = config.speech_decision(words, self.planner)
            self.assertEqual((result.route, result.action.kind, result.action.target), ("allowed", "youtube_play", "باران"))
        for words in ("برو توی یوتیوب، آهنگ باران رو پیدا کن", "توی یوتیوب آهنگ باران رو پیدا کن"):
            result = config.speech_decision(words, self.planner)
            self.assertEqual(result.route, "allowed")
            parsed = urlsplit(result.action.target)
            self.assertEqual((parsed.netloc, parsed.path), ("www.youtube.com", "/results"))
            self.assertEqual(parse_qs(parsed.query), {"search_query": ["آهنگ باران"]})
        for words in ("برو توی یوتیوب، آهنگ باران رو باز نکن", "گفتم توی یوتیوب آهنگ باران رو باز کن؟",
                      "برو توی یوتیوب آهنگ باران رو باز کن و کروم رو باز کن"):
            self.assertIn(config.speech_decision(words, self.planner).route, ("repeat", "question"))

    def test_grants_are_bound_to_source_name_and_exact_target(self):
        action = Action("exe", "Editor", r"C:\Apps\editor.exe")
        self.planner.apps["editor"] = action
        grants = [["editor", "exe", action.target]]
        def decision():
            return config.speech_decision("open Editor", self.planner, grants=grants)
        self.assertEqual(decision().action, action)
        self.assertEqual(decision().route, "allowed")
        self.planner.apps["editor"] = Action("exe", "Editor", r"C:\Elsewhere\editor.exe")
        self.assertNotEqual(decision().route, "allowed")
        self.db.put("editor", "exe", action.target)
        self.assertNotEqual(decision().route, "allowed")
        grants[:] = [["editor", "shortcut-exe", action.target]]
        self.assertEqual(decision().route, "allowed")
        grants.clear()
        self.assertNotEqual(decision().route, "allowed")

    def test_explicit_personal_destinations_and_named_services(self):
        self.db.put("the youtube", "folder", r"C:\Music")
        self.assertEqual(self.planner.plan("open the YouTube.").target, r"C:\Music")
        self.assertEqual(config.speech_decision("open the YouTube.", self.planner).action.target, r"C:\Music")
        for name, kind, target in (("records", "folder", r"C:\Records"), ("news", "web", "https://example.org/")):
            self.db.put(name, kind, target)
            decision = config.speech_decision("open " + name, self.planner)
            self.assertEqual((decision.route, decision.action.kind, decision.action.target), ("allowed", kind, target))
        for words, kind in (("show reminders", "inbox"), ("remind me to call Alex", "reminder"),
                            ("new tab", "web"), ("راهنما", "info"), ("system status", "status")):
            with self.subTest(words=words):
                decision = config.speech_decision(words, self.planner)
                self.assertEqual((decision.route, decision.action.kind), ("allowed", kind))

    def test_chrome_pin_and_declined_conflict(self):
        from pathlib import PureWindowsPath
        chrome = PureWindowsPath(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
        with patch.dict(os.environ, {"ProgramFiles": r"C:\Program Files"}), patch("jarvis.windows.chrome_path", return_value=chrome):
            plan = config.speech_decision("کروم رو باز کن", self.planner)
            self.assertEqual((plan.action.target, plan.route), (str(chrome), "allowed"))
            self.db.put("کروم", "alias", "google")
            self.assertNotEqual(config.speech_decision("کروم رو باز کن", self.planner).route, "allowed")

    def test_restore_cannot_grant_microphone_or_import_patterns(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        existing = Memory(root/"live.sqlite3")
        self.addCleanup(existing.close)
        existing.save(voice_remember="yes", voice_wake="no", voice_auto="no")
        self.db.save(voice_remember="yes", voice_wake="yes", voice_auto="yes",
                     voice_grants='[["other","exe","new"]]', voice_patterns="[[1]]", voice_speed="120")
        self.db.backup(root/"other.sqlite3")
        existing.restore(root/"other.sqlite3")
        saved = existing.settings()
        self.assertEqual((saved["voice_wake"], saved["voice_auto"]), ("no", "no"))
        self.assertFalse(any(k in saved for k in ("voice_grants", "voice_patterns")))
        self.assertEqual(saved["voice_speed"], "120")


@unittest.skipIf(np is None, "Signal tests require NumPy")
class Signals(unittest.TestCase):
    def test_clear_bilingual_imperative_with_matching_subject_can_run(self):
        from types import SimpleNamespace
        def segments(text):
            return [SimpleNamespace(text=text, no_speech_prob=.02, avg_logprob=-.25, compression_ratio=1)]
        model = Mock()
        def transcribe(pcm, *, review_decoders, **kw):
            review_decoders.update(fa=iter(segments("یوتیوب، رو باز کن")), en=iter(segments("YouTube example.")))
            return segments("YouTube example."), SimpleNamespace(language="en", language_probability=.2)
        model.transcribe.side_effect = transcribe
        audit, timing = {}, {}
        with patch.object(worker, "load_asr", return_value=model) as load:
            result = worker.recognize(np.ones(16000, np.int16), "fa-en", model_name="large-v3-turbo",
                                      strict=True, audit=audit, timing=timing)
        load.assert_called_once()
        self.assertEqual(result, "یوتیوب، رو باز کن")
        self.assertEqual((audit["first_pass"], timing["language"]), ("YouTube example.", "fa"))
        self.assertNotIn("review_command", audit)
        self.assertEqual(worker.command_target(audit["raw"]), ("open", "YouTube"))
        audit.clear()
        with patch.object(worker, "load_asr", return_value=model):
            manual = worker.recognize(np.ones(16000, np.int16), "fa-en", model_name="large-v3-turbo",
                                      audit=audit)
        self.assertEqual(worker.command_target(manual), ("open", "YouTube"))
        self.assertNotIn("review_command", audit)

    def test_disagreement_or_negation_vetoes_a_suggestion(self):
        from types import SimpleNamespace
        def reading(text):
            return [SimpleNamespace(text=text, no_speech_prob=.01, avg_logprob=-.3, compression_ratio=1)]
        for other in ("open SoundCloud", "don't open YouTube", "یوتیوب رو باز نکن"):
            with self.subTest(other=other):
                decoders = {"fa": reading("یوتیوب رو باز کن"), "en": reading(other)}
                self.assertEqual(worker.command_alternative(decoders, "YouTube"), (None, True))

    def test_bilingual_switches_each_turn_and_reviews_out_of_pair_detection(self):
        from types import SimpleNamespace
        audio = np.ones(16000, np.int16)
        segment = SimpleNamespace(text="pause", no_speech_prob=.01, avg_logprob=-.2, compression_ratio=1)
        model = Mock()
        fa, en = (SimpleNamespace(language=c) for c in ("fa", "en"))
        other = SimpleNamespace(language="fr", all_language_probs=[("en", .3), ("fa", .05)])
        model.transcribe.side_effect = [([segment], fa), ([segment], en), ([], other), ([segment], en)]
        with patch.object(worker, "load_asr", return_value=model):
            for lang in ("fa", "en"):
                timing = {}
                self.assertEqual(worker.recognize(audio, "fa-en", strict=True, timing=timing), "pause")
                self.assertEqual(timing["language"], lang)
            audit = {}
            self.assertEqual(worker.recognize(audio, "fa-en", strict=True, audit=audit), "")
            self.assertEqual(audit["raw"], "pause")
            self.assertEqual(model.transcribe.call_args.kwargs["language"], "en")

    def test_second_model_can_offer_but_never_execute_a_short_uncertain_command(self):
        from types import SimpleNamespace
        def segment(text):
            return [SimpleNamespace(text=text, no_speech_prob=.01, avg_logprob=-.55, compression_ratio=1)]
        first, second = Mock(), Mock()
        first.transcribe.side_effect = [([], SimpleNamespace(language="ru", all_language_probs=[("en", .2), ("fa", .08)])),
                                      (segment("YouTube was gone."), None)]
        second.transcribe.side_effect = [(segment("YouTube باز کن."), None), (segment("YouTube."), None)]
        with patch.object(worker, "load_asr", side_effect=[first, second]), patch.object(worker, "installed", return_value=True):
            audit, timing = {}, {}
            result = worker.recognize(np.ones(16000, np.int16), "fa-en", model_name="large-v3-turbo",
                                      strict=True, audit=audit, timing=timing)
        self.assertEqual(result, "")
        self.assertTrue(audit["review_command"])
        self.assertEqual((audit["raw"], timing["language"]), ("YouTube باز کن.", "fa"))
        self.assertEqual(second.transcribe.call_args.kwargs["language"], "fa")

    def test_native_rate_stereo_speech_at_44100_and_48000(self):
        for rate in (44100, 48000):
            n = round(rate*.08)
            stream = Mock()
            levels = [0]*5 + [800]*4 + [0]*8
            stream.read.side_effect = [(np.tile(np.array([v, v//2], np.int16), n), False) for v in levels]
            audio = worker.collect(stream, n, threading.Event(), endpoint=True, channels=2, emit=Mock())
            np.testing.assert_array_equal(audio, np.repeat([0]*5+[600]*4+[0]*8, worker.BLOCK))

    def test_user_pause_keeps_both_halves_of_request(self):
        for pause in config.PAUSE_TIMES:
            stream = Mock()
            tail = pause // 80
            levels = [800]*4 + [0]*(tail-1) + [900]*3 + [0]*tail
            stream.read.side_effect = [(np.full(1280, v, np.int16), False) for v in levels]
            audio = worker.collect(stream, 1280, threading.Event(), endpoint=True, pause_ms=pause, emit=Mock())
            np.testing.assert_array_equal(audio[::1280], levels)

    def test_native_rates_suppress_aliases_and_preserve_speech_band(self):
        for rate in (44100, 48000):
            t = np.arange(round(rate*.08)) / rate
            def rms_after(hz):
                x = (12000*np.sin(2*np.pi*hz*t)).astype(np.int16)
                y = worker.resample(x,1280)[32:-32].astype(float)
                return np.sqrt(np.mean(y**2))
            self.assertGreater(rms_after(1000), 8000)
            self.assertLess(rms_after(12000), 40)

    def test_pause_and_contiguous_command_preserve_first_syllable(self):
        for pause in (0, 9):
            values = [8000]*8 + [0]*12 + [210, 380] + [0]*pause + [600]*5 + [0]*4 + [690]*3 + [0]*8
            stream, wake = Mock(), Mock()
            stream.read.side_effect = [(np.full(1280, v, np.int16), False) for v in values]
            wake.predict.side_effect = [{"hey": s} for s in [0]*20 + [.9, .9]]
            events, timing = [], {}
            data = worker.collect(stream, 1280, threading.Event(), wake, timing=timing,
                                  emit=lambda e, **kw: events.append(e))
            self.assertEqual(events.count("listening"), 1)
            np.testing.assert_array_equal(data[::1280], values[20:])
            self.assertEqual(timing["tail_ms"], 640)

    def test_command_after_loud_music_is_lowered(self):
        # Soft speech begins immediately, before the new ambient floor is known.
        levels = [1800]*12 + [1900]*2 + [520]*4 + [40]*8
        stream, detector, timing = Mock(), Mock(), {}
        stream.read.side_effect = [(np.full(1280, n, np.int16), False) for n in levels]
        detector.predict.side_effect = [{"hey": s} for s in [0]*12 + [.9, .9]]
        audio = worker.collect(stream, 1280, threading.Event(), detector, emit=Mock(), timing=timing)
        self.assertIsNotNone(audio)
        self.assertEqual(timing["tail_ms"], 640)
        self.assertEqual(np.count_nonzero(audio == 520), 4*1280)

    def test_bare_acoustic_head_wakes_independently_on_sustained_name(self):
        for scores, expected in [
            ([(.045, .998), (.015, .997)], True),
            ([(.001, .998), (.002, .997)], False),
            ([(0, .994), (0, .995), (0, .994), (0, .996)], True),
            ([(0, .95), (0, .98), (0, .99), (0, .96)], False),
            ([(.01, .997), (.6, .01)], False),
            ([(.9, .001), (.8, .001)], True),
        ]:
            stop = threading.Event()
            wake, stream = Mock(), Mock()
            def read(n):
                if wake.predict.call_count >= len(scores):
                    stop.set()
                return np.zeros(n, np.int16), False
            stream.read.side_effect = read
            wake.predict.side_effect = [{"hey_jarvis_v0.1": h, "jarvis": b} for h, b in scores] + [{}]
            events = []
            worker.collect(stream, 1280, stop, wake, emit=lambda e, **kw: events.append(e))
            self.assertEqual(events.count("listening"), int(expected))

    def test_whole_word_references_and_confusable_veto(self):
        def word(frequencies):
            return np.concatenate([(3600*np.sin(2*np.pi*f*np.arange(1280)/16000)).astype(np.int16)
                                   for f in frequencies])
        name = word((340, 1200, 750, 2100))
        similar = word((3100, 560, 1000, 470))
        refs = [(True, np.asarray(worker.template(name))), (False, np.asarray(worker.template(similar)))]
        for sound, expected in ((name, (True, False)), (similar, (False, True))):
            detector = worker.ReferenceWake(refs)
            for chunk in np.split(sound, 4):
                detector.update(chunk, 1000, False)
            self.assertEqual(detector.update(np.zeros(1280, np.int16), 0, False), expected)
        self.assertGreater(len(worker.wake_references(True)), len(worker.wake_references(False)))

    def test_fast_personal_name_can_be_enrolled_and_detected(self):
        lengths = (850, 900, 950)
        def name(n):
            return np.concatenate([(4000*np.sin(2*np.pi*f*np.arange(n)/16000)).astype(np.int16)
                                   for f in (340, 1200, 750, 2100)])
        refs = [worker.template(np.pad(name(n), (1280, 1280))) for n in lengths]
        self.assertLess(len(refs[1]), 15)
        p = worker.Pattern(refs)
        x = np.pad(name(900), (1280, 2560))
        self.assertTrue(any(p.matches(x[i:i+1280]) for i in range(0,len(x)-1279,1280)))

    def test_weaker_personal_match_requires_independent_neural_support(self):
        for matching, scores, expected in [(True, [.36,.47], True), (False, [.36,.47], False),
                                            (True, [.0,.36], False)]:
            stop = threading.Event()
            wake, stream, pattern = Mock(), Mock(), Mock()
            pattern.matches.return_value = False
            pattern.support = matching
            def read(n):
                if wake.predict.call_count >= len(scores):
                    stop.set()
                return np.zeros(n, np.int16), False
            stream.read.side_effect = read
            wake.predict.side_effect = [{"jarvis": s} for s in scores + [0]]
            events = []
            worker.collect(stream, 1280, stop, wake, patterns=[pattern], emit=lambda e, **kw: events.append(e))
            self.assertEqual(events.count("listening"), int(expected))

    def test_no_decode_on_noise_overflow_clipping_or_duration_cap(self):
        for volume, overflow in ((350, False), (700, True), (32767, False), (4000, False)):
            stream, wake = Mock(), Mock()
            wake.predict.side_effect = [{"hey": s} for s in [0]*12 + [1, 1]]
            before = [(np.full(1280, 350, np.int16), False)]*14
            stream.read.side_effect = before + [(np.full(1280, volume, np.int16), overflow)]*150
            events = []
            self.assertIsNone(worker.collect(stream, 1280, threading.Event(), wake,
                                             emit=lambda e, **kw: events.append((e, kw))))
            self.assertEqual(events[-1][0], "silence")

    def test_personal_pattern_matches_ordered_acoustic_features(self):
        from jarvis.voice_worker import Pattern, template
        def word(freqs, length):
            return np.concatenate([(4500*np.sin(2*np.pi*f*np.arange(length)/16000)).astype(np.int16) for f in freqs])
        seq = (300, 1200, 750, 2100)
        refs = [template(word(seq, length)) for length in (2100, 2250, 2400)]
        for freqs, expected in ((seq, True), (seq[::-1], False), ((300,)*4, False)):
            detector = Pattern(refs)
            audio = np.pad(word(freqs, 2200), (3200, 1280))
            matched = any(detector.matches(audio[i:i+1280]) for i in range(0, len(audio)-1279, 1280))
            self.assertEqual(matched, expected)


@unittest.skipIf(np is None, "Worker pipe integration requires NumPy")
class WakePipes(unittest.TestCase):
    def test_two_real_qprocess_turns_with_simulated_mic_model_and_launch(self):
        app = QApplication.instance() or QApplication([])
        db = Memory(":memory:")
        self.addCleanup(db.close)
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (folder/"openwakeword").mkdir()
        (folder/"openwakeword/__init__.py").touch()
        (folder/"openwakeword/model.py").write_text("""
class Model:
    def __init__(self, **kw): pass
    def reset(self): self.i = 0
    def predict(self, pcm):
        self.i += 1
        return {"wake": float(self.i in (13, 14))}
""", encoding="utf-8")
        (folder/"sounddevice.py").write_text("""
import numpy as np
import time
PortAudioError = OSError
count = 0
def query_devices(*args): return {"default_samplerate": 16000, "max_input_channels": 1}
class RawInputStream:
    def __init__(self, **kw):
        global count
        count += 1
        self.blocks = iter([0]*12 + [210, 380] + [0]*(6 if count == 1 else 0) + [700]*5 + [0]*12)
    def start(self): pass
    def close(self): pass
    def read(self, n):
        time.sleep(.004)
        return np.full(n, next(self.blocks), dtype=np.int16).tobytes(), False
""", encoding="utf-8")
        (folder/"faster_whisper.py").write_text("""
from types import SimpleNamespace
class WhisperModel:
    def __init__(self, *args, **kw): self.n = 0
    def transcribe(self, pcm, **kw):
        self.n += 1
        assert kw['language'] == 'fa' and kw['vad_filter']
        assert len(pcm) == (25 if self.n == 1 else 19)*1280
        text = "یوتیوب رو باز کن" if self.n == 1 else "هی جارویس یو تیوب رو باز بکن"
        return [SimpleNamespace(text=text, no_speech_prob=.01, avg_logprob=-.15, compression_ratio=1)], None
""", encoding="utf-8")
        self.enterContext(patch.dict(os.environ, {"PYTHONPATH": str(folder)}))
        self.enterContext(patch.object(config, "PYTHON", Path(sys.executable)))
        self.enterContext(patch.object(config, "installed", return_value=True))
        w = Window(db, scan=False)
        self.addCleanup(w.close)
        w.playback_ducker = Mock()
        w.v_lang.setCurrentIndex(w.v_lang.findData("fa"))
        w.show_mini()
        w.v_wake.setChecked(True)
        w.v_auto.setChecked(True)
        self.enterContext(patch.object(w, "voice_reply"))
        reveal = self.enterContext(patch.object(w, "show_main"))
        launches = self.enterContext(patch.object(w, "dispatch", side_effect=lambda a, b: a))
        w.resume_wake()
        first = w.audio
        until = time.monotonic()+15
        while launches.call_count < 2 and time.monotonic() < until:
            app.processEvents()
            time.sleep(.005)
        self.assertEqual(launches.call_count, 2, (w.phase, w.voice_status.toolTip()))
        self.assertIs(w.parked, first)
        self.assertTrue(w.mini.isVisible())
        reveal.assert_not_called()
        w.mute_audio()
        self.assertIsNone(w.audio)
        self.assertFalse(w.later_wake.isActive())
