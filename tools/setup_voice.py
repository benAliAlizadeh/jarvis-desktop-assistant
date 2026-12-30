"""Optional, interactive Windows voice setup. Only this installer downloads models."""
from importlib import metadata
import os
import re
import struct
import subprocess
import sys

from jarvis import ROOT
from jarvis.voice_config import ASSETS, MODELS, RECOGNIZERS

from .downloads import download, valid


def get_asset(name, spec, folder=MODELS):
    url = spec["url"]
    fallback = re.sub("/resolve/[0-9a-f]{40}/", "/resolve/main/", url)
    sources = list(dict.fromkeys([url, fallback]))
    download(folder / name, spec, sources, name)


def packages_present(requirements):
    try:
        for spec in requirements:
            item = spec.partition("#")[0].strip()
            if item:
                package, sep, version = item.partition("==")
                if not sep or metadata.version(package) != version:
                    return False
    except metadata.PackageNotFoundError:
        return False
    return True


def prepare_packages(packages):
    specs = (ROOT / "requirements-voice.txt").read_text(encoding="utf-8").splitlines()
    check = [sys.executable, "-m", "pip", "check"]
    if packages_present(specs + packages[2:]) and subprocess.run(check).returncode == 0:
        print("Voice packages already installed. Skipping pip downloads.")
        return
    subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
                    "--only-binary=:all:", "--timeout", "120", *packages], check=True)
    subprocess.run(check, check=True)


def prepare_models(groups):
    ready = set()
    pending = []
    for group in (*RECOGNIZERS, "fa", "wake", "jarvis", "en"):
        if group not in groups:
            continue
        print(f"\nInstalling {group}...")
        for name, spec in ASSETS.items():
            if spec["group"] != group:
                continue
            try:
                get_asset(name, spec)
            except OSError as exc:
                print(f"\n{name} pending. {exc}")
                print("Manual download:", spec["url"])
                print("Save the complete file as", MODELS / name)
                print("Expected SHA-256:", spec["sha256"])
                pending.append(name)
                break
        else:
            ready.add(group)
    if ready.intersection(RECOGNIZERS):
        subprocess.run([sys.executable, "-m", "jarvis.voice_worker", "--check", *sorted(ready)], check=True)
        print("Ready to use:", ", ".join(sorted(ready)))
    if pending:
        raise RuntimeError("Some downloads remain unfinished. Re-run with the same choices. "
                           "Verified files and partial downloads are reused. See docs/VOICE.md.")


def main():
    if sys.version_info[:2] != (3, 12) or struct.calcsize("P") != 8 or os.name != "nt":
        raise RuntimeError("Run Setup-Voice.bat with Windows x64 Python 3.12.")
    print("""JARVIS • Local voice setup
Close Jarvis before installing. Existing verified models will be reused.
1  Push-to-talk, local recognition + Windows SAPI
2  Option 1 + Persian Piper voice
3  Option 1 + Persian and English Piper voices
4  Option 1 + Jarvis and Hey Jarvis wake detection
5  All features
Q  Cancel
Model sizes: Whisper Base ~148 MB, Small ~486 MB, Medium ~1.53 GB or Large-v3-Turbo ~1.62 GB, Piper ~63 MB per voice, wake ~4 MB.
Python packages are extra. See docs/VOICE.md for model sources and licenses.""")
    choice = input("Choose 1-5: ").strip()
    if choice not in ("1", "2", "3", "4", "5"):
        print("Cancelled.")
        return
    size = input("Recognizer: 1 Whisper Base, 2 Small, 3 Medium, 4 Large-v3-Turbo, "
                 "5 Telegram TinyASR (Persian + English, ~76 MB, Apache-2.0) [2]: ").strip()
    sizes = {"1": "base", "2": "small", "3": "medium", "4": "large-v3-turbo", "5": "tinyasr", "": "small"}
    if size not in sizes:
        print("Unknown model. Cancelled.")
        return
    groups = {sizes[size]}
    packages = ["-r", str(ROOT / "requirements-voice.txt")]
    if sizes[size] == "tinyasr":
        packages.append("wasmtime==51.0.0")
    if choice in ("2", "3", "5"):
        groups.add("fa")
        packages.append("piper-tts==1.5.0")
    if choice in ("3", "5"):
        groups.add("en")
    if choice in ("4", "5"):
        print("The optional openWakeWord pretrained models are CC BY-NC-SA 4.0 (non-commercial).")
        if input("Download these models for non-commercial use? [y/N] ").strip().lower() == "y":
            groups.update(("wake", "jarvis"))
            packages.append("openwakeword==0.6.0")
        else:
            print("Skipping wake detection.")
    prepare_packages(packages)
    prepare_models(groups)
    print("Ready. Start Jarvis, choose Voice and test your devices. Microphone and wake mode start off.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("Paused. Re-run setup to continue the download.")
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
