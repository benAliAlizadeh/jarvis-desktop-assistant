"""Reuse one Whisper encoder window for a short bilingual utterance.

faster-whisper 1.2.1 calls detect_language and generate_segments while preparing
the transcription. The latter returns a lazy iterator which owns its encoder
output. The worker processes one utterance at a time.
"""


from dataclasses import replace


# Include opposing verbs. A vocabulary-assisted transcript only proposes an
# action for review, even when automatic hands-free execution is enabled.
COMMAND_WORDS = {
    "fa": "یوتیوب، ساندکلود، باز کن، باز نکن، ببند، نبند، پخش کن، مکث کن، بعدی، قبلی",
    "en": "YouTube, SoundCloud, open, close, don't open, play, pause, previous, next",
}


class BilingualASR:
    _pair_active = False
    _pair_encoding = None

    def transcribe(self, audio, *, language=None, review_decoders=None, **options):
        if language != "fa-en":
            return super().transcribe(audio, language=language, **options)
        self._pair_active = True
        self._review_decoders = review_decoders
        try:
            return super().transcribe(audio, language=None, **options)
        finally:
            self._pair_encoding = None
            self._review_decoders = None
            self._pair_active = False

    def detect_language(self, audio=None, features=None, **options):
        import numpy as np
        if not self._pair_active or features is None:
            return super().detect_language(audio=audio, features=features, **options)
        # The decoder excludes the last analysis frame. Pad in the log-mel
        # domain: a zero-amplitude waveform reaches the extractor's -10 log10
        # floor or its eight-decade dynamic-range cutoff, then (value + 4) / 4.
        frames = features.shape[-1] - 1
        width = self.feature_extractor.nb_max_frames
        if frames <= 0:
            return "fa", 0.0, []
        if frames > width:
            return super().detect_language(features=features, **options)
        speech = features[:, :frames]
        silence = max(-1.5, float(speech.max()) - 2)
        window = np.pad(speech, ((0, 0), (0, width - frames)), constant_values=silence)
        self._pair_encoding = self.encode(window)
        scores = self.model.detect_language(self._pair_encoding)[0]
        languages = [(token[2:-2], score) for token, score in scores]
        selected, probability = max((item for item in languages if item[0] in ("en", "fa")),
                                    key=lambda item: item[1])
        return selected, probability, languages

    def generate_segments(self, features, tokenizer, options, log_progress, encoder_output=None):
        if self._pair_active and self._pair_encoding is not None:
            encoder_output = self._pair_encoding
            if self._review_decoders is not None:
                from faster_whisper.tokenizer import Tokenizer
                for lang, words in COMMAND_WORDS.items():
                    other = Tokenizer(self.hf_tokenizer, True, task="transcribe", language=lang)
                    # These iterators stay lazy unless the first transcript needs review.
                    self._review_decoders[lang] = super().generate_segments(
                        features, other, replace(options, hotwords=words), False, encoder_output)
        return super().generate_segments(features, tokenizer, options, log_progress, encoder_output)
