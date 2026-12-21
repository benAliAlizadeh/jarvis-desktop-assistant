"""Synthesize a fixed phrase, then decode it in memory. No sound device or transcript."""
import sys
from time import process_time

from .voice_config import RECOGNIZERS
from .voice_worker import RATE, recognize, resample, send, synthesize


def run(language, model):
    import numpy as np
    if language not in ("en", "fa") or model not in RECOGNIZERS:
        raise ValueError("Invalid voice test")
    phrase = "ماشین حساب را باز کن." if language == "fa" else "Open the calculator."
    chunks = []
    for rate, pcm in synthesize(phrase, language, 1):
        if not pcm:
            continue
        if not chunks:
            send("first")
        audio = np.frombuffer(pcm, dtype=np.int16)
        chunks.append(resample(audio, round(len(audio) * RATE / rate)))
    if not chunks:
        raise RuntimeError("No audio produced")
    samples = np.pad(np.concatenate(chunks), RATE // 3)
    if not recognize(samples, language, model_name=model).strip():
        raise RuntimeError("No transcript")
    send("done", cpu=process_time())


if __name__ == "__main__":
    run(*sys.argv[1:])
