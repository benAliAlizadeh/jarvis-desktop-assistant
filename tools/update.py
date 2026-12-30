"""Apply a trusted Git patch to a temporary release copy, then install validated files."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path, PureWindowsPath

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "RELEASE.json"


def checked_path(root, name):
    p = PureWindowsPath(name)
    if (not name or p.drive or p.root or ".." in p.parts or "\\" in name or ":" in name
            or p.as_posix() != name or p.parts[0].lower() in (".git", ".venv", "__pycache__")):
        raise ValueError(f"Invalid release path: {name}")
    path = root / name
    if not path.resolve().is_relative_to(root.resolve()) or path.is_symlink():
        raise ValueError(f"Invalid link: {name}")
    return path


def normalized(name, data):
    if name.endswith((".py", ".bat", ".txt", ".md", ".html", ".js", ".qss", ".json", ".yml", ".yaml")) or name in (
            "VERSION", ".gitignore", ".gitattributes"):
        return data.replace(b"\r\n", b"\n")
    return data


def digest(root, name):
    return hashlib.sha256(normalized(name, checked_path(root, name).read_bytes())).hexdigest()


def manifest(root, names):
    return {"version": (root / "VERSION").read_text(encoding="ascii").strip(),
            "files": {name: digest(root, name) for name in sorted(names) if name != MANIFEST}}


def verify(root):
    record = json.loads((root / MANIFEST).read_text(encoding="utf-8"))
    if "VERSION" not in record["files"] or record != manifest(root, record["files"]):
        raise ValueError("Release mismatch or local edits detected. No changes installed.")
    return record["version"], set(record["files"]) | {MANIFEST}


def write_manifest(root, names):
    data = json.dumps(manifest(root, names), indent=2, sort_keys=True, ensure_ascii=False)
    (root / MANIFEST).write_text(data + "\n", encoding="utf-8", newline="\n")


def tracked_files(root):
    """Use the project's rules, independent of the developer's global excludes."""
    def names(*args):
        result = subprocess.check_output(["git", "ls-files", "-z", *args, "--", "."], cwd=root)
        return set(result.decode("utf-8").split("\0")) - {""}

    ignored = names("--cached", "--ignored", "--exclude-per-directory=.gitignore")
    if ignored:
        raise ValueError("Tracked local files match .gitignore. Review: " + ", ".join(sorted(ignored)))
    return names("--cached")


def check_commit(root):
    """Compare the staged project with the verified release without modifying Git."""
    version, expected = verify(root)
    tracked = tracked_files(root)
    if tracked != expected:
        raise ValueError("Staged file list differs from RELEASE.json. Review: " +
                         ", ".join(sorted(tracked ^ expected)))
    changed = subprocess.run(["git", "diff", "--no-ext-diff", "--quiet", "--", "."], cwd=root)
    if changed.returncode:
        raise ValueError("The index differs from the verified project. Review git status and git diff.")
    return version


def update(root, patch, backup_dir, *, reverse=False):
    git = shutil.which("git")
    if not git:
        raise RuntimeError("Install Git for Windows (git-scm.com) before applying patches.")
    before, old = verify(root)
    match = re.fullmatch(r"Jarvis-([0-9]+\.[0-9]+\.[0-9]+)-to-([0-9]+\.[0-9]+\.[0-9]+)\.patch",
                         patch.name, re.I)
    origin, target = (2, 1) if reverse else (1, 2)
    if not match or match[origin] != before or match[target] == before:
        expected = f"X.Y.Z-to-{before}" if reverse else f"{before}-to-X.Y.Z"
        raise ValueError(f"Expected Jarvis-{expected}.patch. Check the installed version.")
    if reverse and tuple(map(int, match[target].split("."))) >= tuple(map(int, before.split("."))):
        raise ValueError("Rollback must target an earlier version.")
    with tempfile.TemporaryDirectory(prefix="jarvis-update-") as temp:
        stage = Path(temp).resolve()
        for name in old:
            path = stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(normalized(name, (root / name).read_bytes()))
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env["GIT_CEILING_DIRECTORIES"] = str(stage.parent)
        direction = ["--reverse"] if reverse else []
        for flags in (["--check"], []):
            subprocess.run([git, "-c", "core.autocrlf=false", "apply", "--whitespace=nowarn",
                            *direction, *flags, str(patch.resolve())], cwd=stage, env=env, check=True)
        after, new = verify(stage)
        if after != match[target] or new != {p.relative_to(stage).as_posix()
                                       for p in stage.rglob("*") if p.is_file()}:
            raise ValueError("Patched release does not match the target manifest.")
        for name in new:
            dest = checked_path(root, name)
            if name not in old and dest.exists():
                raise ValueError(f"New file would replace a local file: {name}")
        if verify(root) != (before, old):
            raise RuntimeError("Source changed during update.")
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup = backup_dir / f"Jarvis-{before}-{datetime.now():%Y%m%d-%H%M%S-%f}.zip"
        with zipfile.ZipFile(backup, "x", zipfile.ZIP_DEFLATED) as archive:
            for name in sorted(old):
                archive.write(root / name, name)
        print("Source backup:", backup)
        changed = []
        try:
            for name in sorted(old | new, key=lambda n: n == MANIFEST):
                dest = root / name
                if name in old & new and digest(stage, name) == digest(root, name):
                    continue
                if name not in new:
                    dest.unlink()
                else:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    data = (stage / name).read_bytes()
                    if name.endswith(".bat"):
                        data = normalized(name, data).replace(b"\n", b"\r\n")
                    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as f:
                        f.write(data)
                    try:
                        os.replace(f.name, dest)
                    finally:
                        Path(f.name).unlink(missing_ok=True)
                changed.append(name)
            verify(root)
        except BaseException:
            with zipfile.ZipFile(backup) as archive:
                for name in reversed(changed):
                    if name in old:
                        archive.extract(name, root)
                    else:
                        (root / name).unlink(missing_ok=True)
            raise
        status = "Rolled back" if reverse else "Updated"
        print(f"{status} {before} -> {after}. Run Start.bat.")


def main():
    if sys.argv[1:] == ["--verify"]:
        print("Verified:", verify(ROOT)[0])
        return
    if sys.argv[1:] == ["--check-commit"]:
        print("Staged project matches release", check_commit(ROOT))
        return
    if sys.argv[1:] == ["--release"]:
        write_manifest(ROOT, tracked_files(ROOT))
        return
    reverse = sys.argv[1:2] == ["--rollback"]
    if reverse and (len(sys.argv) != 3 or not sys.argv[2]):
        raise ValueError("Close Jarvis and specify --rollback followed by the original trusted patch.")
    filename = sys.argv[2] if reverse else sys.argv[1] if len(sys.argv) > 1 else ""
    if not filename:
        from PySide6.QtWidgets import QApplication, QFileDialog
        app = QApplication([])
        filename = QFileDialog.getOpenFileName(None, "Choose a trusted patch", "", "Patches (*.patch)")[0]
    if filename:
        backups = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "JarvisDesktop" / "backups"
        update(ROOT, Path(filename), backups, reverse=reverse)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("Update failed:", error)
        sys.exit(1)
