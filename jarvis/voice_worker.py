"""One local audio task per process. The parent may stop it at any time.

Only UTF-8 JSON control messages cross the pipes. Audio stays in process memory.
"""
import json
import os
import sys
import threading

os.environ.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", OMP_NUM_THREADS="2",
                  OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
from .voice_config import MODELS, PIPER

RATE = 16000
BLOCK = 1280  # openWakeWord uses 80 ms windows.
MAX_BLOCKS = 150


def send(event, **fields):
    print(json.dumps(dict(event=event, **fields)), flush=True)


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


def resample(samples, size):
    import numpy as np
    if len(samples) == size:
        return samples
    return np.interp(np.arange(size) * (len(samples) / size), np.arange(len(samples)), samples).astype(np.int16)


def wake_model(folder=MODELS):
    from openwakeword.model import Model
    models = folder / "wake"
    return Model(wakeword_models=[str(models / "hey_jarvis_v0.1.onnx")], inference_framework="onnx",
                 melspec_model_path=str(models / "melspectrogram.onnx"),
                 embedding_model_path=str(models / "embedding_model.onnx"), ncpu=1)


def recognize(audio, language, folder=MODELS, model_name="base"):
    import numpy as np
    from faster_whisper import WhisperModel
    if language not in ("en", "fa", "auto"):
        raise ValueError("Unknown recognition language")
    if model_name not in ("base", "small"):
        raise ValueError("Unsupported model")
    # Examples give the multilingual model command context. Review is the default.
    prompt = ("دستورات ویندوز به فارسی. کروم رو باز کن. ماشین حساب رو باز کن. یوتیوب رو باز کن. "
              "گوگل رو باز کن. وضعیت سیستم. صدا رو کم کن. ساعت ۸ یادم بنداز.") if language == "fa" else None
    model = WhisperModel(str(folder / model_name), device="cpu", compute_type="int8",
                         cpu_threads=2, num_workers=1, local_files_only=True)
    segments, _ = model.transcribe(audio.astype(np.float32) / 32768,
                                   language=None if language == "auto" else language,
                                   initial_prompt=prompt, beam_size=3, temperature=0, condition_on_previous_text=False,
                                   max_new_tokens=96, without_timestamps=True,
                                   vad_filter=True, vad_parameters={"min_silence_duration_ms": 400,
                                                                   "min_speech_duration_ms": 120})
    return " ".join(seg.text.strip() for seg in segments if seg.no_speech_prob < 0.75).strip()


def collect(stream, block, stopped, detector=None, threshold=0.55, emit=send):
    import numpy as np
    frames = []
    heard = 0
    quiet = 0
    above = 0
    triggered = detector is not None
    emit("armed" if triggered else "listening")
    while not stopped.is_set() and len(frames) < MAX_BLOCKS:
        data, overflow = stream.read(block)
        pcm = resample(np.frombuffer(data, dtype=np.int16), BLOCK)
        if detector is not None:
            score = max(detector.predict(pcm).values(), default=0)
            above = above + 1 if score >= threshold else 0
            if above >= 2:
                detector = None
                emit("listening")
            continue
        frames.append(pcm.copy())
        rms = float(np.sqrt(np.mean(pcm.astype(np.float32) ** 2)))
        emit("level", value=min(100, int(rms / 32)))
        if rms >= 180:
            quiet = 0
            heard += 1
        else:
            quiet += 1
        if triggered and ((heard >= 2 and quiet >= 14) or (heard < 2 and len(frames) >= 65)):
            break
    emit("level", value=0)
    if len(frames) < 3 or heard < 2:
        return None
    return np.concatenate(frames)


def capture(job, stopped):
    import sounddevice as sd
    detector = wake_model() if job["op"] == "wake" else None
    ident = pick(devices(sd, "input"), job.get("mic"))
    rate = RATE
    try:
        sd.check_input_settings(device=ident, channels=1, dtype="int16", samplerate=RATE)
    except sd.PortAudioError:
        rate = int(sd.query_devices(ident, "input")["default_samplerate"])
    block = round(BLOCK * rate / RATE)
    if stopped.is_set():
        send("silence")
        return
    with sd.RawInputStream(device=ident, channels=1, dtype="int16", samplerate=rate, blocksize=block) as stream:
        audio = collect(stream, block, stopped, detector, float(job.get("sensitivity", 55)) / 100)
    if audio is None:
        send("silence")
        return
    send("decoding")
    result = recognize(audio, job["lang"], model_name=job["model"])
    if result:
        send("result", text=result[:500])
    else:
        send("silence")


def synthesize(text, language, speed, folder=MODELS):
    from piper import PiperVoice, PiperConfig, SynthesisConfig
    import onnxruntime as ort
    path = folder / "piper" / (PIPER[language] + ".onnx")
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    opts.inter_op_num_threads = 1
    settings = json.loads(path.with_suffix(".onnx.json").read_text(encoding="utf-8"))
    voice = PiperVoice(session=ort.InferenceSession(str(path), opts, providers=["CPUExecutionProvider"]),
                       config=PiperConfig.from_dict(settings))
    config = SynthesisConfig(length_scale=1 / speed)
    for chunk in voice.synthesize(text, syn_config=config):
        yield chunk.sample_rate, chunk.audio_int16_bytes


def speak(job):
    text = job["text"][:1800 if job.get("chat") else 280]
    speed = max(0.7, min(1.4, float(job["speed"])))
    if job["engine"] == "sapi":
        voice = sapi()
        voices = voice.GetVoices()
        audio = voice.GetAudioOutputs()
        speaker = pick(tokens(voices), job.get("speaker"))
        device = pick(tokens(audio), job.get("output"))
        if speaker is not None:
            voice.Voice = voices.Item(speaker)
        if device is not None:
            voice.AudioOutput = audio.Item(device)
        voice.Rate = round((speed - 1) * 10)
        send("speaking")
        voice.Speak(text, 16)  # SVSFIsNotXML: treat all content as plain text.
    else:
        import numpy as np
        import sounddevice as sd
        output = pick(devices(sd, "output"), job.get("output"))
        for rate, raw in synthesize(text, job["engine"], speed):
            samples = np.frombuffer(raw, dtype=np.int16)
            try:
                sd.check_output_settings(device=output, samplerate=rate, channels=1, dtype="int16")
            except sd.PortAudioError:
                native = int(sd.query_devices(output, "output")["default_samplerate"])
                samples = resample(samples, round(len(samples) * native / rate))
                rate = native
            send("speaking")
            sd.play(samples, samplerate=rate, device=output, blocking=True)
    send("spoken")


def check(groups):
    import sounddevice
    import numpy as np
    from faster_whisper import WhisperModel
    WhisperModel(str(MODELS / ("small" if "small" in groups else "base")), device="cpu", compute_type="int8", local_files_only=True, cpu_threads=2)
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
    job = json.loads(sys.stdin.buffer.readline(32768))
    op = job["op"]
    if op == "devices":
        enumerate_devices()
    elif op in ("listen", "wake"):
        stop = threading.Event()

        def control():
            # EOF means the UI went away. Do not leave a detached mic running.
            if not os.read(sys.stdin.fileno(), 1):
                os._exit(0)
            stop.set()

        threading.Thread(target=control, daemon=True).start()
        capture(job, stop)
    elif op == "speak":
        speak(job)
    else:
        raise ValueError("Invalid voice job")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        send("error", reason=f"{type(error).__name__}: {str(error)[:220]}")
        sys.exit(1)
