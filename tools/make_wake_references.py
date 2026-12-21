"""Rebuild the bundled wake-word features from the two local Piper voices."""
import json
from pathlib import Path
import sys

import numpy as np
import onnxruntime as ort
from piper import SynthesisConfig

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from jarvis.voice_worker import MODELS, RATE, load_piper, resample, template


def main():
    ort.set_seed(42)
    words = {"en": ("Jarvis", "service", "office", "just"),
             "fa": ("جارویس", "هی جارویس", "سرویس")}
    groups = {}
    for language, names in words.items():
        voice = load_piper(language, MODELS)
        for word in names:
            samples = []
            forms = (word + ".", word) if word == "جارویس" else (word + ".",)
            variations = [(form, scale) for scale in (.90, 1, 1.12, 1.25, 1.4, 1.6) for form in forms]
            for form, scale in variations:
                options = SynthesisConfig(length_scale=scale)
                chunks = list(voice.synthesize(form, syn_config=options))
                pcm = np.frombuffer(b"".join(c.audio_int16_bytes for c in chunks), np.int16)
                pcm = resample(pcm, round(len(pcm) * RATE / chunks[0].sample_rate))
                try:
                    sample = np.array(template(pcm))
                except ValueError:
                    continue
                samples.append(np.rint(sample * 100).astype(int).tolist())
                if len(samples) == (9 if word == "جارویس" else 3):
                    break
            if not samples:
                raise ValueError(f"No usable reference for {word}")
            groups[word] = samples
    lines = [json.dumps(word, ensure_ascii=False) + ": [\n" +
             ",\n".join(json.dumps(s, separators=(",", ":")) for s in samples) + "\n]"
             for word, samples in groups.items()]
    (ROOT / "jarvis/wake_references.json").write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8")


if __name__ == "__main__":
    main()
