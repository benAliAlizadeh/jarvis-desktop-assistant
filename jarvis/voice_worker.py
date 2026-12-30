"""Local audio jobs and a reusable, parent-controlled wake/recognition worker.

Only UTF-8 JSON control messages cross the pipes. Audio stays in process memory.
"""
import json
import os
import re
import sys
import threading
from collections import deque
from contextlib import ExitStack
from functools import lru_cache
from pathlib import Path
from time import perf_counter, sleep

os.environ.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", OMP_NUM_THREADS="2",
                  OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
from .voice_config import MODELS, PAUSE_TIMES, PIPER, RECOGNIZERS, installed

RATE = 16000
BLOCK = 1280  # openWakeWord uses 80 ms windows.
MAX_BLOCKS = 150
TEST_BLOCKS = 38
MIN_RMS = 180


def send(event, **fields):
    sys.stdout.write(json.dumps(dict(event=event, **fields)) + "\n")
    sys.stdout.flush()


def monitor(stop):
    """The UI sends one byte on Finish. A broken pipe cancels the whole task."""
    try:
        if os.name == "nt":
            # Never hold a blocking CRT read on stdin while audio DLLs initialize.
            # QProcess writes the stop byte only after the listening handshake.
            import ctypes
            import msvcrt
            handle = ctypes.c_void_p(msvcrt.get_osfhandle(sys.stdin.fileno()))
            available = ctypes.c_ulong()
            peek = ctypes.windll.kernel32.PeekNamedPipe
            while not stop.wait(0.04):
                if not peek(handle, None, 0, None, ctypes.byref(available), None):
                    os._exit(0)
                if available.value:
                    stop.set()
        elif os.read(sys.stdin.fileno(), 1):
            stop.set()
        else:
            os._exit(0)
    except Exception:
        # Do not leave an unmonitored microphone after a control pipe failure.
        os._exit(1)


def devices(sd, direction):
    rows = []
    for index, device in enumerate(sd.query_devices()):
        if device["max_" + direction + "_channels"]:
            host = sd.query_hostapis(device["hostapi"])["name"]
            rows.append((index, f"{device['name']} [{host}]"))
    return rows


def pick(rows, name):
    if not name:
        return None
    keys = [idx for idx, text in rows if text == name]
    if len(keys) != 1:
        raise ValueError("Device changed or duplicated. Select another device.")
    return keys[0]


def sapi():
    import win32com.client
    return win32com.client.Dispatch("SAPI.SpVoice")


def tokens(collection):
    return [(i, collection.Item(i).GetDescription()) for i in range(collection.Count)]


def enumerate_devices():
    import sounddevice as sd
    voices, outputs = [], []
    try:
        speaker = sapi()
        voices = tokens(speaker.GetVoices())
        outputs = tokens(speaker.GetAudioOutputs())
    except Exception:
        pass  # A missing SAPI installation does not disable Piper or dictation.
    send("devices", inputs=devices(sd, "input"), outputs=devices(sd, "output"),
         voices=voices, sapi_outputs=outputs)


@lru_cache(maxsize=8)
def lowpass(ratio):
    import numpy as np
    half = 32
    cutoff = .94 * ratio
    kernel = cutoff * np.sinc(cutoff * np.arange(-half, half + 1)) * np.kaiser(2*half + 1, 7)
    return kernel / kernel.sum()


