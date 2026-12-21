"""Keep source virtual environments separate from installed and portable workers."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys

from . import ROOT
from .memory import data_dir


def bundled():
    return (ROOT / "entry.py").is_file() and (ROOT.parent / "Jarvis.exe").is_file()


def worker_env(kind):
    if kind not in {"voice", "vision"}:
        raise ValueError("Unknown worker")
    if not bundled():
        return ROOT / (".venv-" + kind)
    location = os.path.normcase(str(ROOT.resolve())).encode("utf-8")
    return data_dir() / "workers" / hashlib.sha256(location).hexdigest()[:16] / kind


def sign_in_command():
    if bundled():
        return f'"{ROOT.parent / "Jarvis.exe"}"'
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    if not pythonw.is_file():
        raise FileNotFoundError(pythonw)
    return subprocess.list2cmdline([str(pythonw), str(ROOT / "main.py")])
