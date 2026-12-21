import unittest
import subprocess
from jarvis.commands import Planner
from jarvis.memory import Memory
from jarvis.voice_config import speech_decision
from jarvis.windows_media import arguments, POWERSHELL, SELECT_PLAYER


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
            ("Next music.", "active:next"), ("Jarvis, نکست موزیک", "active:next"),
            ("نکست میوزیک", "active:next"), ("next موزیک", "active:next"),
            ("next music on SoundCloud", "soundcloud:next"), ("previous music", "active:previous"),
            ("skip to the next track", "active:next"), ("play the previous song", "active:previous"),
            ("آهنگ بعدی رو برام بذار", "active:next"), ("آهنگ قبلی پلی کن", "active:previous"),
            ("Pause the music.", "active:pause"), ("now playing", "active:title"),
        ):
            with self.subTest(phrase=phrase):
                decision = speech_decision(phrase, self.planner)
                self.assertEqual((decision.route, decision.action.target), ("allowed", target))
                self.assertEqual(self.planner.plan(decision.text).target, target)

    @unittest.skipUnless(POWERSHELL.is_file(), "Requires Windows PowerShell")
    def test_choose_player_from_windows_sessions(self):
        script = SELECT_PLAYER + """
function Is-Playing($player) { return $player -like 'playing*' }
function Has-Track($player) { return $player -ne 'empty' }
function Reply($code) { throw $code }
Select-Player 'empty' @('empty', 'paused')
Select-Player 'paused' @('paused', 'playing')
Select-Player 'paused' @('paused', 'queued')
Select-Player $null @('paused')
try { Select-Player 'empty' @('empty', 'paused', 'queued') } catch { $_.Exception.Message }
"""
        result = subprocess.run([str(POWERSHELL), "-NoProfile", "-NonInteractive", "-Command", script],
                                capture_output=True, text=True, check=True, timeout=15)
        self.assertEqual(result.stdout.splitlines(), ["paused", "playing", "paused", "paused", "choose-player"])

    def test_no_unintended_player_or_action(self):
        for phrase in ("pause Netflix", "don't pause SoundCloud", "آهنگ رو عوض نکن",
                       "pause SoundCloud and skip", "play Rain on SoundCloud"):
            self.assertNotEqual(speech_decision(phrase, self.planner).route, "allowed")
        self.memory.put("pause", "web", "https://example.org")
        self.assertEqual(speech_decision("pause", self.planner).route, "review")
        with self.assertRaises(ValueError):
            arguments("some player", "pause")

    def test_video_catalogue_and_soundcloud_search(self):
        from jarvis.video_search import first_video, saved_video, video_request
        from urllib.parse import parse_qs, urlsplit
        video = "https://www.youtube.com/watch?v=AbCdefG_123&autoplay=1"
        self.assertEqual(saved_video("https://youtu.be/AbCdefG_123"), video)
        for bad in ("https://example.org/watch?v=AbCdefG_123", "https://youtu.be/AbCdefG_123/other"):
            self.assertEqual(saved_video(bad), "")
        self.assertEqual(first_video(b'{"items":[{"id":{"videoId":"AbCdefG_123"}}]}'), video)
        self.assertFalse(first_video(b'{"items":[]}'))
        req = video_request("a & آهنگ", "test-fixture")
        self.assertEqual(req.url().host(), "youtube.googleapis.com")
        self.assertEqual(parse_qs(urlsplit(bytes(req.url().toEncoded()).decode()).query)["q"], ["a & آهنگ"])
        self.assertNotIn("test-fixture", req.url().toString())
        for cmd in ("search SoundCloud for باران", "توی ساندکلود باران رو سرچ کن"):
            dest = self.planner.plan(cmd)
            self.assertEqual(urlsplit(dest.target).hostname, "soundcloud.com")
            self.assertEqual(parse_qs(urlsplit(dest.target).query), {"q": ["باران"]})

    def test_complete_colloquial_commands_only(self):
        from jarvis.voice_worker import command_target
        for phrase, dest in (("با هنگ رو عوض کن", "active:next"),
                             ("و هنگ رو عوض کن", "active:next"),
                             ("Previous Trek.", "active:previous"),
                             ("برو آهنگ بعد", "active:next"),
                             ("میشه یوتیوپو برام باز کنی", "https://www.youtube.com/"),
                             ("یوتیو رو باز کن", "https://www.youtube.com/"),
                             ("هی جارویس، یوتیوب و باز کن", "https://www.youtube.com/")):
            decision = speech_decision(phrase, self.planner)
            self.assertEqual((decision.route, decision.action.target), ("allowed", dest))
        self.assertEqual(command_target("میشه یوتیوپو برام باز کنی"), ("open", "YouTube"))
        self.assertIsNone(command_target("یوتیوب رو پاس کن"))
        for phrase in ("یوتیوب و باز نکن", "یوتیوب و باز کن و کروم رو باز کن", "و هنگ رو عوض نکن",
                       "و هنگ رو عوض کن و ساندکلود رو مکث کن", "don't skip the music", "نکست موزیک نکن",
                       "next music festival", "next music and open youtube", "play the next song and pause",
                       "برو آهنگ بعد و ساندکلود رو ببند", "یوتیوب رو پاس کن", "یوتیوپو برام باز نکنی"):
            self.assertNotEqual(speech_decision(phrase, self.planner).route, "allowed")
