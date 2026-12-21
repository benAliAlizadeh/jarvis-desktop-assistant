"""Opt-in local measurements. No content, credentials, process names or paths in reports."""
from dataclasses import dataclass
import math
from time import perf_counter, process_time

import psutil

from . import VERSION
from .chat import chat_body
from .language import tr

IDLE_SECONDS = 10
MODES = ("idle", "voice", "model")
PROMPT = "Reply only with the word Ready."
MISSING = "—"
UNAVAILABLE = (psutil.Error, AttributeError, NotImplementedError, OSError, TypeError, ValueError)


def request_body(model):
    body = chat_body(model, PROMPT, [], "en")
    body["options"].update(num_predict=96, temperature=0)
    return body


def battery():
    try:
        status = psutil.sensors_battery()
        if status is not None and 0 <= status.percent <= 100:
            power = {True: "AC", False: "DC"}.get(status.power_plugged, "?")
            return f"{status.percent:g}% {power}"
    except UNAVAILABLE:
        pass
    return MISSING


def system_time():
    try:
        times = psutil.cpu_times()
        # Exclude guest time already in user/nice and Windows DPC/interrupt subcounts.
        total = sum(getattr(times, field, 0) for field in
                    ("user", "nice", "system", "idle", "iowait", "irq", "softirq", "steal"))
        return total, times.idle + getattr(times, "iowait", 0)
    except UNAVAILABLE:
        return None


def usage(start, end):
    if start and end:
        elapsed, idle = end[0] - start[0], end[1] - start[1]
        if elapsed > 0 and 0 <= idle <= elapsed:
            return (1 - idle / elapsed) * 100
    return None


def number(value, places=1):
    return f"{value:.{places}f}" if value is not None and math.isfinite(value) else MISSING


@dataclass(frozen=True)
class Result:
    mode: str
    seconds: float
    latency_ms: float | None
    cpu: float
    peak: int | None
    host_cpu: float | None
    host_peak: int | None
    start_power: str
    end_power: str
    voice_cpu: float | None = None
    voice_peak: int | None = None

    @property
    def meets_target(self):
        if self.mode != "idle" or self.seconds < IDLE_SECONDS or self.peak is None:
            return None
        return self.cpu < 1 and self.peak <= 250_000_000

    def cells(self):
        power = self.start_power if self.start_power == self.end_power else self.start_power + " → " + self.end_power
        return [number(self.seconds, 2), number(self.latency_ms, 2), number(self.cpu, 2),
                number(self.peak / 1e6 if self.peak else None), number(self.host_cpu), power]

    def description(self):
        host = number(self.host_peak / 1e9 if self.host_peak else None, 2)
        extra = tr(f"System RAM in use • peak {host} GB", f"اوج رم مصرفی سیستم • {host} GB")
        if self.mode == "voice":
            cpu = number(self.voice_cpu)
            ram = number(self.voice_peak / 1e6 if self.voice_peak else None)
            extra += f"   /   Piper + Whisper   {cpu}%  •  {ram} MB"
        if self.meets_target is not None:
            extra += "   /   " + (tr("Idle target met", "در محدودهٔ هدف") if self.meets_target else
                                  tr("Above idle target", "بالاتر از هدف"))
        return extra


class Sample:
    def __init__(self, mode):
        self.mode = mode
        self.peak = self.host_peak = self.voice_peak = self.first_ms = None
        self.start_power = battery()
        self.host = system_time()
        self.observe()
        self.start_cpu = process_time()
        self.started = perf_counter()

    def observe(self, pid=0):
        try:
            self.peak = max(self.peak or 0, psutil.Process().memory_info().rss)
        except UNAVAILABLE:
            pass
        try:
            mem = psutil.virtual_memory()
            self.host_peak = max(self.host_peak or 0, mem.total - mem.available)
        except UNAVAILABLE:
            pass
        if pid:
            try:
                self.voice_peak = max(self.voice_peak or 0, psutil.Process(pid).memory_info().rss)
            except UNAVAILABLE:
                pass

    def elapsed(self):
        return perf_counter() - self.started

    def first(self):
        if self.first_ms is None:
            self.first_ms = self.elapsed() * 1000

    def finish(self, voice_seconds=None):
        elapsed = max(self.elapsed(), 1e-9)
        cpu = (process_time() - self.start_cpu) * 100 / elapsed
        host = usage(self.host, system_time())
        self.observe()
        worker = voice_seconds * 100 / elapsed if voice_seconds is not None else None
        return Result(self.mode, elapsed, self.first_ms, cpu, self.peak, host, self.host_peak,
                      self.start_power, battery(), worker, self.voice_peak)


def report(results, outcomes):
    lines = [f"Jarvis {VERSION} | local benchmark | decimal MB | unavailable = {MISSING}",
             "Latency: idle command plan / first synthesized buffer / first visible model output",
             "App CPU per logical core, sampled peak app RSS. Host includes other applications.",
             "Battery: start and end levels with power source. No energy estimate.",
             "Mode | seconds | ms | app CPU % | app MB | host CPU % | power"]
    for mode in MODES:
        if mode in results:
            item = results[mode]
            lines.append(" | ".join([mode] + item.cells()))
            lines.append(item.description())
        elif mode in outcomes:
            lines.append(mode + " | " + outcomes[mode])
    return "\n".join(lines)