def resample(samples, size):
    import numpy as np
    if len(samples) == size:
        return samples
    if size < len(samples):
        # Remove frequencies above the output Nyquist limit before decimation.
        kernel = lowpass(size / len(samples))
        samples = np.convolve(np.pad(samples, len(kernel)//2, mode="edge"), kernel, mode="valid")
    signal = np.interp(np.arange(size) * (len(samples) / size), np.arange(len(samples)), samples)
    return np.rint(signal).clip(-32768, 32767).astype(np.int16)


def features(pcm):
    import numpy as np
    # Four 20 ms log-band-energy frames per wake detector block.
    frames = np.asarray(pcm, dtype=np.float32).reshape(-1, 320)
    power = np.abs(np.fft.rfft(frames * np.hanning(320), axis=1)) ** 2
    edges = np.unique(np.geomspace(2, 151, 21).round().astype(int))
    bands = np.stack([power[:, a:b].mean(axis=1) for a, b in zip(edges, edges[1:])], axis=1)
    bands = np.log1p(bands / 1e4)
    bands -= bands.mean(axis=1, keepdims=True)
    return bands / np.maximum(np.linalg.norm(bands, axis=1, keepdims=True), 0.01)


def template(audio):
    import numpy as np
    frames = audio[:len(audio)//320*320].reshape(-1, 320)
    energy = np.sqrt(np.mean(frames.astype(float)**2, axis=1))
    floor = np.percentile(energy, 15)
    active = np.flatnonzero(energy > max(75, min(floor * 2.1, energy.max() * .09), energy.max() * .035))
    if not len(active) or not 9 <= active[-1] - active[0] + 1 <= 80:
        raise ValueError("length")
    return features(frames[active[0]:active[-1]+1]).round(3).tolist()


def similarity(probe, reference):
    import numpy as np
    # Resample duration, then allow one 40 ms local shift for pronunciation jitter.
    idx = np.linspace(0, len(probe)-1, len(reference)).round().astype(int)
    candidates = np.stack([probe[np.clip(idx + offset, 0, len(probe)-1)] for offset in (-2, 0, 2)])
    scores = np.sum(reference * candidates, axis=2)
    envelope = scores.max(axis=0).mean()
    # Vowels can have similar spectra in unrelated words. Also compare the order
    # of changes relative to each candidate's own mean spectrum.
    left, right = candidates[scores.argmax(axis=0), np.arange(len(reference))], reference
    left = left - left.mean(axis=0)
    right = right - right.mean(axis=0)
    trajectory = np.sum(left*right) / max(.01, np.linalg.norm(left)*np.linalg.norm(right))
    return float(.60*envelope + .40*trajectory)


class Pattern:
    def __init__(self, samples):
        import numpy as np
        self.refs = [np.asarray(sample, dtype=np.float32) for sample in samples]
        width = features(np.zeros(320)).shape[1]
        if len(self.refs) != 3 or any(r.ndim != 2 or not 9 <= len(r) <= 80 or r.shape[1] != width
                                      or not np.isfinite(r).all() for r in self.refs):
            raise ValueError("Invalid pronunciation templates")
        self.windows = []
        for ref in self.refs:
            # An 80 ms input block contains four possible word endings. Prepare
            # the time alignments once so that two enrolled words fit in real time.
            indices = []
            for scale in (.7, .8, .9, 1, 1.1, 1.2, 1.35):
                n = round(len(ref)*scale)
                centers = np.linspace(0, n-1, len(ref)).round().astype(int)
                shifts = np.clip(centers + np.arange(-2, 3)[:, None], 0, n-1)
                indices.extend(shifts - n - lag for lag in range(4))
            self.windows.append(np.array(indices))
        self.recent = deque(maxlen=int(max(-index.min() for index in self.windows)))
        self.support = self.phrase_support = False

    def matches(self, pcm):
        import numpy as np
        self.recent.extend(features(pcm))
        frames = np.asarray(self.recent)
        strong = soft = long_votes = 0
        for ref, indices in zip(self.refs, self.windows):
            valid = indices[indices[:, 0, 0] >= -len(frames)]
            if not len(valid):
                continue
            # Compare in order, allowing up to 40 ms of local timing variation.
            candidates = frames[valid]
            dots = np.einsum("dsfw,fw->dsf", candidates, ref)
            chosen = dots.argmax(axis=1)
            left = candidates[np.arange(len(valid))[:, None], chosen, np.arange(len(ref))]
            left -= left.mean(axis=1, keepdims=True)
            right = ref - ref.mean(axis=0)
            norm = np.linalg.norm(left, axis=(1, 2)) * np.linalg.norm(right)
            trajectory = np.einsum("dfw,fw->d", left, right) / np.maximum(norm, .01)
            score = (.60*dots.max(axis=1).mean(axis=1) + .40*trajectory).max()
            strong += score >= (.91 if len(ref) < 15 else .86)
            soft += score >= .77
            long_votes += len(ref) >= 20 and score >= .82
        self.phrase_support = long_votes >= 2
        self.support = soft >= 2
        return strong >= 2


@lru_cache(maxsize=2)
def wake_references(bilingual):
    import numpy as np
    groups = json.loads(Path(__file__).with_name("wake_references.json").read_text(encoding="utf-8"))
    return [(word in ("Jarvis", "جارویس", "هی جارویس"), np.asarray(ref, dtype=np.float32) / 100)
            for word, refs in groups.items() if bilingual or word.isascii() for ref in refs]


class ReferenceWake:
    """Compare a bounded spoken word with synthetic names and near-sounding words."""
    def __init__(self, references):
        self.references = references
        self.frames = []
        self.quiet = 0
        self.negative_tail = 0

    def update(self, pcm, rms, candidate):
        import numpy as np
        self.negative_tail = max(0, self.negative_tail - 1)
        if rms >= MIN_RMS / 2:
            self.quiet = 0
        else:
            self.quiet += 1
        if self.quiet >= 3:
            self.frames.clear()
        elif not self.quiet or self.frames:
            if len(self.frames) < 22:
                self.frames.append(pcm.copy())
            if 2 <= len(self.frames) < 22 and (self.quiet == 1 or candidate):
                try:
                    probe = np.asarray(template(np.concatenate(self.frames)), dtype=np.float32)
                except ValueError:
                    return False, self.negative_tail > 0
                positive = negative = 0
                for is_name, ref in self.references:
                    if not .50 <= len(probe) / len(ref) <= 1.8:
                        continue
                    score = similarity(probe, ref)
                    if is_name:
                        positive = max(positive, score)
                    else:
                        negative = max(negative, score)
                margin = positive - negative
                if negative >= .77 and margin < .025:
                    self.negative_tail = 9
                if (positive >= .80 and margin > .055) or (positive >= .745 and margin > .14):
                    return True, False
        return False, self.negative_tail > 0


def wake_model(folder=MODELS):
    from openwakeword.model import Model
    models = folder / "wake"
    heads = [str(models / "hey_jarvis_v0.1.onnx")]
    if installed("jarvis", folder):
        heads.append(str(models / "jarvis.onnx"))
    return Model(wakeword_models=heads, inference_framework="onnx",
                 melspec_model_path=str(models / "melspectrogram.onnx"),
                 embedding_model_path=str(models / "embedding_model.onnx"), ncpu=1)


@lru_cache(maxsize=1)
def load_asr(folder, model_name):
    from faster_whisper import WhisperModel
    from .bilingual_asr import BilingualASR

    class CommandModel(BilingualASR, WhisperModel):
        pass

    return CommandModel(str(folder / model_name), device="cpu", compute_type="int8",
                        cpu_threads=2, num_workers=1, local_files_only=True)


def command_target(text):
    from .commands import key, open_name, strip_request, playback_title, search_request, desk_command, DIRECT_COMMANDS, SERVICES
    from .media_commands import transport
    from .voice_config import YOUTUBE_SPELLINGS, colloquial_command, protected_speech, spoken_open_name
    text = colloquial_command(text.strip(" .!،,"))
    if protected_speech(text):
        return None
    text = strip_request(text)
    desk = desk_command(key(text))
    if desk:
        return desk
    media = transport(text)
    if media:
        return media
    for kind, phrases in DIRECT_COMMANDS.items():
        if kind in ("up", "down", "mute", "status") and key(text) in phrases:
            return ("system", kind)
    title = playback_title(text)
    if title:
        return ("youtube_play", title)
    search = search_request(text, "google")
    if search and search.kind == "search":
        return ("search", search.target)
    spoken = spoken_open_name(text)
    if spoken in YOUTUBE_SPELLINGS:
        return ("open", "YouTube")
    name = key(spoken or open_name(text))
    if name != key(text):
        for labels, _, aliases in SERVICES:
            if name in (key(word) for word in (*labels, *aliases.split("|"))):
                return ("open", labels[0])
    return None


def heard_subject(text):
    from .commands import YT
    from .media_commands import SOUNDCLOUD
    for pattern, subject in ((YT, "YouTube"), (SOUNDCLOUD, "SoundCloud"),
                             (r"(?:آهنگ|موزیک|music|track|song)", "music")):
        if re.search(rf"(?<!\w){pattern}(?:و)?(?!\w)", text, re.I):
            return subject
    return ""


def needs_command_review(text):
    from .commands import strip_request
    from .voice_config import protected_speech
    request = strip_request(text).strip(" .!،,")
    return bool(request and len(request.split()) <= 6 and not protected_speech(text) and not command_target(request))


def command_alternative(decoders, subject):
    """A protected reading or conflicting destinations veto the suggestion."""
    from .voice_config import protected_speech
    choices = {}
    for lang, iterator in decoders.items():
        parts = list(iterator)
        if not parts or any(s.no_speech_prob >= .4 or s.avg_logprob < -.85 or s.compression_ratio > 2.4
                            for s in parts):
            continue
        text = " ".join(s.text.strip() for s in parts)
        if protected_speech(text):
            return None, True
        dest = command_target(text)
        if dest:
            if not matches_subject(dest, subject):
                return None, True
            choices.setdefault(dest, (parts, text, lang))
    return (next(iter(choices.values())), False) if len(choices) == 1 else (None, bool(choices))


def matches_subject(dest, subject):
    return (dest == ("open", subject) or dest[0] == "active" and subject == "music" or
            dest[0] == "soundcloud" and subject == "SoundCloud")


def adaptive_command(audio, language, folder, strict, timing, audit):
    from .tinyasr import recognize as fast
    from .voice_config import protected_speech
    readings = audit if audit is not None else {}
    times = timing if timing is not None else {}
    text = fast(audio, language, folder, strict, times, readings)
    if text or not strict or not readings.get("review_command") or len(audio) > 6 * RATE:
        return text
    candidate = readings["raw"]
    target = command_target(candidate)
    first = readings.get("first_pass", "")
    if not target or protected_speech(first) or command_target(first) not in (None, target):
        return ""
    started = perf_counter()
    try:
        # Run the accurate bilingual path independently of the first model's language guess.
        verified = recognize(audio, language, folder, "large-v3-turbo", strict=True)
    except (OSError, RuntimeError, ValueError):
        return ""
    finally:
        extra = round((perf_counter() - started) * 1000)
        times["verify_ms"] = extra
        times["decode_ms"] = times.get("decode_ms", 0) + extra
    if command_target(verified) == target:
        readings.pop("review_command", None)
        return candidate
    return ""


def recognize(audio, language, folder=MODELS, model_name="base", *, strict=False, timing=None, audit=None):
    import numpy as np
    if language not in ("en", "fa", "auto", "fa-en"):
        raise ValueError("Unknown recognition language")
    if model_name == "adaptive":
        return adaptive_command(audio, language, folder, strict, timing, audit)
    if model_name not in RECOGNIZERS:
        raise ValueError("Unsupported model")
    if model_name == "tinyasr":
        from .tinyasr import recognize as transcribe
        return transcribe(audio, language, folder, strict, timing, audit)
    started = perf_counter()
    model = load_asr(folder, model_name)
    loaded = perf_counter()
    waveform = audio.astype(np.float32) / 32768
    options = dict(beam_size=3, temperature=0, condition_on_previous_text=False,
                   max_new_tokens=96, without_timestamps=True, vad_filter=True,
                   vad_parameters={"min_silence_duration_ms": 400, "min_speech_duration_ms": 120})
    fixed = None if language == "auto" else language
    review_decoders = {}
    if language == "fa-en" and len(audio) <= 5 * RATE:
        segments, info = model.transcribe(waveform, language=fixed, review_decoders=review_decoders, **options)
    else:
        segments, info = model.transcribe(waveform, language=fixed, **options)
    uncertain_language = False
    if language == "fa-en":
        selected = info.language
        scores = getattr(info, "all_language_probs", None) or []
        uncertain_language = bool(scores and scores[0][0] not in ("fa", "en"))
        if selected not in ("fa", "en"):
            # Discard the lazy generator before decoding in an unrelated language.
            probs = dict(info.all_language_probs or ())
            selected = max(("fa", "en"), key=lambda lang: probs.get(lang, 0))
            segments, _ = model.transcribe(waveform, language=selected, **options)
            uncertain_language = True
        if timing is not None:
            timing["language"] = selected
    segments = list(segments)
    raw = " ".join(seg.text.strip() for seg in segments)
    primary = raw
    aligned_reading = False
    weak_detection = uncertain_language or getattr(info, "language_probability", 1) < .45
    retry = language == "fa-en" and len(audio) <= 5 * RATE and needs_command_review(raw)
    subject = heard_subject(raw) if retry and review_decoders else ""
    imperative = raw.strip(" .!،").endswith((" کن", " کنید"))
    if subject and (weak_detection or imperative) and all(s.no_speech_prob < .55 for s in segments):
        choice, veto = command_alternative(review_decoders, subject)
        if choice:
            segments, raw, selected = choice
            aligned_reading = True
            uncertain_language = True
            if timing is not None:
                timing["language"] = selected
        retry = not (choice or veto)
        uncertain_language |= veto
    review_decoders.clear()
    if retry and weak_detection and model_name == "large-v3-turbo" and installed("medium", folder):
        # Compare a short, uncertain turn in the other supported language. Keep only a
        # complete command for review. The normal path loads just the selected model.
        other = "fa" if selected == "en" else "en"
        hint = "یوتیوب، ساندکلود، آهنگ، YouTube، SoundCloud" if other == "fa" else "YouTube, SoundCloud"
        del model
        load_asr.cache_clear()
        try:
            second = load_asr(folder, "medium")
            candidates, _ = second.transcribe(waveform, language=other, hotwords=hint, **options)
            candidates = list(candidates)
            alternate = " ".join(seg.text.strip() for seg in candidates)
            dest = command_target(alternate)
            if (dest and all(seg.no_speech_prob < .4 and seg.avg_logprob >= -1
                    and seg.compression_ratio <= 2.4 for seg in candidates)):
                if matches_subject(dest, heard_subject(primary)):
                    # A vocabulary hint alone can turn the name of a service into
                    # an imperative. Check the same audio again without that hint.
                    unprompted, _ = second.transcribe(waveform, language=other, **options)
                    unprompted = list(unprompted)
                    aligned_reading = (command_target(" ".join(seg.text.strip() for seg in unprompted)) == dest
                                       and all(seg.no_speech_prob < .4 and seg.avg_logprob >= -.85 and
                                               seg.compression_ratio <= 2.4 for seg in unprompted))
                segments, raw, selected = candidates, alternate, other
                uncertain_language = True
                if timing is not None:
                    timing["language"] = other
        except (OSError, RuntimeError, ValueError):
            pass  # A missing or unusable secondary model leaves the primary transcript intact.
    # Language ID alone is weak evidence on a short bilingual utterance. A
    # complete primary command, or a clear imperative about the same subject
    # as the first reading, can continue to the normal desktop action policy.
    if uncertain_language and segments:
        dest = command_target(raw)
        clean_audio = all(seg.no_speech_prob < .4 and seg.avg_logprob >= -.85
                          and seg.compression_ratio <= 2.4 for seg in segments)
        if dest and clean_audio and len(raw.split()) >= 2:
            if raw == primary or aligned_reading:
                uncertain_language = False
    if audit is not None:
        audit["raw"] = raw[:500]
        if raw != primary:
            audit["first_pass"] = primary[:500]
        if (uncertain_language and command_target(raw) and all(seg.no_speech_prob < .4 and seg.avg_logprob >= -1
                and seg.compression_ratio <= 2.4 for seg in segments)):
            audit["review_command"] = True
    if timing is not None:
        timing.update(load_ms=round((loaded-started)*1000), decode_ms=round((perf_counter()-loaded)*1000))
    if strict and uncertain_language:
        return ""
    if strict and any(seg.no_speech_prob >= .55 or seg.avg_logprob < -.85 or seg.compression_ratio > 2.4
                      for seg in segments):
        return ""
    return " ".join(seg.text.strip() for seg in segments if seg.no_speech_prob < 0.75).strip()


def collect(stream, block, stopped, detector=None, threshold=0.55, emit=send, *, channels=1, probe=False,
            patterns=(), reference_wake=None, endpoint=False, timing=None, word_sample=False, pause_ms=640):
    import numpy as np
    if pause_ms not in PAUSE_TIMES:
        raise ValueError("Unknown speech pause")
    tail_blocks = pause_ms // 80
    frames = []
    count = 0
    heard = 0
    quiet = 0
    above = bare_above = 0
    # The shorter acoustic head also scores similar words such as "service".
    # Require a sustained match when the name is spoken on its own.
    bare_threshold = .984 + .016 * threshold
    recent_hey = deque(maxlen=4)
    neural_support = deque(maxlen=4)
    personal_tail = deque(maxlen=5)
    peak = 0
    triggered = detector is not None or bool(patterns)
    waiting = triggered
    armed_blocks = 0
    automatic = triggered or endpoint
    min_heard = 2 if word_sample or not automatic else 3
    floor = deque(maxlen=32)
    onset = deque(maxlen=2)
    gate = MIN_RMS
    post_wake_levels = []
    emit("testing" if probe else "armed" if triggered else "listening")
    while not stopped.is_set() and count < (TEST_BLOCKS if probe else MAX_BLOCKS):
        data, overflow = stream.read(block)
        pcm = np.frombuffer(data, dtype=np.int16)
        if len(pcm) != block * channels:
            raise OSError("Incomplete microphone input")
        if overflow:
            emit("silence", signal="incomplete")
            return None
        clipped = np.count_nonzero(np.abs(pcm.astype(np.int32)) >= 32760) > len(pcm)*.01
        if channels > 1:
            pcm = pcm.reshape(-1, channels).mean(axis=1).astype(np.int16)
        pcm = resample(pcm, BLOCK)
        rms = float(np.sqrt(np.mean(pcm.astype(np.float32) ** 2)))
        if waiting:
            armed_blocks += 1
            if armed_blocks % 25 == 0:
                emit("heartbeat")
            scores = detector.predict(pcm) if detector is not None else {}
            score = max((v for name, v in scores.items() if name != "jarvis"), default=0)
            bare = scores.get("jarvis", 0)
            recent_hey.append(score)
            bare_above = bare_above + 1 if bare >= bare_threshold else 0
            bare_match = bare_above >= 4 or (bare_above >= 2 and max(recent_hey) >= threshold * .05)
            # Feed all enrolled words every frame, even when one matches.
            matches = [pattern.matches(pcm) for pattern in patterns]
            reference_match, veto = reference_wake.update(pcm, rms, bare_match) if reference_wake else (False, False)
            matched = any(matches) or reference_match
            neural_support.append(bare >= .35 or score >= threshold)
            personal_votes = sum(bool(pattern.support) for pattern in patterns)
            personal = personal_votes > 0
            # Separately enrolled "Jarvis" and "Hey Jarvis" end on the same
            # syllable. Agreement with the longer phrase adds a second check.
            joint = personal_votes >= 2 and any(pattern.phrase_support for pattern in patterns)
            if personal or personal_tail:
                personal_tail.append((personal, pcm.copy()))
                while personal_tail and not personal_tail[0][0]:
                    personal_tail.popleft()
            paired = bool(personal_tail) and (sum(neural_support) >= 2 or joint)
            above = above + 1 if score >= threshold else 0
            if above or bare_above or matched:
                onset.append(pcm.copy())
            else:
                onset.clear()
                floor.append(rms)
            if above >= 2 or (bare_match and not veto) or matched or paired:
                if len(floor) >= 8:
                    gate = max(MIN_RMS, float(np.percentile(floor, 30))*2.1)
                waiting = False
                # Only candidate blocks, never audio preceding the detector signal.
                if paired:
                    frames.extend(chunk for _, chunk in personal_tail)
                else:
                    frames.extend(onset)
                emit("listening")
            continue
        count += 1
        if clipped and timing is not None:
            timing["clipped"] = True
        if automatic and clipped:
            emit("silence", signal="clipped")
            return None
        if not probe:
            frames.append(pcm.copy())
        emit("level", value=min(100, int(rms / 32)))
        peak = max(peak, rms)
        if triggered and gate > MIN_RMS and count <= 25:
            # Playback can become much quieter just after the wake word. Two
            # quieter blocks establish a new floor. Recount early syllables
            # that were below the original music-based threshold.
            post_wake_levels.append(rms)
            if len(post_wake_levels) >= 2:
                lower_gate = max(MIN_RMS, 2.1 * max(post_wake_levels[-2:]))
                if lower_gate < gate:
                    gate = lower_gate
                    voiced = [i for i, level in enumerate(post_wake_levels[:-1]) if level >= gate]
                    heard = len(voiced)
                    quiet = count - 2 - voiced[-1] if voiced else count - 1
        if rms >= gate:
            quiet = 0
            heard += 1
        else:
            quiet += 1
        if automatic and ((heard >= min_heard and quiet >= tail_blocks) or (heard < min_heard and count >= 50)):
            break
    emit("level", value=0)
    if probe:
        emit("tested", signal="ok" if heard >= 2 else "weak" if peak else "silent")
        return None
    if automatic and (count == MAX_BLOCKS or stopped.is_set()):
        emit("silence", signal="incomplete")
        return None
    if count == MAX_BLOCKS and timing is not None:
        timing["capped"] = True
    if len(frames) < 3 or heard < min_heard:
        emit("silence", signal="short" if len(frames) < 3 else "weak" if peak else "silent")
        return None
    if automatic and timing is not None:
        timing["tail_ms"] = quiet * 80
        timing["endpoint"] = perf_counter()
    return np.concatenate(frames)


def open_input(sd, stack, ident, info):
    """Some drivers accept a settings check but fail when opening or starting."""
    native = round(info["default_samplerate"]) or RATE
    modes = [(RATE, 1), (native, 1)]
    if info["max_input_channels"] >= 2:
        modes.append((native, 2))
    for rate, channels in dict.fromkeys(modes):
        block = round(BLOCK * rate / RATE)
        try:
            stream = sd.RawInputStream(device=ident, channels=channels, dtype="int16",
                                       samplerate=rate, blocksize=block)
            # Register cleanup before start, including when the driver rejects start().
            stack.callback(stream.close)
            stream.start()
            return stream, block, channels
        except sd.PortAudioError as exc:
            stack.close()
            last = exc
    raise last


def capture(job, stopped, emit=send):
    emit("stage", step="driver")
    import sounddevice as sd
    import numpy  # Finish importing before opening a live input stream.
    detector = None
    timing = {}
    patterns = [Pattern(job[name]) for name in ("patterns", "phrase_patterns") if job.get(name)]
    reference_wake = None
    if job["op"] in ("wake", "wake_test"):
        emit("stage", step="wake")
        if job.get("english", True):
            detector = session_wake_model()
            detector.reset()
            reference_wake = ReferenceWake(wake_references(job.get("lang") != "en"))
        if detector is None and not patterns:
            raise ValueError("Missing wake detector")
    emit("stage", step="input")
    try:
        ident = pick(devices(sd, "input"), job["mic"]) if job.get("mic") else None
        info = sd.query_devices(ident, "input")
    except (ValueError, sd.PortAudioError):
        emit("error", step="input")
        return
    emit("stage", step="open")
    with ExitStack() as stack:
        stream, block, channels = open_input(sd, stack, ident, info)
        audio = collect(stream, block, stopped, detector, float(job.get("sensitivity", 55)) / 100,
                        emit=emit, channels=channels, probe=job["op"] == "probe", patterns=patterns,
                        reference_wake=reference_wake,
                        endpoint=job["op"] in ("enroll", "verify", "diagnostic"), timing=timing,
                        word_sample=job["op"] in ("enroll", "verify"), pause_ms=job.get("pause_ms", 640))
    if audio is None:
        return
    if job["op"] in ("enroll", "verify"):
        if job["op"] == "verify":
            verifier = Pattern(job["references"])
            match = any(verifier.matches(audio[i:i+BLOCK]) for i in range(0, len(audio)-BLOCK+1, BLOCK))
            emit("pattern", sample=[], match=match)
            return
        try:
            sample = template(audio)
        except ValueError:
            emit("silence", signal="unclear")
            return
        refs = job.get("references", [])
        # Enrollment requires agreement with earlier examples. Detection still
        # requires two independent template votes at its stricter threshold.
        valid = all(similarity(numpy.asarray(sample), numpy.asarray(ref)) >= .82 for ref in refs)
        emit("pattern", sample=sample if job["op"] == "enroll" and valid else [], match=valid)
        return
    emit("decoding")
    quick = job["op"] == "listen" and job.get("quick", False)
    keep_reading = job.get("review_errors") or job["op"] != "wake"
    audit = {} if quick or job.get("captions") or job.get("review_errors") or job["op"] in ("diagnostic", "wake_test") or job["lang"] == "fa-en" else None
    result = recognize(audio, job["lang"], model_name=job["model"], strict=quick or job["op"] != "listen", timing=timing, audit=audit)
    if quick and audit["raw"] and (not result or timing.get("clipped") or timing.get("capped")):
        emit("result", text=audit["raw"], review_only=True, timing=timing,
             first_pass=audit.get("first_pass", ""))
        return
    if (audit and audit.get("review_command") and job["op"] in ("listen", "wake", "diagnostic", "wake_test")
            and not timing.get("clipped") and not timing.get("capped")):
        emit("result", text=audit["raw"], review_only=True, timing=timing,
             **({"first_pass": audit["first_pass"]} if "first_pass" in audit and keep_reading else {}))
        return
    if result:
        if len(result) <= 500:
            emit("result", text=result, timing=timing,
                 **({"first_pass": audit["first_pass"]} if audit and audit.get("first_pass") and job["op"] != "wake" else {}))
        else:
            emit("silence", signal="incomplete", timing=timing)
    else:
        emit("silence", signal="unclear", timing=timing, **(audit or {}))


session_wake_model = lru_cache(maxsize=1)(wake_model)


def wake_session(job):
    """Park without a device between turns. Parent EOF also ends an armed worker."""
    from queue import Queue
    requests = Queue()

    def read_requests():
        try:
            if os.name == "nt":
                import ctypes
                import msvcrt
                handle = ctypes.c_void_p(msvcrt.get_osfhandle(sys.stdin.fileno()))
                available = ctypes.c_ulong()
            while True:
                # A blocking CRT stdin read can deadlock audio DLL imports on Windows.
                if os.name == "nt":
                    if not ctypes.windll.kernel32.PeekNamedPipe(handle, None, 0, None, ctypes.byref(available), None):
                        return
                    if not available.value:
                        sleep(.04)
                        continue
                line = sys.stdin.buffer.readline(131072)
                if not line:
                    return
                requests.put(json.loads(line))
        finally:
            os._exit(0)

    threading.Thread(target=read_requests, daemon=True).start()
    while job["op"] == "wake":
        serial = job["turn"]
        def emit(event, **fields):
            send(event, turn=serial, **fields)
        capture(job, threading.Event(), emit)
        emit("parked")
        job = requests.get()


def load_piper(language, folder):
    from piper import PiperVoice, PiperConfig
    import onnxruntime as ort
    path = folder / "piper" / (PIPER[language] + ".onnx")
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    opts.inter_op_num_threads = 1
    settings = json.loads(path.with_suffix(".onnx.json").read_text(encoding="utf-8"))
    return PiperVoice(session=ort.InferenceSession(str(path), opts, providers=["CPUExecutionProvider"]),
                      config=PiperConfig.from_dict(settings))


def synthesize(text, language, speed, folder=MODELS):
    from piper import SynthesisConfig
    voice = load_piper(language, folder)
    config = SynthesisConfig(length_scale=1 / speed)
    for chunk in voice.synthesize(text, syn_config=config):
        yield chunk.sample_rate, chunk.audio_int16_bytes


def open_output(sd, stack, device, source_rate):
    info = sd.query_devices(device, "output")
    native = round(info["default_samplerate"]) or source_rate
    modes = [(source_rate, 1), (native, 1)]
    if info["max_output_channels"] >= 2:
        modes.extend([(native, 2), (source_rate, 2)])
    for rate, channels in dict.fromkeys(modes):
        try:
            stream = sd.RawOutputStream(device=device, samplerate=rate, channels=channels, dtype="int16")
            stack.callback(stream.close)
            stream.start()
            return stream, rate, channels
        except sd.PortAudioError as exc:
            stack.close()
            last = exc
    raise last


def play_piper(sd, job, chunks):
    """Use one device for the whole reply and drain its final samples before exit."""
    import numpy as np
    stream = None
    with ExitStack() as stack:
        for source, raw in chunks:
            if not raw:
                continue
            if stream is None:
                send("stage", step="output")
                device = pick(devices(sd, "output"), job["output"]) if job.get("output") else None
                stream, rate, channels = open_output(sd, stack, device, source)
            samples = np.frombuffer(raw, dtype=np.int16)
            if source != rate:
                samples = resample(samples, max(1, round(len(samples) * rate / source)))
            if channels == 2:
                samples = np.repeat(samples, 2)
            send("speaking")
            stream.write(samples.tobytes())
        if stream is None:
            raise ValueError("Voice produced no samples")
        stream.stop()


def speak(job):
    text = job["text"][:1800 if job.get("chat") else 280]
    speed = max(0.7, min(1.4, float(job["speed"])))
    if job["engine"] == "sapi":
        voice = sapi()
        voices = voice.GetVoices()
        audio = voice.GetAudioOutputs()
        speaker = pick(tokens(voices), job.get("speaker"))
        send("stage", step="output")
        device = pick(tokens(audio), job.get("output"))
        if speaker is not None:
            voice.Voice = voices.Item(speaker)
        if device is not None:
            voice.AudioOutput = audio.Item(device)
        voice.Rate = round((speed - 1) * 10)
        send("speaking")
        voice.Speak(text, 16)  # SVSFIsNotXML: treat all content as plain text.
    else:
        import sounddevice as sd
        play_piper(sd, job, synthesize(text, job["engine"], speed))
    send("spoken")


def check(groups):
    import sounddevice
    import numpy as np
    for model_name in groups:
        if model_name == "tinyasr":
            from .tinyasr import engine
            runtime = engine(MODELS)
            for lang in ("fa", "en"):
                runtime.model(lang)
            with runtime.buffer(bytes(16000 * 4)) as silence:
                runtime.detect(silence, 16000)
        elif model_name in RECOGNIZERS:
            load_asr(MODELS, model_name)
    if "wake" in groups:
        wake_model().predict(np.zeros(BLOCK, dtype=np.int16))
    for lang, message in (("fa", "سلام"), ("en", "Hello")):
        if lang in groups:
            if not any(pcm for _, pcm in synthesize(message, lang, 1)):
                raise RuntimeError("Piper produced no audio")
    print("Local model checks passed. No recording or playback.")


def main():
    if "--check" in sys.argv:
        check(sys.argv[2:])
        return
    job = json.loads(sys.stdin.buffer.readline(131072))
    op = job["op"]
    if op == "devices":
        enumerate_devices()
    elif op == "wake" and "turn" in job:
        wake_session(job)
    elif op in ("listen", "wake", "wake_test", "probe", "enroll", "verify", "diagnostic"):
        stop = threading.Event()
        threading.Thread(target=monitor, args=(stop,), daemon=True).start()
        capture(job, stop)
    elif op == "speak":
        threading.Thread(target=monitor, args=(threading.Event(),), daemon=True).start()
        speak(job)
    else:
        raise ValueError("Invalid voice job")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        send("error", reason=f"{type(error).__name__}: {str(error)[:220]}")
        sys.exit(1)
