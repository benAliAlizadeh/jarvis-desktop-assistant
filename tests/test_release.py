import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from jarvis import ROOT
from jarvis import runtime
from tools import build_windows as build


class WindowsRelease(unittest.TestCase):
    def test_source_and_installed_paths_are_separate(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "Jarvis فارسی" / "app"
            root.mkdir(parents=True)
            with patch.object(runtime, "ROOT", root), patch.dict(os.environ, LOCALAPPDATA=d):
                self.assertEqual(runtime.worker_env("voice"), root / ".venv-voice")
                self.assertEqual(runtime.worker_env("vision"), root / ".venv-vision")
                (root / "entry.py").touch()
                self.assertFalse(runtime.bundled())
                exe = root.parent / "Jarvis.exe"
                exe.touch()
                self.assertEqual(runtime.sign_in_command(), f'"{exe}"')
                worker = runtime.worker_env("voice")
                self.assertTrue(worker.is_relative_to(Path(d) / "JarvisDesktop/workers"))
                self.assertEqual(worker.parent, runtime.worker_env("vision").parent)
                with patch.object(runtime, "ROOT", Path(d) / "other" / "app"), \
                        patch.object(runtime, "bundled", return_value=True):
                    self.assertNotEqual(worker, runtime.worker_env("voice"))
                with self.assertRaises(ValueError):
                    runtime.worker_env("../wrong")

    def test_source_sign_in(self):
        with tempfile.TemporaryDirectory() as d:
            python = Path(d) / "python.exe"
            with patch.object(runtime.sys, "executable", str(python)):
                with self.assertRaises(FileNotFoundError):
                    runtime.sign_in_command()
                exe = python.with_name("pythonw.exe")
                exe.touch()
                self.assertEqual(runtime.sign_in_command(),
                                 subprocess.list2cmdline([str(exe), str(ROOT / "main.py")]))

    def test_build_inputs_are_locked(self):
        lock = json.loads((build.SPEC / "runtime.json").read_text(encoding="utf-8"))
        self.assertEqual(len(lock), 4)
        for name, item in lock.items():
            self.assertEqual(name, build.member(name).name)
            self.assertRegex(item["sha256"], r"^[0-9a-f]{64}$")
            self.assertTrue(item["url"].startswith("https://"))
        for package in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines():
            name, version = package.split("==")
            prefix = name.lower().replace("-", "_") + "-" + version + "-"
            self.assertTrue(any(key.startswith(prefix) for key in lock))
        with tempfile.TemporaryDirectory() as d, patch.object(build.urllib.request, "urlopen") as get:
            path = Path(d) / "runtime"
            item = {"sha256": hashlib.sha256(b"expected").hexdigest()}
            with self.assertRaises(FileNotFoundError):
                build.archive(path.parent, path.name, item, True)
            path.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                build.archive(path.parent, path.name, item, False)
            path.write_bytes(b"expected")
            self.assertEqual(build.archive(path.parent, path.name, item, True), path)
            get.assert_not_called()

    def test_install_file_list_and_exclusions(self):
        for name in ("../root", "/etc/file", "C:drive", "a//b", "a\\b", "$TEMP", "x\nDelete", 'x"'):
            with self.assertRaises(ValueError, msg=name):
                list(build.owned_files([name]))
        lines = list(build.owned_files(["app/a.py", "app/lib/c.py"]))
        self.assertEqual(lines.count("StrCpy $9 1"), 2)
        self.assertEqual([line for line in lines if line.startswith(("Delete ", "RMDir "))], [r'Delete "$INSTDIR\app\a.py"', r'Delete "$INSTDIR\app\lib\c.py"',
                                 r'RMDir "$INSTDIR\app\lib"', r'RMDir "$INSTDIR\app"'])
        for name in (".env", ".git/config", "downloads/installer.exe", "plugins.sqlite3",
                     "tools/update.py", "tests/test_ui.py", ".venv-voice/pyvenv.cfg", "logs/debug.txt"):
            self.assertIsNone(build.destination(name))
        nsis = (build.SPEC / "installer.nsi").read_text(encoding="utf-8")
        self.assertIn("RequestExecutionLevel user", nsis)
        self.assertNotIn("rmdir /r", nsis.lower())
        self.assertNotIn(r"$LOCALAPPDATA\JarvisDesktop", nsis)

    def test_qt_module_coverage(self):
        for path in (ROOT / "jarvis").glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("PySide6."):
                    self.assertIn(node.module.split(".")[1] + ".pyd", build.QT)
        self.assertIn("plugins/platforms/qwindows.dll", build.QT)

    def test_bundled_entry_in_clean_layout(self):
        # Exercise the packaged sources using the test interpreter, including on non-Windows hosts.
        with tempfile.TemporaryDirectory(prefix="Jarvis package ") as d:
            dest = Path(d)
            names = json.loads((ROOT / "RELEASE.json").read_text(encoding="utf-8"))["files"]
            build.project(dest, names)
            (dest / "Jarvis.exe").touch()
            for name, flag in build.HELPERS.items():
                helper = (dest / (name + ".bat")).read_bytes()
                self.assertIn(flag.encode(), helper)
                self.assertNotIn(b"\n", helper.replace(b"\r\n", b""))
            for required in ("jarvis/theme.qss", "jarvis/voice_assets.json", "jarvis/bundles/clock.json",
                             "tools/setup_voice.py", "tools/setup_vision.py", "requirements-voice.txt"):
                self.assertTrue((dest / "app" / required).is_file())
            env = dict(os.environ, LOCALAPPDATA=str(dest / "profile"), QT_QPA_PLATFORM="offscreen")
            subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(dest / "app/entry.py"),
                            "--self-test"], env=env, cwd=dest, check=True, timeout=60)
            self.assertFalse((dest / "profile/JarvisDesktop/memory.sqlite3").exists())
