"""Small Windows input surface. Recheck the chosen visible target for every single gesture."""
import ctypes as c
from ctypes import wintypes as w
import os
from functools import lru_cache

import psutil
from PySide6.QtCore import QRect
from PySide6.QtGui import QGuiApplication

from .vision import Target, MAX_PIXELS


class Monitor(c.Structure):
    _fields_ = [("size", w.DWORD), ("rect", w.RECT), ("work", w.RECT),
                ("flags", w.DWORD), ("device", c.c_wchar * 32)]


class GuiInfo(c.Structure):
    _fields_ = [("size", w.DWORD), ("flags", w.DWORD), ("active", w.HWND), ("focus", w.HWND),
                ("capture", w.HWND), ("menu", w.HWND), ("move", w.HWND), ("caret", w.HWND),
                ("rect", w.RECT)]


class Mouse(c.Structure):
    _fields_ = [("dx", c.c_int32), ("dy", c.c_int32), ("data", c.c_uint32), ("flags", c.c_uint32),
                ("time", c.c_uint32), ("extra", c.c_size_t)]


class Key(c.Structure):
    _fields_ = [("vk", c.c_uint16), ("scan", c.c_uint16), ("flags", c.c_uint32),
                ("time", c.c_uint32), ("extra", c.c_size_t)]


class Packet(c.Union):
    _fields_ = [("mouse", Mouse), ("key", Key)]


class Input(c.Structure):
    _fields_ = [("kind", c.c_uint32), ("packet", Packet)]


def packets(gesture):
    if gesture.kind == "type":
        raw = gesture.text.encode("utf-16-le")
        return [Input(1, Packet(key=Key(scan=int.from_bytes(raw[i:i+2], "little"), flags=flag)))
                for i in range(0, len(raw), 2) for flag in (4, 6)]
    if gesture.kind == "click":
        return [Input(0, Packet(mouse=Mouse(flags=flag))) for flag in (2, 4)]
    if gesture.kind in ("up", "down"):
        delta = 120 if gesture.kind == "up" else -120
        return [Input(0, Packet(mouse=Mouse(flags=0x800, data=delta)))]
    return []


@lru_cache(maxsize=1)
def user32():
    if os.name != "nt":
        raise OSError
    api = c.WinDLL("user32", use_last_error=True)
    for name in ("GetForegroundWindow", "GetAncestor", "WindowFromPoint", "MonitorFromWindow"):
        getattr(api, name).restype = w.HANDLE
    api.WindowFromPoint.argtypes = [w.POINT]
    api.GetAsyncKeyState.restype = c.c_short
    return api


def inspect(handle):
    a = user32()
    hwnd = w.HWND(handle)
    if not a.IsWindowVisible(hwnd) or a.IsIconic(hwnd):
        raise OSError
    pid = w.DWORD()
    if not a.GetWindowThreadProcessId(hwnd, c.byref(pid)) or not pid.value or pid.value == os.getpid():
        raise OSError
    title = c.create_unicode_buffer(1025)
    if not a.GetWindowTextW(hwnd, title, len(title)) or len(title.value) >= 1024:
        raise OSError
    box = w.RECT()
    info = Monitor(size=c.sizeof(Monitor))
    monitor = a.MonitorFromWindow(hwnd, 0)
    if (not monitor or not a.GetMonitorInfoW(w.HANDLE(monitor), c.byref(info))
            or not a.GetWindowRect(hwnd, c.byref(box))):
        raise OSError
    r = info.rect
    bounds = max(r.left, box.left), max(r.top, box.top), min(r.right, box.right), min(r.bottom, box.bottom)
    if bounds[2] - bounds[0] < 12 or bounds[3] - bounds[1] < 12:
        raise OSError
    try:
        process = psutil.Process(pid.value)
        target = Target(handle, pid.value, process.create_time(), title.value, process.exe(), bounds, info.device)
    except psutil.Error:
        raise OSError from None
    return target, (r.left, r.top, r.right, r.bottom)


