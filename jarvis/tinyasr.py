"""Offline Telegram TinyASR file recognition using its published WebAssembly C ABI."""
from contextlib import contextmanager
from functools import lru_cache
import gzip
import json
from time import perf_counter


PACKS = {"fa": "fa.tzf.gz", "en": "en-ru-uk.tzf.gz"}


class TinyASR:
    def __init__(self, folder):
        import wasmtime as wasm
        self.folder = folder
        self.store = wasm.Store()
        self.store.set_limits(memory_size=768 * 1024 * 1024)
        module = wasm.Module.from_file(self.store.engine, str(folder / "tinyasr.wasm"))
        # No WASI, filesystem or network imports. Only the monotonic clock.
        clock = wasm.Func(self.store, wasm.FuncType([], [wasm.ValType.f64()]), perf_counter)
        self.exports = wasm.Instance(self.store, module, [clock]).exports(self.store)
        self.memory = self.exports["memory"]
        self.models = {}
        self.lid = None
        self.languages = []

    def call(self, name, *args):
        return self.exports[name](self.store, *args)

    @contextmanager
    def buffer(self, data):
        n = len(data)
        ptr = self.call("tinyasr_alloc", n)
        if not ptr:
            raise MemoryError("TinyASR allocation failed")
        try:
            self.memory.write(self.store, data, ptr)
            yield ptr
        finally:
            self.call("tinyasr_dealloc", ptr, n)

    def string(self, ptr, limit=65536):
        raw = self.memory.read(self.store, ptr, ptr + limit)
        end = raw.find(0)
        if end < 0:
            raise ValueError("Unterminated TinyASR output")
        return raw[:end].decode("utf-8")

    def asset(self, name):
        with gzip.open(self.folder / name, "rb") as stream:
            return stream.read()

    def model(self, lang):
        if lang not in self.models:
            model, vad = self.asset(PACKS[lang]), self.asset("silero_vad.onnx.gz")
            with self.buffer(model) as m, self.buffer(vad) as v, self.buffer(bytes(512)) as err:
                handle = self.call("tinyasr_load", m, len(model), v, len(vad), err, 512)
                if not handle:
                    raise ValueError(self.string(err, 512))
                self.models[lang] = handle
        return self.models[lang]

    def detect(self, ptr, samples):
        import numpy as np
        if self.lid is None:
            data = self.asset("tinylid.bin.gz")
            with self.buffer(data) as p:
                self.lid = self.call("tinylid_load", p, len(data))
            if not self.lid:
                raise ValueError("TinyLID could not load its language model")
            self.languages = [self.string(self.call("tinylid_language", self.lid, i), 128)
                              for i in range(self.call("tinylid_num_languages", self.lid))]
        size = len(self.languages) * 4
        with self.buffer(bytes(size)) as out:
            if self.call("tinylid_predict", self.lid, ptr, samples, 16000, 0, out):
                return {}
            probs = np.frombuffer(self.memory.read(self.store, out, out + size), dtype="<f4")
            return dict(zip(self.languages, probs.tolist()))

    def decode(self, ptr, samples, lang):
        model = self.model(lang)
        with self.buffer(lang.encode("ascii") + b"\0") as code, self.buffer(bytes(512)) as err:
            file = self.call("tinyasr_file_new", model, code, 4, err, 512)
            if not file:
                raise ValueError(self.string(err, 512))
        try:
            self.call("tinyasr_file_push", file, ptr, samples)
            self.call("tinyasr_file_finish", file)
            pieces = []
            while result := self.call("tinyasr_file_next", file):
                for word in json.loads(self.string(result)):
                    pieces.extend(("" if word.get("join") else " ", word["text"]))
            return "".join(pieces).strip()
        finally:
            self.call("tinyasr_file_free", file)


@lru_cache(maxsize=1)
def engine(folder):
    return TinyASR(folder / "tinyasr")


def recognize(audio, language, folder, strict, timing, audit):
    started = perf_counter()
    runtime = engine(folder)
    pcm = (audio.astype("<f4") / 32768).tobytes()
    selected = language
    uncertain = False
    check_other_language = False
    text = ""
    with runtime.buffer(pcm) as ptr:
        if language in ("auto", "fa-en"):
            scores = runtime.detect(ptr, len(audio))
            top = max(scores, key=scores.get) if scores else ""
            selected = max(PACKS, key=lambda code: scores.get(code, 0)) if scores else ""
            uncertain = top != selected
            check_other_language = uncertain or scores.get(selected, 0) < .5
            if language == "auto" and uncertain:
                selected = ""
        if selected:
            runtime.model(selected)
        loaded = perf_counter()
        if selected:
            text = runtime.decode(ptr, len(audio), selected)
            if strict and check_other_language and language == "fa-en" and len(audio) <= 5 * 16000:
                from .voice_worker import command_target, needs_command_review
                if not text or needs_command_review(text):
                    other = "fa" if selected == "en" else "en"
                    alternate = runtime.decode(ptr, len(audio), other)
                    if command_target(alternate):
                        if audit is not None:
                            audit["first_pass"] = text[:500]
                        selected, text = other, alternate
                        uncertain = True
    if timing is not None:
        timing.update(language=selected, load_ms=round(1000 * (loaded - started)),
                      decode_ms=round(1000 * (perf_counter() - loaded)))
    if audit is not None:
        audit["raw"] = text[:500]
        if strict and uncertain and text:
            from .voice_worker import command_target
            audit["review_command"] = bool(command_target(text))
    return "" if strict and uncertain else text
