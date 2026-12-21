"""Exercise the pinned faster-whisper hooks without optional model files."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from jarvis.bilingual_asr import BilingualASR

try:
    import numpy as np
except ImportError:
    np = None


class Backend:
    def __init__(self):
        self.feature_extractor = SimpleNamespace(nb_max_frames=6)
        self.encode = Mock(side_effect=lambda features: features.copy())
        self.model = Mock()
        self.model.detect_language.return_value = [[("<|ru|>", .4), ("<|fa|>", .3), ("<|en|>", .2)]]

    def transcribe(self, features, language=None, **options):
        if language is None:
            language, _, scores = self.detect_language(features=features)
        else:
            scores = None
        iterator = self.generate_segments(features, None, None, False)
        return iterator, (language, scores)

    def generate_segments(self, features, tokenizer, options, log_progress, encoder_output=None):
        if encoder_output is None:
            encoder_output = self.encode(features)
        yield encoder_output


class CommandModel(BilingualASR, Backend):
    pass


@unittest.skipIf(np is None, "Requires NumPy")
class WindowReuse(unittest.TestCase):
    def test_lazy_decoders_are_bound_to_their_own_utterance(self):
        engine = CommandModel()
        first = np.array([[-.75, -.5, 0.]], dtype=np.float32)
        second = first + 1.5
        a, (lang, scores) = engine.transcribe(first, language="fa-en")
        b, _ = engine.transcribe(second, language="fa-en")
        self.assertEqual((lang, scores[0][0]), ("fa", "ru"))
        np.testing.assert_array_equal(next(b), [[.75, 1, -1, -1, -1, -1]])
        np.testing.assert_array_equal(next(a), [[-.75, -.5, -1.5, -1.5, -1.5, -1.5]])
        self.assertEqual(engine.encode.call_count, 2)
        self.assertIsNone(engine._pair_encoding)
        fixed, _ = engine.transcribe(first, language="fa")
        next(fixed)
        self.assertEqual(engine.model.detect_language.call_count, 2)
        self.assertEqual(engine.encode.call_count, 3)

    def test_failed_detection_releases_the_window(self):
        engine = CommandModel()
        engine.model.detect_language.side_effect = RuntimeError("fixture")
        with self.assertRaises(RuntimeError):
            engine.transcribe(np.ones((2, 4)), language="fa-en")
        self.assertFalse(engine._pair_active)
        self.assertIsNone(engine._pair_encoding)
