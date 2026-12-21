"""App-scoped generic credentials for the current Windows user. Never fall back to a file."""
import ctypes as c
import os
import re

from .cloud_api import Blocked, SERVICES, validate_key
from .language import tr

PREFIX = "JarvisDesktop/Online/v1/"
GENERIC, LOCAL_MACHINE, NOT_FOUND = 1, 2, 1168
DWORD = c.c_uint32


class Credential(c.Structure):
    _fields_ = [("Flags", DWORD), ("Type", DWORD), ("TargetName", c.c_wchar_p),
                ("Comment", c.c_wchar_p), ("LastWritten", DWORD * 2),
                ("CredentialBlobSize", DWORD), ("CredentialBlob", c.c_void_p),
                ("Persist", DWORD), ("AttributeCount", DWORD), ("Attributes", c.c_void_p),
                ("TargetAlias", c.c_wchar_p), ("UserName", c.c_wchar_p)]


def target(account):
    if account == "youtube-catalogue":
        return "JarvisDesktop/Media/v1/" + account
    if account not in set(SERVICES) - {"custom"} and not re.fullmatch("custom-[0-9a-f]{2,640}", account):
        raise Blocked(tr("Unknown key target.", "مقصد کلید معتبر نیست."))
    return PREFIX + account


def unavailable():
    return Blocked(tr("Windows Credential Manager unavailable. Nothing was sent.",
                      "مدیریت اعتبارنامهٔ ویندوز در دسترس نیست. چیزی ارسال نشد."))


def vault():
    if os.name != "nt":
        raise unavailable()
    try:
        api = c.WinDLL("advapi32.dll", use_last_error=True)
        pointer = c.POINTER(Credential)
        api.CredReadW.argtypes = (c.c_wchar_p, DWORD, DWORD, c.POINTER(pointer))
        api.CredWriteW.argtypes = (pointer, DWORD)
        api.CredDeleteW.argtypes = (c.c_wchar_p, DWORD, DWORD)
        api.CredFree.argtypes = (c.c_void_p,)
        api.CredFree.restype = None
        return api
    except (AttributeError, OSError):
        raise unavailable() from None


def save(account, secret):
    name = target(account)
    raw = validate_key(secret).encode("ascii")
    api = vault()
    buffer = c.create_string_buffer(raw)
    item = Credential(Type=GENERIC, TargetName=name, UserName="Jarvis Desktop", Persist=LOCAL_MACHINE,
                      CredentialBlobSize=len(raw), CredentialBlob=c.addressof(buffer))
    try:
        if not api.CredWriteW(c.byref(item), 0):
            raise unavailable()
    finally:
        c.memset(buffer, 0, len(buffer))


def read(account):
    name = target(account)
    api = vault()
    ptr = c.POINTER(Credential)()
    if not api.CredReadW(name, GENERIC, 0, c.byref(ptr)):
        if c.get_last_error() == NOT_FOUND:
            raise Blocked(tr("Save an API key for this service first.", "ابتدا کلید API این سرویس را ذخیره کن."))
        raise unavailable()
    try:
        item = ptr.contents
        if (not item.CredentialBlob or not 8 <= item.CredentialBlobSize <= 2048
                or item.Type != GENERIC or item.TargetName != name):
            raise unavailable()
        try:
            return validate_key(c.string_at(item.CredentialBlob, item.CredentialBlobSize).decode("ascii"))
        except UnicodeError:
            raise unavailable() from None
    finally:
        api.CredFree(ptr)


def forget(account):
    name = target(account)
    if not vault().CredDeleteW(name, GENERIC, 0) and c.get_last_error() != NOT_FOUND:
        raise unavailable()
