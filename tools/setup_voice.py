"""Optional, interactive Windows voice setup. Only this installer downloads models."""
import hashlib
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import urllib.request

from jarvis import ROOT
from jarvis.voice_config import ASSETS, MODELS

CHUNK = 256 * 1024


def valid(path, spec):
    if not path.is_file() or path.stat().st_size != spec["bytes"]:
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == spec["sha256"]


def get_asset(name, spec, folder=MODELS):
    dest = folder / name
    if valid(dest, spec):
        print("Verified", name)
        return
    dest.parent.mkdir(exist_ok=True, parents=True)
    partial = dest.with_name(dest.name + ".part")
    url = spec["url"]
    fallback = re.sub("/resolve/[0-9a-f]{40}/", "/resolve/main/", url)
    for attempt in range(3):
        try:
            offset = partial.stat().st_size if partial.is_file() else 0
            if offset >= spec["bytes"]:
                partial.unlink()
                offset = 0
            req = urllib.request.Request(url if attempt == 0 else fallback)
            if offset:
                req.add_header("Range", f"bytes={offset}-")
            with urllib.request.urlopen(req, timeout=60) as stream:
                if stream.status == 206:
                    if not stream.headers.get("Content-Range", "").startswith(f"bytes {offset}-"):
                        partial.unlink(missing_ok=True)
                        raise OSError("Unexpected download range")
                else:
                    offset = 0
                with partial.open("ab" if offset else "wb") as out:
                    while block := stream.read(CHUNK):
                        offset += len(block)
                        if offset > spec["bytes"]:
                            raise OSError("Unexpected download size")
                        out.write(block)
                        print(f"\r{name}  {offset/spec['bytes']:.0%}  ", end="", flush=True)
            if not valid(partial, spec):
                if partial.stat().st_size >= spec["bytes"]:
                    partial.unlink()
                raise OSError("Incomplete file or checksum mismatch")
            partial.replace(dest)
            print("verified")
            return
        except OSError as exc:
            print(f"\nDownload attempt {attempt + 1} failed for {name}: {exc}")
    raise OSError("Could not verify download. Re-run setup to resume.")


def main():
    if sys.version_info[:2] != (3, 12) or struct.calcsize("P") != 8 or os.name != "nt":
        raise RuntimeError("Run Setup-Voice.bat with Windows x64 Python 3.12.")
    print("""JARVIS • Local voice setup
Close Jarvis before installing. Existing verified models will be reused.
1  Push-to-talk, multilingual Whisper + Windows SAPI
2  Option 1 + Persian Piper voice
3  Option 1 + Persian and English Piper voices
4  Option 1 + Hey Jarvis wake detection
5  All features
Q  Cancel
Model sizes: Whisper Base ~148 MB or Small ~486 MB, Piper ~63 MB per voice, wake ~4 MB.
Python packages are extra. See docs/VOICE.md for model sources and licenses.""")
    choice = input("Choose 1-5: ").strip()
    if choice not in ("1", "2", "3", "4", "5"):
        print("Cancelled.")
        return
    size = input("Whisper: 1 Base (lighter), 2 Small (recommended for Persian) [1]: ").strip()
    groups = {"small" if size == "2" else "base"}
    packages = ["-r", str(ROOT / "requirements-voice.txt")]
    if choice in ("2", "3", "5"):
        groups.add("fa")
        packages.append("piper-tts==1.5.0")
    if choice in ("3", "5"):
        groups.add("en")
    if choice in ("4", "5"):
        print("The optional openWakeWord pretrained models are CC BY-NC-SA 4.0 (non-commercial).")
        if input("Download these models for non-commercial use? [y/N] ").strip().lower() == "y":
            groups.add("wake")
            packages.append("openwakeword==0.6.0")
        else:
            print("Skipping wake detection.")
    subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
                    "--only-binary=:all:", "--timeout", "90", *packages], check=True)
    subprocess.run([sys.executable, "-m", "pip", "check"], check=True)
    for name, spec in ASSETS.items():
        if spec["group"] in groups:
            get_asset(name, spec)
    subprocess.run([sys.executable, "-m", "jarvis.voice_worker", "--check", *sorted(groups)], check=True)
    print("Ready. Start Jarvis, choose Voice and test your devices. Microphone and wake mode start off.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
