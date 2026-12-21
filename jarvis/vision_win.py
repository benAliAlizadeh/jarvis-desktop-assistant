"""Small Windows input surface. Recheck the chosen visible target for every single gesture."""
import ctypes as c
from ctypes import wintypes as w
import os
from functools import lru_cache

import psutil
from PySide6.QtCore import QRect
from PySide6.QtGui import QGuiApplication, QImage

from .vision import Target, MAX_PIXELS
from .language import tr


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


class CaptureError(OSError):
    """A user-facing capture failure, with no title, application path or image data."""


class NotForeground(CaptureError):
    def __init__(self):
        super().__init__(tr("V02 • The selected window is not in front. Try again or use Select region.",
                            "V02 • پنجرهٔ انتخابی در جلو نیست. دوباره امتحان کن یا «انتخاب ناحیه» را بزن."))


def checked_monitor(target):
    try:
        current, rect = inspect(target.handle)
    except OSError:
        raise CaptureError(tr("V01 • Window unavailable. Restore it and list windows again.",
                              "V01 • پنجره در دسترس نیست. آن را باز کن و دوباره «فهرست پنجره‌ها» را بزن.")) from None
    if current != target:
        raise CaptureError(tr("V01 • The window changed. List windows and select it again.",
                              "V01 • پنجره تغییر کرده. «فهرست پنجره‌ها» را بزن و دوباره انتخابش کن."))
    return rect


def in_front(target):
    return user32().GetForegroundWindow() == target.handle


def activate(target):
    checked_monitor(target)
    if not in_front(target) and not user32().SetForegroundWindow(w.HWND(target.handle)):
        raise NotForeground()


def foreground(target):
    screen = checked_monitor(target)
    if not in_front(target):
        raise NotForeground()
    return screen


def screenshot(screen):
    if screen not in QGuiApplication.screens():
        raise CaptureError(tr("V03 • Display disconnected. Refresh the list.",
                              "V03 • نمایشگر جدا شده. فهرست را تازه کن."))
    image = screen.grabWindow(0).toImage()
    image.setDevicePixelRatio(1)
    if image.isNull() or image.width() * image.height() > MAX_PIXELS:
        raise CaptureError(tr("V03 • Cannot read this display. Try capturing a smaller window.",
                              "V03 • تصویر نمایشگر در دسترس نیست. یک پنجرهٔ کوچک‌تر را امتحان کن."))
    return image


def qt_crop(monitor, bounds):
    # Qt may show a panel model while Win32 reports a display device path.
    # Windows keeps screen origins in desktop coordinates. Qt sizes can be
    # scaled, so verify the actual grab's pixels, not the logical geometry size.
    x, y, right, bottom = monitor
    matches = [s for s in QGuiApplication.screens() if s.geometry().getCoords()[:2] == (x, y)]
    if len(matches) != 1 or (right - x) * (bottom - y) > MAX_PIXELS:
        return QImage()
    image = screenshot(matches[0])
    if (image.width(), image.height()) != (right - x, bottom - y):
        return QImage()
    left, top, end, base = bounds
    return image.copy(left - x, top - y, end - left, base - top)


class BitmapInfo(c.Structure):
    # BITMAPINFOHEADER with an unused RGBQUAD. Negative height means top-down.
    _fields_ = [("size", c.c_uint32), ("width", c.c_int32), ("height", c.c_int32),
                ("planes", c.c_uint16), ("bits", c.c_uint16), ("rest", c.c_uint32 * 7)]


@lru_cache(maxsize=1)
def capture_apis():
    user = user32()
    gdi = c.WinDLL("gdi32", use_last_error=True)
    handle, integer = c.c_void_p, c.c_int
    for api, name, result, args in (
        (user, "GetDC", handle, [w.HWND]),
        (user, "ReleaseDC", integer, [w.HWND, handle]),
        (gdi, "CreateCompatibleDC", handle, [handle]),
        (gdi, "CreateDIBSection", handle, [handle, c.POINTER(BitmapInfo), c.c_uint32,
                                           c.POINTER(handle), handle, c.c_uint32]),
        (gdi, "SelectObject", handle, [handle, handle]),
        (gdi, "BitBlt", integer, [handle, integer, integer, integer, integer, handle, integer, integer, c.c_uint32]),
        (gdi, "GdiFlush", integer, []),
        (gdi, "DeleteObject", integer, [handle]),
        (gdi, "DeleteDC", integer, [handle]),
    ):
        func = getattr(api, name)
        func.argtypes, func.restype = args, result
    return user, gdi


def desktop_crop(bounds):
    """Copy only the visible physical rectangle if Qt cannot map the screen."""
    left, top, right, bottom = bounds
    width, height = right - left, bottom - top
    user, gdi = capture_apis()
    source = user.GetDC(None)
    if not source:
        raise OSError
    dest = bitmap = previous = None
    try:
        dest = gdi.CreateCompatibleDC(source)
        if not dest:
            raise OSError
        info = BitmapInfo(size=40, width=width, height=-height, planes=1, bits=24)
        address = c.c_void_p()
        bitmap = gdi.CreateDIBSection(source, c.byref(info), 0, c.byref(address), None, 0)
        if not bitmap or not address.value:
            raise OSError
        previous = gdi.SelectObject(dest, bitmap)
        if not previous:
            raise OSError
        # SRCCOPY | CAPTUREBLT includes visible layered overlays.
        if not gdi.BitBlt(dest, 0, 0, width, height, source, left, top, 0x40CC0020) or not gdi.GdiFlush():
            raise OSError
        stride = (width * 3 + 3) & ~3
        pixels = c.string_at(address, stride * height)
        return QImage(pixels, width, height, stride, QImage.Format_BGR888).convertToFormat(QImage.Format_RGB32)
    finally:
        if previous:
            gdi.SelectObject(dest, previous)
        if bitmap:
            gdi.DeleteObject(bitmap)
        if dest:
            gdi.DeleteDC(dest)
        user.ReleaseDC(None, source)


def visible_image(target):
    monitor = foreground(target)
    x, y, right, bottom = monitor
    left, top, end, base = target.bounds
    if not (x <= left < end <= right and y <= top < base <= bottom):
        raise CaptureError(tr("V03 • Display layout changed. Refresh the window list.",
                              "V03 • چیدمان نمایشگرها تغییر کرده. فهرست پنجره‌ها را تازه کن."))
    size = (end - left, base - top)
    if size[0] * size[1] > MAX_PIXELS:
        raise CaptureError(tr("V04 • Window too large. Make it smaller and list windows again.",
                              "V04 • پنجره بیش از حد بزرگ است. آن را کوچک کن و فهرست را تازه کن."))
    try:
        image = qt_crop(monitor, target.bounds)
    except (OSError, RuntimeError):
        image = QImage()
    if image.isNull() or (image.width(), image.height()) != size:
        foreground(target)
        try:
            image = desktop_crop(target.bounds)
        except (OSError, c.ArgumentError, ValueError):
            image = QImage()
    if monitor != foreground(target):
        raise CaptureError(tr("V03 • Display changed during capture. Refresh the window list.",
                              "V03 • نمایشگر هنگام ثبت تصویر تغییر کرد. فهرست پنجره‌ها را تازه کن."))
    if image.isNull() or (image.width(), image.height()) != size:
        raise CaptureError(tr("V05 • Window capture failed. Try Select region on that display.",
                              "V05 • گرفتن تصویر پنجره ناموفق بود. روی همان نمایشگر «انتخاب ناحیه» را بزن."))
    return image.convertToFormat(QImage.Format_RGB32)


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
