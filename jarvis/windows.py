"""Windows-only I/O. Never interpret request text as a command line."""
from .language import tr
import json
import os
import re
import subprocess
from pathlib import Path

from .commands import Action, check_shortcut, key, valid_url

WIN = Path(os.environ.get("SystemRoot", r"C:\Windows"))
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def chrome_path():
    if os.name != "nt":
        return None
    import winreg
    paths = []
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            sub = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe"
            with winreg.OpenKey(root, sub) as reg:
                paths.append(Path(winreg.QueryValueEx(reg, None)[0].strip('"')))
        except OSError:
            pass
    for var in ("LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)"):
        if var in os.environ:
            paths.append(Path(os.environ[var]) / "Google/Chrome/Application/chrome.exe")
    return next((p for p in paths if p.is_absolute() and p.name.lower() == "chrome.exe" and p.is_file()), None)


def shortcuts_in(roots):
    apps = {}
    for root in roots:
        if not root.is_dir():
            continue
        for file in sorted(root.rglob("*.lnk")):
            label = file.stem
            if re.search(r"uninstall|remove|setup|حذف", label, flags=re.I):
                continue
            apps.setdefault(key(label), Action("link", label, str(file)))
    return apps


def packaged_apps():
    # A fixed inventory query, with no input from the user or their PowerShell profile.
    ps = WIN / "System32/WindowsPowerShell/v1.0/powershell.exe"
    command = ("[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; "
               "Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress")
    result = subprocess.run([str(ps), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", command],
                            capture_output=True, timeout=10, check=True, creationflags=HIDDEN)
    rows = json.loads(result.stdout.decode("utf-8-sig") or "[]")
    for row in rows if isinstance(rows, list) else [rows]:
        if not isinstance(row, dict):
            continue
        ident, label = row.get("AppID"), row.get("Name")
        if label and re.fullmatch(r"[\w.-]+![\w.-]+", ident or ""):
            yield Action("store", label, ident)


def menu_roots():
    return [Path(os.environ[var]) / "Microsoft/Windows/Start Menu/Programs"
            for var in ("APPDATA", "PROGRAMDATA") if var in os.environ]


def discover():
    if os.name != "nt":
        return {}
    apps = shortcuts_in(menu_roots())
    try:
        for app in packaged_apps():
            apps.setdefault(key(app.label), app)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass  # Some Windows policies disable PowerShell. Keep Start-menu shortcuts.
    chrome = chrome_path()
    if chrome:
        apps["google chrome"] = Action("exe", "Google Chrome", str(chrome))
    for label, exe in (("Notepad", "notepad.exe"), ("Calculator", "calc.exe")):
        path = WIN / "System32" / exe
        if path.is_file():
            apps.setdefault(key(label), Action("exe", label, str(path)))
    return apps


def open_url(url, browser):
    if not valid_url(url):
        raise ValueError(tr("Invalid website address.", "نشانی سایت معتبر نیست."))
    chrome = chrome_path() if browser == "chrome" else None
    if chrome:
        subprocess.Popen([str(chrome), "--new-tab", url])
    else:
        os.startfile(url)


def launch(action, browser):
    if os.name != "nt":
        raise OSError(tr("Launching requires Windows.", "اجرای واقعی برنامه‌ها به ویندوز نیاز دارد."))
    kind, target = action.kind, action.target
    if kind in ("web", "search"):
        open_url(target, browser)
        return action
    try:
        if kind in ("exe", "folder"):
            check_shortcut(action.label, kind, target)
            path = Path(target)
            if not (path.is_file() if kind == "exe" else path.is_dir()):
                raise OSError(tr("Path not found. Check the shortcut.", "مسیر پیدا نشد. میانبر را بررسی کن."))
            os.startfile(target)
        elif kind == "link" and Path(target).suffix.lower() == ".lnk":
            if not Path(target).is_file():
                raise OSError(tr("Shortcut removed. Refresh the list.", "میانبر حذف شده است. فهرست را تازه کن."))
            os.startfile(target)
        elif kind == "store" and re.fullmatch(r"[\w.-]+![\w.-]+", target):
            subprocess.Popen([str(WIN / "explorer.exe"), "shell:AppsFolder\\" + target])
        else:
            raise ValueError(tr("Unsupported action.", "این عملیات قابل اجرا نیست."))
    except OSError as exc:
        if not action.fallback or getattr(exc, "winerror", None) == 1223:
            raise
        # Let the caller explicitly confirm before switching from local to web.
        return Action("offer_web", action.label, action.fallback)
    return action
