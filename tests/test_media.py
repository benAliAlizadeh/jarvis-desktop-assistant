import unittest
from jarvis.commands import Planner
from jarvis.memory import Memory
from jarvis.voice_config import speech_decision
from jarvis.windows_media import arguments


class MediaCommands(unittest.TestCase):
    def setUp(self):
        self.memory = Memory(":memory:")
        self.addCleanup(self.memory.close)
        self.planner = Planner(self.memory)

    def test_named_and_active_players(self):
        for phrase, target in (
            ("آهنگ رو عوض کن", "active:next"), ("Jarvis, previous track.", "active:previous"),
            ("هی جارویس، ساندکلود رو پاز کن", "soundcloud:pause"),
            ("سان کلود رو pause کن", "soundcloud:pause"), ("resume SoundCloud", "soundcloud:play"),
            ("next track on SoundCloud", "soundcloud:next"), ("آهنگ قبلی", "active:previous"),
            ("Pause the music.", "active:pause"), ("now playing", "active:title"),
        ):
            with self.subTest(phrase=phrase):
                decision = speech_decision(phrase, self.planner)
                self.assertEqual((decision.route, decision.action.target), ("allowed", target))
                self.assertEqual(self.planner.plan(decision.text).target, target)

    def test_no_unintended_player_or_action(self):
        for phrase in ("pause Netflix", "don't pause SoundCloud", "آهنگ رو عوض نکن",
                       "pause SoundCloud and skip", "play Rain on SoundCloud"):
            self.assertNotEqual(speech_decision(phrase, self.planner).route, "allowed")
        self.memory.put("pause", "web", "https://example.org")
        self.assertEqual(speech_decision("pause", self.planner).route, "review")
        with self.assertRaises(ValueError):
            arguments("some player", "pause")
