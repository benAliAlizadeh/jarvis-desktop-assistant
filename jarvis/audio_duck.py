"""Temporarily lower Windows playback session channels during a wake command."""
import ctypes
import os
import subprocess
import sys
from contextlib import ExitStack, contextmanager
from ctypes import POINTER, byref, c_float, c_int, c_uint32, c_void_p
from queue import Empty, Queue
from threading import Thread
from time import monotonic
from uuid import UUID

from . import ROOT


class PlaybackDucker:
    """The desktop owns the pipe. EOF also restores playback if the desktop exits."""
    def __init__(self):
        self.process = None
        self.listening = False

    def begin(self, python):
        if self.listening or os.name != "nt":
            return
        try:
            if self.process is None or self.process.poll() is not None:
                self.close()
                self.process = subprocess.Popen(
                    [str(python), "-m", "jarvis.audio_duck"], cwd=ROOT, stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
            self.process.stdin.write(b"on\n")
            self.process.stdin.flush()
            self.listening = True
        except OSError:
            self.close()

    def end(self):
        if self.listening:
            self.listening = False
            try:
                self.process.stdin.write(b"off\n")
                self.process.stdin.flush()
            except OSError:
                self.close()

    def close(self):
        self.listening = False
        if self.process is not None:
            try:
                self.process.stdin.close()
            except OSError:
                pass
            try:
                self.process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                pass  # Leave the helper time to finish restoring a slow device after EOF.
            self.process = None


# Core Audio interfaces from mmdeviceapi.h, audiopolicy.h and audioclient.h.
def guid(value):
    return (ctypes.c_ubyte * 16).from_buffer_copy(UUID(value).bytes_le)


DEVICE_ENUMERATOR = guid("BCDE0395-E52F-467C-8E3D-C4579291692E")
ENUMERATOR_IID = guid("A95664D2-9614-4F35-A746-DE8DB63617E6")
SESSION_MANAGER = guid("77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F")
SESSION_CONTROL2 = guid("BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D")
CHANNEL_VOLUME = guid("1C158861-B533-4B30-B1CF-E853E51C59B8")


def method(obj, slot, result, *types):
    table = ctypes.cast(obj, POINTER(POINTER(c_void_p))).contents
    return ctypes.WINFUNCTYPE(result, c_void_p, *types)(table[slot])


def call(obj, slot, types, *args):
    status = method(obj, slot, ctypes.c_long, *types)(obj, *args)
    if status < 0:
        raise OSError(f"Core Audio error 0x{status & 0xffffffff:08x}")


def interface(stack, obj, slot, types=(), *args):
    result = c_void_p()
    call(obj, slot, (*types, POINTER(c_void_p)), *args, byref(result))
    stack.callback(method(result, 2, c_uint32), result)  # IUnknown::Release
    return result


@contextmanager
def device_enumerator():
    ole = ctypes.OleDLL("ole32")
    ole.CoInitializeEx(None, 0)
    with ExitStack() as stack:
        stack.callback(ole.CoUninitialize)
        devices = c_void_p()
        ole.CoCreateInstance(DEVICE_ENUMERATOR, None, 1, ENUMERATOR_IID, byref(devices))
        stack.callback(method(devices, 2, c_uint32), devices)
        yield devices


class SessionChannels:
    def __init__(self, pointer):
        self.pointer = pointer
        count = c_uint32()
        call(pointer, 3, (POINTER(c_uint32),), byref(count))
        self.array = c_float * count.value

    def read(self):
        values = self.array()
        call(self.pointer, 7, (c_uint32, POINTER(c_float)), len(values), values)
        return tuple(values)

    def write(self, values):
        call(self.pointer, 6, (c_uint32, POINTER(c_float), c_void_p), len(values), self.array(*values), None)


class PlaybackLevels:
    def __init__(self):
        self.changed = {}

    def lower(self, identity, channels, owner):
        if identity in self.changed:
            return
        original = channels.read()
        reduced = tuple(v * .25 for v in original)
        if any(original):
            channels.write(reduced)
            self.changed[identity] = (channels, original, reduced, owner.pop_all())

    def restore(self):
        for channels, original, reduced, owner in self.changed.values():
            with owner:
                try:
                    current = channels.read()
                    restored = tuple(old if abs(now - low) < 1e-6 else now
                                     for old, low, now in zip(original, reduced, current))
                    if current != restored:
                        channels.write(restored)
                except OSError:
                    pass  # A player or device may have disconnected mid-command.
        self.changed.clear()

    def scan(self, devices):
        with ExitStack() as stack:
            endpoints = interface(stack, devices, 3, (c_int, c_uint32), 0, 1)  # active render endpoints
            count = c_uint32()
            call(endpoints, 3, (POINTER(c_uint32),), byref(count))
            for index in range(count.value):
                try:
                    with ExitStack() as endpoint:
                        device = interface(endpoint, endpoints, 4, (c_uint32,), index)
                        manager = interface(endpoint, device, 3, (c_void_p, c_uint32, c_void_p), SESSION_MANAGER, 23, None)
                        sessions = interface(endpoint, manager, 5)
                        self.scan_sessions(sessions)
                except OSError:
                    continue

    def scan_sessions(self, sessions):
        count = c_int()
        call(sessions, 3, (POINTER(c_int),), byref(count))
        for index in range(count.value):
            try:
                with ExitStack() as stack:
                    session = interface(stack, sessions, 4, (c_int,), index)
                    state = c_int()
                    call(session, 3, (POINTER(c_int),), byref(state))
                    if state.value != 1:  # AudioSessionStateActive
                        continue
                    detail = interface(stack, session, 0, (c_void_p,), SESSION_CONTROL2)
                    name = c_void_p()
                    call(detail, 13, (POINTER(c_void_p),), byref(name))
                    stack.callback(ctypes.windll.ole32.CoTaskMemFree, name)
                    identity = ctypes.wstring_at(name)
                    if identity not in self.changed:
                        with ExitStack() as owner:
                            volume = interface(owner, session, 0, (c_void_p,), CHANNEL_VOLUME)
                            self.lower(identity, SessionChannels(volume), owner)
            except OSError:
                continue


def serve(stream, levels, devices):
    messages = Queue()

    def receive():
        try:
            for line in stream:
                messages.put(line.strip())
        finally:
            messages.put(None)

    Thread(target=receive, daemon=True).start()
    deadline = None
    try:
        while True:
            try:
                command = messages.get(timeout=.2 if deadline else None)
            except Empty:
                command = b"tick"
            if command is None:
                return
            if command == b"on":
                deadline = monotonic() + 16
            if command == b"off" or (deadline and monotonic() >= deadline):
                levels.restore()
                deadline = None
            elif deadline:
                try:
                    levels.scan(devices)
                except OSError:
                    pass
    finally:
        levels.restore()


if __name__ == "__main__" and os.name == "nt":
    with device_enumerator() as devices:
        serve(sys.stdin.buffer, PlaybackLevels(), devices)
