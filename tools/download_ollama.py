"""Optional Windows installer recovery. Never write to the original temporary file."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from jarvis.memory import data_dir
from .downloads import download, length, network, response, TransferError, valid

# Pin a single official Windows release. Ranges must never cross release versions.
# https://api.github.com/repos/ollama/ollama/releases/tags/v0.40.25
VERSION = "0.40.25"
NAME = "OllamaSetup.exe"
SPEC = {"bytes": 2108669680, "sha256": "60604424688d1f4faf091db6fc83b7c995124f2f5880ef49385108cd8fad2489"}
SOURCES = [f"https://github.com/ollama/ollama/releases/download/v{VERSION}/{NAME}",
           f"https://ollama.com/download/{NAME}?version={VERSION}"]


def matches_tail(source, spec, urls):
    """Reject other builds before copying. Full SHA-256 is still required afterwards."""
    size = length(source)
    if not 0 < size <= spec["bytes"]:
        return False
    if size == spec["bytes"]:
        return valid(source, spec)
    start = max(0, size - 65536)
    with source.open("rb") as file:
        file.seek(start)
        tail = file.read(size - start)
    for attempt in range(4):
        try:
            with response(urls[attempt % len(urls)], start, size - 1, spec["bytes"]) as (stream, amount):
                block = network(lambda: stream.read(len(tail)))
                if len(block) != len(tail) or amount < len(tail):
                    raise TransferError("Incomplete compatibility check")
                return block == tail
        except TransferError as exc:
            if attempt == 3:
                raise OSError("Could not compare the interrupted file. Original preserved. Retry later.") from exc
            time.sleep(2 ** attempt)


def recover(original, dest, spec, urls, fresh=False, *, resume_only=False):
    if resume_only:
        # Never import the old temporary installer or ask to start over in this mode.
        return download(dest, spec, urls, NAME, resume_only=True)
    dest.parent.mkdir(parents=True, exist_ok=True)
    partial = dest.with_name(dest.name + ".part")
    if valid(dest, spec):
        return
    if not length(partial):
        if not fresh and original.is_file() and not original.is_symlink() and length(original):
            print(f"Checking {original} ({length(original):,} bytes)...")
            if matches_tail(original, spec, urls):
                print("Matching sample. Copying the interrupted download to the Jarvis folder.")
                # A cancelled copy must never be treated as a completed import.
                temp = partial.with_suffix(".copying")
                shutil.copyfile(original, temp)
                temp.replace(partial)
            else:
                print("The saved file does not match this release. It will be left alone.")
        if not length(partial):
            answer = input(f"Start a new download of {spec['bytes']/1e9:.2f} GB? [y/N] ")
            if answer.strip().lower() != "y":
                raise RuntimeError("Cancelled. Original file unchanged.")
    download(dest, spec, urls, NAME)


def check_publisher(path):
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    script = r"""
$ErrorActionPreference = 'Stop'
$sig = Get-AuthenticodeSignature -LiteralPath $env:JARVIS_OLLAMA_FILE
if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch '(^|,\s*)O=Ollama Inc\.(,|$)') {
    exit 1
}
exit 0
"""
    outcome = subprocess.run([str(powershell), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", script],
                             env=dict(os.environ, JARVIS_OLLAMA_FILE=str(path)), timeout=90)
    if outcome.returncode:
        raise RuntimeError("Windows could not verify the Ollama Inc. signature. Do not run the file.")


def main():
    if os.name != "nt":
        raise RuntimeError("Use Download-Ollama.bat on Windows.")
    root = data_dir() / "downloads" / ("ollama-" + VERSION)
    dest = root / NAME
    print(f"Ollama {VERSION} for Windows. Close other Ollama downloads before continuing.")
    if not valid(dest, SPEC):
        staged = root / "staging" / NAME
        resume_only = "--resume" in sys.argv[1:]
        original = None if resume_only else Path(os.environ["TEMP"]) / NAME
        recover(original, staged, SPEC, SOURCES, fresh="--fresh" in sys.argv[1:], resume_only=resume_only)
        check_publisher(staged)
        staged.replace(dest)
    else:
        check_publisher(dest)
    print("SHA-256 and Windows publisher verified.")
    print("Open this installer to install Ollama:", dest)
    os.startfile(str(root))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("Paused. Re-run Download-Ollama.bat to resume.")
    except (OSError, RuntimeError, subprocess.SubprocessError, KeyError) as exc:
        sys.exit(f"Download stopped. {exc} See docs/OLLAMA.md.")
