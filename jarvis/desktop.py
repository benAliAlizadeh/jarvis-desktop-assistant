"""Explicit Windows actions and hotkeys, all inactive outside normal Windows runs."""
from .language import tr
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import subprocess

import psutil
from PySide6.QtCore import QAbstractNativeEventFilter, QFileInfo, QTimer
from .runtime import sign_in_command
from .windows import WIN

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE = "JarvisDesktop"
MEDIA = {"mute": 0xAD, "down": 0xAE, "up": 0xAF}


def startup_enabled():
    if os.name != "nt":
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as handle:
            return winreg.QueryValueEx(handle, VALUE)[0] == sign_in_command()
    except OSError:
        return False


def startup(enable):
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN, 0, winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE) as handle:
        if enable:
            try:
                cmd = sign_in_command()
            except FileNotFoundError:
                raise OSError(tr("pythonw.exe not found.", "pythonw.exe پیدا نشد.")) from None
            if len(cmd) > 260:
                raise OSError(tr("Use a shorter path for sign-in launch.", "برای اجرای خودکار، مسیر کوتاه‌تری انتخاب کن."))
            winreg.SetValueEx(handle, VALUE, 0, winreg.REG_SZ, cmd)
        else:
            try:
                if winreg.QueryValueEx(handle, VALUE)[0] == sign_in_command():
                    winreg.DeleteValue(handle, VALUE)
            except FileNotFoundError:
                pass


def lookup(path):
    """Return one visible top-level window by exact executable, never a partial title."""
    if os.name != "nt":
        return None
    if path.lower().endswith(".lnk"):
        path = QFileInfo(path).symLinkTarget()
        # Browser shortcuts can represent distinct web apps. Never guess which one.
        if Path(path).name.lower() in ("chrome.exe", "chrome_proxy.exe", "msedge.exe", "firefox.exe"):
            return None
    if not path.lower().endswith(".exe") or not Path(path).is_file():
        return None
    wanted = os.path.normcase(os.path.abspath(path))
    user = ctypes.windll.user32
    matches = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _):
        handle = wintypes.HWND(hwnd)
        if not user.IsWindowVisible(handle) or not user.GetWindowTextLengthW(handle):
            return True
        pid = wintypes.DWORD()
        user.GetWindowThreadProcessId(handle, ctypes.byref(pid))
        if pid.value == os.getpid():
            return True
        try:
            if os.path.normcase(psutil.Process(pid.value).exe()) == wanted:
                matches.append((hwnd, pid.value))
        except (psutil.Error, OSError):
            pass
        return True

    user.EnumWindows(visit, 0)
    return matches[0] if matches else None


def focus(action):
    if action.kind not in ("exe", "link"):
        return False
    window = lookup(action.target)
    if not window:
        return False
    user = ctypes.windll.user32
    handle = wintypes.HWND(window[0])
    if user.IsIconic(handle):
        user.ShowWindow(handle, 9)
    if not user.SetForegroundWindow(handle):
        user.FlashWindow(handle, True)
    return True


def describe_window(window):
    text = ctypes.create_unicode_buffer(512)
    ctypes.windll.user32.GetWindowTextW(wintypes.HWND(window[0]), text, len(text))
    return text.value


def control(op, target="", expected=None):
    if os.name != "nt":
        raise OSError(tr("This command requires Windows.", "این فرمان فقط در ویندوز اجرا می‌شود."))
    if op in MEDIA:
        press = ctypes.windll.user32.keybd_event
        press(MEDIA[op], 0, 0, 0)
        press(MEDIA[op], 0, 2, 0)
    elif op == "close":
        if not expected or lookup(target) != expected:
            raise OSError(tr("The window changed or closed. Try again.", "پنجره تغییر کرده یا بسته شده. دوباره تلاش کن."))
        if not ctypes.windll.user32.PostMessageW(wintypes.HWND(expected[0]), 0x0010, 0, 0):
            raise OSError(tr("Close request denied.", "درخواست بستن پذیرفته نشد."))
    elif op == "shutdown":
        subprocess.run([str(WIN / "System32/shutdown.exe"), "/s", "/t", "0"],
                       creationflags=subprocess.CREATE_NO_WINDOW, check=True)
    else:
        raise ValueError(tr("Unsupported action.", "فرمان پشتیبانی نمی‌شود."))


def stats():
    cpu = psutil.cpu_percent()
    ram = psutil.virtual_memory()
    return (tr(f"CPU {cpu:.0f}%   •   RAM {ram.percent:.0f}%   •   {ram.available/1024**3:.1f} GB free", f"پردازنده {cpu:.0f}٪   •   رم {ram.percent:.0f}٪"
            f"   •   {ram.available/1024**3:.1f} گیگابایت رم در دسترس"))


class Hotkeys(QAbstractNativeEventFilter):
    def __init__(self, show, stop):
        super().__init__()
        self.callbacks = {0x3241: ("J", show), 0x3242: ("K", stop)}
        self.registered = []

    def enable(self):
        self.disable()
        for ident, (letter, _) in self.callbacks.items():
            if not ctypes.windll.user32.RegisterHotKey(None, ident, 0x4003, ord(letter)):
                self.disable()
                raise OSError(tr("Ctrl+Alt+J or Ctrl+Alt+K unavailable.", "میانبر Ctrl+Alt+J یا Ctrl+Alt+K در دسترس نیست."))
            self.registered.append(ident)

    def disable(self):
        for ident in self.registered:
            ctypes.windll.user32.UnregisterHotKey(None, ident)
        self.registered.clear()

    def nativeEventFilter(self, event_type, message):
        if bytes(event_type) in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == 0x0312 and msg.wParam in self.registered:
                QTimer.singleShot(0, self.callbacks[msg.wParam][1])
                return True, 0
        return False, 0