def windows():
    if os.name != "nt":
        return []
    choices = []

    @c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def visit(hwnd, _):
        try:
            choices.append(inspect(hwnd)[0])
        except (OSError, ValueError, UnicodeError):
            pass
        return len(choices) < 120

    user32().EnumWindows(visit, 0)
    return choices


def activate(target):
    if inspect(target.handle)[0] != target:
        raise OSError
    a = user32()
    if a.GetForegroundWindow() != target.handle and not a.SetForegroundWindow(w.HWND(target.handle)):
        raise OSError


def foreground(target):
    current, screen = inspect(target.handle)
    if current != target or user32().GetForegroundWindow() != target.handle:
        raise OSError
    return screen


def screenshot(screen):
    if screen not in QGuiApplication.screens():
        raise OSError
    image = screen.grabWindow(0).toImage()
    image.setDevicePixelRatio(1)
    if image.isNull() or image.width() * image.height() > MAX_PIXELS:
        raise OSError
    return image


def visible_image(target):
    x, y, right, bottom = foreground(target)
    screen = next((s for s in QGuiApplication.screens() if s.name().lower() == target.monitor.lower()), None)
    if screen is None:
        raise OSError
    image = screenshot(screen)
    if (image.width(), image.height()) != (right - x, bottom - y):
        raise OSError
    foreground(target)
    left, top, end, base = target.bounds
    return image.copy(left - x, top - y, end - left, base - top)


def emergency():
    if os.name != "nt":
        return False
    pressed = user32().GetAsyncKeyState
    return bool(pressed(0x1b) < 0 or all(pressed(k) < 0 for k in (0x11, 0x12, 0x4b)))


def editor_focus(target):
    a = user32()
    info = GuiInfo(size=c.sizeof(GuiInfo))
    name = c.create_unicode_buffer(128)
    if (not a.GetGUIThreadInfo(0, c.byref(info)) or info.active != target.handle
            or not info.focus or info.menu or info.move or info.capture
            or a.GetAncestor(w.HWND(info.focus), 2) != target.handle
            or not a.GetClassNameW(w.HWND(info.focus), name, len(name))
            or name.value.lower() not in ("edit", "richeditd2dpt", "richedit50w")
            or a.GetWindowLongW(w.HWND(info.focus), -16) & 0x20):
        raise OSError
    return info.focus


def point_matches(target, point, image, current):
    if current.isNull() or current.size() != image.size():
        return False
    x, y = point[0] - target.bounds[0], point[1] - target.bounds[1]
    area = QRect(x - 24, y - 24, 49, 49).intersected(image.rect())
    return not area.isEmpty() and image.copy(area) == current.copy(area)


def checked_input(gesture, image, focus):
    """Send at most one mouse gesture or one literal line. Never replay a partial send."""
    target = gesture.target
    a = user32()
    events = packets(gesture)
    foreground(target)
    blocked_keys = (1, 2, 4, 0x10, 0x11, 0x12, 0x1b, 0x5b, 0x5c)
    if any(a.GetAsyncKeyState(key) < 0 for key in blocked_keys):
        raise OSError
    if gesture.point:
        point = w.POINT(*gesture.point)
        if not point_matches(target, gesture.point, image, visible_image(target)):
            raise OSError
        if (a.GetAncestor(w.HWND(a.WindowFromPoint(point)), 2) != target.handle
                or not a.SetCursorPos(*gesture.point)):
            raise OSError
        pos = w.POINT()
        if (not a.GetCursorPos(c.byref(pos)) or (pos.x, pos.y) != gesture.point
                or a.GetAncestor(w.HWND(a.WindowFromPoint(point)), 2) != target.handle):
            raise OSError
    elif not focus or editor_focus(target) != focus:
        raise OSError
    foreground(target)
    if any(a.GetAsyncKeyState(key) < 0 for key in blocked_keys):
        raise OSError
    if events:
        block = (Input * len(events))(*events)
        if a.SendInput(len(events), block, c.sizeof(Input)) != len(events):
            raise OSError
