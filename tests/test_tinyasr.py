import unittest
from contextlib import nullcontext
from unittest.mock import MagicMock, Mock, patch

from jarvis import tinyasr


class Routing(unittest.TestCase):
    def run_audio(self, lang, scores, readings, strict=True):
        runtime = Mock()
        runtime.buffer.return_value = nullcontext(128)
        runtime.detect.return_value = scores
        runtime.decode.side_effect = lambda ptr, n, code: readings[code]
        audio = MagicMock()
        audio.__len__.return_value = 16000
        audit = {}
        with patch.object(tinyasr, "engine", return_value=runtime):
            text = tinyasr.recognize(audio, lang, None, strict, {}, audit)
        return text, audit, runtime

    def test_fixed_language_skips_detection(self):
        text, _, runtime = self.run_audio("fa", {}, {"fa": "یوتیوب رو باز کن"})
        runtime.detect.assert_not_called()
        self.assertEqual(text, "یوتیوب رو باز کن")

    def test_uncertain_language_only_suggests_other_reading(self):
        text, audit, _ = self.run_audio("fa-en", {"de": .7, "en": .2, "fa": .1},
                                        {"en": "The two proposal.", "fa": "یوتیوب رو باز کن"})
        self.assertEqual(text, "")
        self.assertTrue(audit["review_command"])
        self.assertEqual(audit["first_pass"], "The two proposal.")

    def test_auto_rejects_unsupported_language(self):
        text, _, runtime = self.run_audio("auto", {"de": .8, "fa": .1}, {})
        self.assertEqual(text, "")
        runtime.decode.assert_not_called()

    def test_adaptive_checks_the_same_audio_before_releasing_an_uncertain_command(self):
        from jarvis.voice_worker import adaptive_command
        pcm = bytes(16000)
        def uncertain(audio, language, folder, strict, times, readings):
            times["language"] = "en"
            readings.update(raw="Open the YouTube.", review_command=True)
            return ""
        with patch.object(tinyasr, "recognize", side_effect=uncertain):
            for other, accepted in (("Open YouTube.", True), ("Open Telegram", False),
                                    ("Do not open YouTube", False), ("", False)):
                audit = {}
                with patch("jarvis.voice_worker.recognize", return_value=other) as verify:
                    result = adaptive_command(pcm, "fa-en", None, True, {}, audit)
                self.assertEqual(bool(result), accepted)
                self.assertEqual(audit.get("review_command", False), not accepted)
                verify.assert_called_once_with(pcm, "fa-en", None, "large-v3-turbo", strict=True)

    def test_wrong_supported_language_can_offer_a_review(self):
        text, audit, _ = self.run_audio("fa-en", {"en": .43, "fa": .08, "af": .12},
                                        {"en": "Your two probosco.", "fa": "یوتیوب رو باز کن"})
        self.assertEqual(text, "")
        self.assertTrue(audit["review_command"])
        self.assertEqual(audit["raw"], "یوتیوب رو باز کن")
