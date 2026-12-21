"""Reuse one Whisper encoder window for a short bilingual utterance.

faster-whisper 1.2.1 calls detect_language and generate_segments while preparing
the transcription. The latter returns a lazy iterator which owns its encoder
output. The worker processes one utterance at a time.
"""


class BilingualASR:
    _pair_active = False
    _pair_encoding = None

    def transcribe(self, audio, *, language=None, **options):
        if language != "fa-en":
            return super().transcribe(audio, language=language, **options)
        self._pair_active = True
        try:
            return super().transcribe(audio, language=None, **options)
        finally:
            self._pair_encoding = None
            self._pair_active = False

    def detect_language(self, audio=None, features=None, **options):
        import numpy as np
        if not self._pair_active or features is None:
            return super().detect_language(audio=audio, features=features, **options)
        # generate_segments excludes the final analysis frame, then zero pads.
        frames = features.shape[-1] - 1
        width = self.feature_extractor.nb_max_frames
        if frames <= 0:
            return "fa", 0.0, []
        if frames > width:
            return super().detect_language(features=features, **options)
        window = np.pad(features[:, :frames], ((0, 0), (0, width - frames)))
        self._pair_encoding = self.encode(window)
        scores = self.model.detect_language(self._pair_encoding)[0]
        languages = [(token[2:-2], score) for token, score in scores]
        selected, probability = max((item for item in languages if item[0] in ("en", "fa")),
                                    key=lambda item: item[1])
        return selected, probability, languages

    def generate_segments(self, features, tokenizer, options, log_progress, encoder_output=None):
        if self._pair_active and self._pair_encoding is not None:
            encoder_output = self._pair_encoding
        return super().generate_segments(features, tokenizer, options, log_progress, encoder_output)
