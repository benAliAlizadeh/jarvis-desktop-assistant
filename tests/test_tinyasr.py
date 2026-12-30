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

    def test_wrong_supported_language_can_offer_a_review(self):
        text, audit, _ = self.run_audio("fa-en", {"en": .43, "fa": .08, "af": .12},
                                        {"en": "Your two probosco.", "fa": "یوتیوب رو باز کن"})
        self.assertEqual(text, "")
        self.assertTrue(audit["review_command"])
        self.assertEqual(audit["raw"], "یوتیوب رو باز کن")
