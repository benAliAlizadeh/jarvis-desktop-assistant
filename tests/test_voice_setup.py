"""Exercise Windows setup with a private PATH, no downloads and no audio hardware."""
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.name == "nt" and sys.version_info[:2] == (3, 12) and struct.calcsize("P") == 8,
                     "Requires Windows and Python 3.12 x64")
class VoiceSetup(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="Jarvis voice test ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.local = self.root / "Local AppData"
        self.env = dict(os.environ, PATH=str(Path(os.environ["SystemRoot"]) / "System32"),
                        LOCALAPPDATA=str(self.local), ProgramFiles=str(self.root / "Programs"))
        shutil.copyfile(ROOT / "Setup-Voice.bat", self.root / "Setup-Voice.bat")
        tools = self.root / "tools"
        tools.mkdir()
        (tools / "__init__.py").touch()
        (tools / "setup_voice.py").write_text(
            "import pathlib, sys\n"
            "assert pathlib.Path(sys.prefix).resolve() == pathlib.Path('.venv-voice').resolve()\n"
            "pathlib.Path('setup-ran').touch()\n", encoding="ascii")

    def run_setup(self):
        result = subprocess.run([os.environ["COMSPEC"], "/d", "/c", "Setup-Voice.bat"],
                                cwd=self.root, env=self.env, input=b"\r\n", stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, timeout=100)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertTrue((self.root / "setup-ran").exists(), result.stdout)
        return result.stdout

    def test_desktop_python_without_launcher(self):
        subprocess.run([sys.executable, "-m", "venv", "--without-pip", ".venv"],
                       cwd=self.root, check=True)
        desktop = self.root / ".venv" / "pyvenv.cfg"
        before = desktop.read_bytes()
        self.assertIn(b".venv\\Scripts\\python.exe", self.run_setup())
        self.assertEqual(desktop.read_bytes(), before)

    def test_existing_voice_environment_is_reused(self):
        subprocess.run([sys.executable, "-m", "venv", "--without-pip", ".venv-voice"],
                       cwd=self.root, check=True)
        self.assertNotIn(b"Creating the separate voice environment", self.run_setup())
        self.assertFalse((self.root / ".venv").exists())
