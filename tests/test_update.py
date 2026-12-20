import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from tools.update import check_commit, tracked_files, update, verify, write_manifest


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

    def test_commit_check_matches_index_and_preserves_local_files(self):
        root = self.dev
        shutil.copyfile(Path(__file__).resolve().parents[1] / ".gitignore", root / ".gitignore")
        names = ["VERSION", "a.bat", "new.py", ".gitignore"]
        write_manifest(root, names)
        for local in (".env", "backup.sqlite3", "voice-models/audio.bin", ".venv-voice/pyvenv.cfg",
                      "recordings/sample.wav", "transcripts/test.txt", "test.patch", "token.json"):
            path = root / local
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b"local")
        self.git("add", "--all")
        self.assertEqual(tracked_files(root), set(names) | {"RELEASE.json"})
        self.assertEqual(check_commit(root), "0.2.0")
        self.assertEqual((root / ".env").read_bytes(), b"local")
        self.git("add", "-f", ".env")
        with self.assertRaisesRegex(ValueError, "gitignore"):
            check_commit(root)
        self.assertIn(b".env", self.git("ls-files"))

    def test_commit_check_finds_extra_files_and_older_staged_content(self):
        self.git("add", "--all")
        self.assertEqual(check_commit(self.dev), "0.2.0")
        path = self.dev / "new.py"
        original = path.read_bytes()
        path.write_bytes(b"# temporary local edit\n")
        self.git("add", "new.py")
        path.write_bytes(original)
        with self.assertRaisesRegex(ValueError, "index differs"):
            check_commit(self.dev)
        (self.dev / "scratch.txt").write_bytes(b"local")
        self.git("add", "--all")
        with self.assertRaisesRegex(ValueError, "scratch.txt"):
            check_commit(self.dev)
