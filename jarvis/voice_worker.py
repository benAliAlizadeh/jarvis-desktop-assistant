"""One local audio task per process. The parent may stop it at any time.

Only UTF-8 JSON control messages cross the pipes. Audio stays in process memory.
"""
import json
import os
import sys
import threading
from contextlib import ExitStack

os.environ.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", OMP_NUM_THREADS="2",
                  OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
from .voice_config import MODELS, PIPER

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


def collect(stream, block, stopped, detector=None, threshold=0.55, emit=send, *, channels=1, probe=False):
    import numpy as np
    frames = []
    count = 0
    heard = 0
    quiet = 0
    above = 0
    peak = 0
    triggered = detector is not None
    emit("testing" if probe else "armed" if triggered else "listening")
    while not stopped.is_set() and count < (TEST_BLOCKS if probe else MAX_BLOCKS):
        data, overflow = stream.read(block)
        pcm = np.frombuffer(data, dtype=np.int16)
        if len(pcm) != block * channels:
            raise OSError("Incomplete microphone input")
        if channels > 1:
            pcm = pcm.reshape(-1, channels).mean(axis=1).astype(np.int16)
        pcm = resample(pcm, BLOCK)
        if detector is not None:
            score = max(detector.predict(pcm).values(), default=0)
            above = above + 1 if score >= threshold else 0
            if above >= 2:
                detector = None
                emit("listening")
            continue
        count += 1
        if not probe:
            frames.append(pcm.copy())
        rms = float(np.sqrt(np.mean(pcm.astype(np.float32) ** 2)))
        emit("level", value=min(100, int(rms / 32)))
        peak = max(peak, rms)
        if rms >= MIN_RMS:
            quiet = 0
            heard += 1
        else:
            quiet += 1
        if triggered and ((heard >= 2 and quiet >= 14) or (heard < 2 and len(frames) >= 65)):
            break
    emit("level", value=0)
    if probe:
        emit("tested", signal="ok" if heard >= 2 else "weak" if peak else "silent")
        return None
    if len(frames) < 3 or heard < 2:
        emit("silence", signal="short" if len(frames) < 3 else "weak" if peak else "silent")
        return None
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


def capture(job, stopped):
    send("stage", step="driver")
    import sounddevice as sd
    import numpy  # Finish importing before opening a live input stream.
    detector = None
    if job["op"] == "wake":
        send("stage", step="wake")
        detector = wake_model()
    send("stage", step="input")
    try:
        ident = pick(devices(sd, "input"), job["mic"]) if job.get("mic") else None
        info = sd.query_devices(ident, "input")
    except (ValueError, sd.PortAudioError):
        send("error", step="input")
        return
    send("stage", step="open")
    with ExitStack() as stack:
        stream, block, channels = open_input(sd, stack, ident, info)
        audio = collect(stream, block, stopped, detector, float(job.get("sensitivity", 55)) / 100,
                        emit=send, channels=channels, probe=job["op"] == "probe")
    if audio is None:
        return
    send("decoding")
    result = recognize(audio, job["lang"], model_name=job["model"])
    if result:
        send("result", text=result[:500])
    else:
        send("silence", signal="unclear")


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
    elif op in ("listen", "wake", "probe"):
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
