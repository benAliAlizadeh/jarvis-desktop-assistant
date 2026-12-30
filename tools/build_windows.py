"""Build an offline Windows x64 distribution from the verified project and pinned archives."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import struct
import subprocess
import tarfile
import tempfile
import urllib.request
import zipfile

from .update import ROOT, verify

SPEC = ROOT / "packaging/windows"
BUILD = ROOT / "build"
DIST = ROOT / "dist"
TOOLS = {"tools/" + name + ".py" for name in (
    "__init__", "setup_voice", "setup_vision", "downloads", "download_ollama", "check_ollama")}
HELPERS = {"Setup-Voice": "--setup-voice", "Setup-Vision": "--setup-vision",
           "Download-Ollama": "--download-ollama", "Check-Ollama": "--check-ollama"}
QT = {"__init__.py", "_config.py", "_git_pyside_version.py", "pyside6.abi3.dll",
      "plugins/platforms/qwindows.dll", "plugins/platforms/qoffscreen.dll",
      "plugins/styles/qmodernwindowsstyle.dll", "plugins/networkinformation/qnetworklistmanager.dll",
      "plugins/tls/qschannelbackend.dll", "plugins/tls/qcertonlybackend.dll"}
QT.update("plugins/imageformats/q" + fmt + ".dll" for fmt in ("jpeg", "ico", "gif", "webp"))
for component in ("Core", "Gui", "Widgets", "Network"):
    QT.update({"Qt" + component + ".pyd", "Qt6" + component + ".dll"})


def sha(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def archive(cache, name, info, offline):
    path = cache / name
    if not path.is_file():
        if offline:
            raise FileNotFoundError("Missing build input: " + name)
        print("Downloading", name, flush=True)
        cache.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=cache) as temp:
            partial = Path(temp) / name
            with urllib.request.urlopen(info["url"], timeout=90) as src, partial.open("xb") as out:
                shutil.copyfileobj(src, out)
            if sha(partial) != info["sha256"]:
                raise ValueError("Invalid download: " + name)
            partial.replace(path)
    if sha(path) != info["sha256"]:
        raise ValueError("Unexpected SHA-256 for " + name + ". Check the build cache.")
    return path


def member(name):
    path = PurePosixPath(name)
    if (path.is_absolute() or not path.parts or ".." in path.parts or path.as_posix() != name
            or any(ch in name for ch in '\\:$"\r\n')):
        raise ValueError("Unexpected archive path " + name)
    return path


def save(src, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    with src, dest.open("xb") as out:
        shutil.copyfileobj(src, out)


def runtime(directory, cache, offline):
    lock = json.loads((SPEC / "runtime.json").read_text(encoding="utf-8"))
    for name, info in lock.items():
        path = archive(cache, name, info, offline)
        print("Verified", name, flush=True)
        if name.endswith(".tar.gz"):
            with tarfile.open(path, "r:gz") as tar:
                for item in tar:
                    if not item.isfile():
                        continue
                    rel = member(item.name).relative_to("python")
                    if (rel.parts[0] in {"include", "libs", "Scripts", "tcl"}
                            or set(rel.parts) & {"site-packages", "test", "tests", "__pycache__",
                                                 "tkinter", "idlelib", "turtledemo"}
                            or rel.name.startswith(("_test", "_ctypes_test"))
                            or rel.name in {"_tkinter.pyd", "tcl86t.dll", "tk86t.dll"}
                            or rel.suffix == ".pyc"):
                        continue
                    save(tar.extractfile(item), directory / rel)
        else:
            with zipfile.ZipFile(path) as wheel:
                for item in wheel.infolist():
                    if item.is_dir():
                        continue
                    rel = member(item.filename)
                    if rel.parts[0] == "PySide6":
                        qt = rel.relative_to("PySide6").as_posix()
                        if qt not in QT and not qt.startswith(("msvcp140", "concrt140", "vcruntime140")):
                            continue
                    if "tests" not in rel.parts:
                        save(wheel.open(item), directory / "Lib/site-packages" / rel)
    for required in ("pythonw.exe", "python.exe", "python312.dll", "LICENSE.txt",
                     "Lib/venv/scripts/nt/python.exe", "DLLs/_sqlite3.pyd",
                     *["Lib/site-packages/PySide6/" + file for file in QT]):
        if not (directory / required).is_file():
            raise FileNotFoundError(required)


def destination(name):
    if name in TOOLS or name in {"main.py", "VERSION", "requirements-voice.txt", "requirements.txt"}:
        return "app/" + name
    if name.startswith("jarvis/") and name.endswith((".py", ".qss", ".json", ".html", ".js")):
        return "app/" + name
    if name == "packaging/windows/entry.py":
        return "app/entry.py"
    if (name.startswith(("docs/", "packaging/licenses/"))
            or name in {"CHANGELOG.md", "README.md", "README.fa.md", "Jarvis-Plan.html",
                        "SECURITY.md", "CONTRIBUTING.md", "LICENSE", "LICENSE.md", "LICENSE.txt"}):
        return name
    return None


def project(directory, names):
    for name in sorted(names):
        target = destination(name)
        if target:
            dest = directory / target
            dest.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(ROOT / name, dest)
    for name, flag in HELPERS.items():
        extra = ' %mode%' if name == "Download-Ollama" else ""
        cmd = ['@echo off', 'setlocal DisableDelayedExpansion', 'cd /d "%~dp0" || exit /b 1']
        if extra:
            cmd += ['set "mode="', 'if /i "%~1"=="--resume" set "mode=--resume"',
                    'if /i "%~1"=="--fresh" set "mode=--fresh"']
        cmd += [r'runtime\python.exe -I -B -X utf8 app\entry.py ' + flag + extra,
                'set "rc=%errorlevel%"', 'pause', 'exit /b %rc%']
        (directory / (name + ".bat")).write_text("\n".join(cmd) + "\n", encoding="ascii", newline="\r\n")


def x64(path):
    with path.open("rb") as file:
        if file.read(2) == b"MZ":
            file.seek(60)
            file.seek(struct.unpack("<I", file.read(4))[0])
            if file.read(6) == b"PE\0\0\x64\x86":
                return
    raise ValueError("Expected a Windows x64 executable: " + str(path))


def compile_launcher(work, folder, version):
    prefix = "" if os.name == "nt" else "x86_64-w64-mingw32-"
    shutil.copyfile(SPEC / "jarvis.ico", work / "jarvis.ico")
    rc = (SPEC / "launcher.rc").read_text(encoding="utf-8")
    rc = rc.replace("@VERSION@", version).replace("@COMMAS@", version.replace(".", ","))
    (work / "launcher.rc").write_text(rc, encoding="ascii")
    subprocess.run([prefix + "windres", "-i", "launcher.rc", "-O", "coff", "-o", "launcher.o"],
                   cwd=work, check=True)
    subprocess.run([prefix + "gcc", "-municode", "-mwindows", "-Os", "-s", "-Wall", "-Wextra",
                    "-Wl,--no-insert-timestamp", str(SPEC / "launcher.c"), "launcher.o", "-lshell32",
                    "-o", str(folder / "Jarvis.exe")], cwd=work, check=True)
    x64(folder / "Jarvis.exe")


def owned_files(files):
    dirs = set()
    for rel in files:
        path = member(rel)
        dirs.update(str(p) for p in path.parents if p.parts)
        yield 'Delete "$INSTDIR\\' + rel.replace("/", "\\") + '"'
        yield 'IfFileExists "$INSTDIR\\' + rel.replace("/", "\\") + '" 0 +2'
        yield 'StrCpy $9 1'
    for name in sorted(dirs, key=lambda s: (-s.count("/"), s)):
        yield 'RMDir "$INSTDIR\\' + name.replace("/", "\\") + '"'


def installer(work, folder, files, version):
    output = work / f"JarvisSetup-{version}-x64.exe"
    (work / "owned.nsh").write_text("\n".join(owned_files(files)) + "\n", encoding="utf-8-sig")
    shutil.copyfile(SPEC / "installer.nsi", work / "installer.nsi")
    nsis = shutil.which("makensis")
    if not nsis and os.name == "nt":
        nsis = str(Path(os.environ["ProgramFiles(x86)"]) / "NSIS/makensis.exe")
    if not nsis:
        raise FileNotFoundError("Install NSIS 3 with Unicode support")
    opt = "/" if os.name == "nt" else "-"
    subprocess.run([nsis, opt + "V2", opt + "INPUTCHARSET", "UTF8", opt + "DVERSION=" + version,
                    opt + "DPAYLOAD=" + folder.name, opt + "DOUTPUT=" + output.name, "installer.nsi"],
                   cwd=work, check=True)
    return output


def build(cache, offline=False):
    version, names = verify(ROOT)
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("Expected a numeric release version")
    BUILD.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BUILD) as tmp:
        work = Path(tmp)
        folder = work / f"Jarvis-{version}-win-x64"
        folder.mkdir()
        compile_launcher(work, folder, version)
        project(folder, names)
        runtime(folder / "runtime", cache, offline)
        x64(folder / "runtime/pythonw.exe")
        x64(folder / "runtime/python312.dll")
        files = sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())
        setup = installer(work, folder, files, version)
        portable = work / (folder.name + ".zip")
        with zipfile.ZipFile(portable, "w", zipfile.ZIP_DEFLATED, compresslevel=7) as z:
            for name in files:
                z.write(folder / name, folder.name + "/" + name)
        sums = work / f"Jarvis-{version}-SHA256SUMS.txt"
        sums.write_text("".join(f"{sha(f)}  {f.name}\n" for f in (setup, portable)), encoding="ascii", newline="\n")
        DIST.mkdir(exist_ok=True)
        for file in (portable, setup, sums):
            print(file.name, file.stat().st_size, "bytes")
            file.replace(DIST / file.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=BUILD / "cache")
    parser.add_argument("--offline", action="store_true", help="Require all four pinned archives in the cache.")
    args = parser.parse_args()
    build(args.cache.resolve(), args.offline)
