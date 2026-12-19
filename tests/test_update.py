import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from tools.update import update, verify, write_manifest


@unittest.skipUnless(shutil.which("git"), "requires Git for integration testing")
class Update(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        self.src = base / "src"
        self.dev = base / "development"
        self.backup = base / "backups"
        self.patch = base / "Jarvis-0.1.0-to-0.2.0.patch"
        self.dev.mkdir()
        self.git("init", "-q")
        self.git("config", "core.autocrlf", "false")
        for name, value in [("VERSION", "0.1.0"), ("a.py", "# سلام"), ("a.bat", "echo old")]:
            (self.dev / name).write_text(value + "\n", encoding="utf-8", newline="\n")
        write_manifest(self.dev, ["VERSION", "a.py", "a.bat"])
        self.git("add", ".")
        shutil.copytree(self.dev, self.src, ignore=shutil.ignore_patterns(".git"))
        (self.src / "a.bat").write_bytes(b"echo old\r\n")
        (self.src / "personal.txt").write_bytes(b"preserve")
        (self.dev / "VERSION").write_bytes(b"0.2.0\n")
        (self.dev / "a.py").unlink()
        (self.dev / "a.bat").write_bytes(b"echo new\n")
        (self.dev / "new.py").write_bytes(b"# added\n")
        write_manifest(self.dev, ["VERSION", "a.bat", "new.py"])
        self.git("add", "-N", "new.py")
        self.patch.write_bytes(self.git("diff", "--binary", "--no-renames"))

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.dev)

    def test_upgrade_and_reapply(self):
        update(self.src, self.patch, self.backup)
        self.assertEqual(verify(self.src)[0], "0.2.0")
        self.assertEqual((self.src/"personal.txt").read_bytes(), b"preserve")
        self.assertEqual((self.src/"a.bat").read_bytes(), b"echo new\r\n")
        self.assertFalse((self.src/"a.py").exists())
        with zipfile.ZipFile(next(self.backup.glob("*.zip"))) as archive:
            self.assertEqual(archive.read("VERSION"), b"0.1.0\n")
        with self.assertRaises(ValueError):
            update(self.src, self.patch, self.backup)

    def test_refuse_local_edits(self):
        (self.src/"a.py").write_bytes(b"# custom\n")
        with self.assertRaises(ValueError):
            update(self.src, self.patch, self.backup)
        self.assertEqual((self.src/"a.py").read_bytes(), b"# custom\n")

    def test_refuse_malformed_target(self):
        self.patch.write_bytes(self.patch.read_bytes().replace(b"+echo new", b"+echo changed"))
        with self.assertRaises(ValueError):
            update(self.src, self.patch, self.backup)
        self.assertEqual(verify(self.src)[0], "0.1.0")
