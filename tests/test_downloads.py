"""Offline recovery tests using tiny in-memory responses and a temporary profile."""
import hashlib
import http.client
import io
import os
from pathlib import Path
import ssl
import subprocess
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stdout
from unittest.mock import patch

from tools import download_ollama as installer
from tools import downloads as dl
from tools import setup_voice as voice


def reply(data, interval=None):
    body = io.BytesIO(data)
    body.status = 206 if interval else 200
    body.headers = {"Content-Range": "bytes " + interval} if interval else {}
    return body


class Recovery(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="Jarvis downloads ")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.dest = self.root / "installer.exe"
        self.part = self.root / "installer.exe.part"
        self.old = self.root / "OllamaSetup.exe"
        self.urls = ["https://example.invalid/pinned", "https://example.invalid/alternate"]
        self.spec = {"sha256": hashlib.sha256(b"abcde").hexdigest(), "bytes": 5}
        self.enterContext(redirect_stdout(io.StringIO()))
        self.sleep = self.enterContext(patch("tools.downloads.time.sleep"))
        self.get = self.enterContext(patch("urllib.request.urlopen"))

    def download(self):
        dl.download(self.dest, self.spec, self.urls, "test")

    def resume(self):
        installer.recover(self.old, self.dest, self.spec, self.urls, resume_only=True)

    def test_resume_only_survives_timeout_and_repeated_ssl_eof(self):
        self.old.write_bytes(b"abcde")
        self.part.write_bytes(b"ab")
        eof = urllib.error.URLError(ssl.SSLEOFError("unexpected EOF"))
        self.get.side_effect = [TimeoutError()] + [eof] * 7 + [reply(b"cde", "2-4/5")]
        self.resume()
        requests = [call.args[0] for call in self.get.call_args_list]
        self.assertEqual([req.get_header("Range") for req in requests], ["bytes=2-"] * 9)
        self.assertEqual([req.full_url for req in requests], (self.urls * 5)[:9])
        self.assertEqual([call.args[0] for call in self.sleep.call_args_list], [1, 2, 4, 8, 16, 32, 60, 60])
        self.assertTrue(dl.valid(self.dest, self.spec))
        self.assertEqual(self.old.read_bytes(), b"abcde")

    def test_resume_only_never_starts_over_or_imports_temp(self):
        self.old.write_bytes(b"abcde")
        with patch("builtins.input", side_effect=AssertionError("Unexpected prompt")):
            for data in (None, b"", b"abcdef"):
                if data is not None:
                    self.part.write_bytes(data)
                with self.assertRaisesRegex(RuntimeError, "No usable download"):
                    self.resume()
                if data is not None:
                    self.assertEqual(self.part.read_bytes(), data)
        self.assertFalse(self.dest.exists())
        self.get.assert_not_called()

    def test_resume_only_has_a_limit_and_resets_after_progress(self):
        self.part.write_bytes(b"a")
        self.get.side_effect = [TimeoutError(), TimeoutError(), reply(b"bc", "1-4/5"),
                                ConnectionResetError(), TimeoutError()]
        with patch.object(dl, "RESUME_LIMIT", 3), self.assertRaisesRegex(OSError, "Retry limit"):
            self.resume()
        self.assertEqual(self.part.read_bytes(), b"abc")
        self.assertEqual([c.args[0] for c in self.sleep.call_args_list], [1, 2, 1, 2])
        self.assertEqual(self.get.call_args.args[0].get_header("Range"), "bytes=3-")

    def test_resume_only_does_not_extend_invalid_ranges_or_tls_failures(self):
        self.part.write_bytes(b"ab")
        self.get.side_effect = [reply(b"abcde") for _ in range(dl.RETRIES)]
        with self.assertRaisesRegex(OSError, "Retry limit"):
            self.resume()
        self.assertEqual(self.get.call_count, dl.RETRIES)
        self.get.side_effect = ssl.SSLCertVerificationError()
        with self.assertRaisesRegex(RuntimeError, "certificate"):
            self.resume()
        self.assertEqual(self.get.call_count, dl.RETRIES + 1)
        self.assertEqual(self.part.read_bytes(), b"ab")
        self.assertFalse(self.dest.exists())

    def test_resume_only_ctrl_c_and_offline_completion(self):
        self.part.write_bytes(b"abc")
        self.get.side_effect = TimeoutError()
        self.sleep.side_effect = KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            self.resume()
        self.assertEqual(self.part.read_bytes(), b"abc")
        self.part.write_bytes(b"abcde")
        self.get.reset_mock()
        self.resume()
        self.resume()
        self.get.assert_not_called()
        self.assertTrue(dl.valid(self.dest, self.spec))

    def test_disconnects_then_resume_from_written_bytes(self):
        self.get.side_effect = [reply(b"ab"), TimeoutError(), ssl.SSLEOFError("unexpected EOF"),
                                http.client.IncompleteRead(b""), reply(b"cde", "2-4/5")]
        self.download()
        self.assertEqual(self.dest.read_bytes(), b"abcde")
        requests = [call.args[0] for call in self.get.call_args_list]
        self.assertEqual([r.get_header("Range") for r in requests], [None] + ["bytes=2-"]*4)
        self.assertEqual(requests[1].full_url, self.urls[1])
        self.assertFalse(self.part.exists())

    def test_bounded_windows(self):
        self.get.side_effect = [reply(b"ab", "0-1/5"), reply(b"cd", "2-3/5"), reply(b"e", "4-4/5")]
        with patch.object(dl, "WINDOW", 2):
            self.download()
        self.assertEqual([call.args[0].get_header("Range") for call in self.get.call_args_list],
                         ["bytes=0-1", "bytes=2-3", "bytes=4-"])
        self.assertTrue(dl.valid(self.dest, self.spec))

    def test_invalid_range_or_ignored_resume_preserves_progress(self):
        self.part.write_bytes(b"ab")
        self.get.side_effect = [reply(b"abcde"), reply(b"xxx", "0-2/5"), reply(b"xx", "2-3/7")]
        with patch.object(dl, "RETRIES", 3), self.assertRaises(OSError):
            self.download()
        self.assertEqual(self.part.read_bytes(), b"ab")
        self.assertFalse(self.dest.exists())

    def test_resume_after_process_exit_and_finish_offline(self):
        self.get.side_effect = [reply(b"abc"), TimeoutError()]
        with patch.object(dl, "RETRIES", 2), self.assertRaises(OSError):
            self.download()
        self.assertEqual(self.part.read_bytes(), b"abc")
        self.get.side_effect = [reply(b"de", "3-4/5")]
        self.download()
        self.assertEqual(self.get.call_args.args[0].get_header("Range"), "bytes=3-")
        self.dest.rename(self.part)
        self.get.reset_mock()
        self.download()
        self.get.assert_not_called()
        self.assertTrue(dl.valid(self.dest, self.spec))

    def test_bad_hash_keeps_existing_destination(self):
        self.dest.write_bytes(b"old")
        self.get.return_value = reply(b"abcdf")
        with self.assertRaisesRegex(OSError, "SHA-256"):
            self.download()
        self.assertEqual(self.dest.read_bytes(), b"old")
        self.assertFalse(self.part.exists())

    def test_certificate_failure_fails_closed(self):
        self.get.side_effect = ssl.SSLCertVerificationError()
        with self.assertRaisesRegex(RuntimeError, "certificate"):
            self.download()
        self.assertEqual(self.get.call_count, 1)
        self.assertFalse(self.dest.exists())

    def test_compatible_original_copied_and_resumed(self):
        self.old.write_bytes(b"abc")
        self.get.side_effect = [reply(b"abc", "0-2/5"), reply(b"de", "3-4/5")]
        installer.recover(self.old, self.dest, self.spec, self.urls)
        self.assertEqual(self.dest.read_bytes(), b"abcde")
        self.assertEqual(self.old.read_bytes(), b"abc")
        self.assertEqual(self.get.call_args.args[0].get_header("Range"), "bytes=3-")

    def test_unrelated_installer_no_restart_without_approval(self):
        self.old.write_bytes(b"xyz")
        self.get.return_value = reply(b"abc", "0-2/5")
        with patch("builtins.input", return_value=""), self.assertRaises(RuntimeError):
            installer.recover(self.old, self.dest, self.spec, self.urls)
        self.assertEqual(self.old.read_bytes(), b"xyz")
        self.assertFalse(self.dest.exists())
        self.assertEqual(self.get.call_count, 1)

    def test_use_jarvis_partial_before_older_temp_file(self):
        self.old.write_bytes(b"xy")
        self.part.write_bytes(b"abcd")
        self.get.return_value = reply(b"e", "4-4/5")
        installer.recover(self.old, self.dest, self.spec, self.urls)
        self.assertEqual(self.get.call_count, 1)
        self.assertEqual(self.dest.read_bytes(), b"abcde")
        self.assertEqual(self.old.read_bytes(), b"xy")

    def test_fully_downloaded_original_needs_no_network(self):
        self.old.write_bytes(b"abcde")
        installer.recover(self.old, self.dest, self.spec, self.urls)
        self.get.assert_not_called()
        self.assertEqual(self.dest.read_bytes(), self.old.read_bytes())

    def test_invalid_signature_refused(self):
        with patch.dict(os.environ, {"SystemRoot": str(self.root)}), patch("subprocess.run") as cmd:
            cmd.return_value.returncode = 1
            with self.assertRaisesRegex(RuntimeError, "signature"):
                installer.check_publisher(self.dest)
            self.assertIn("Get-AuthenticodeSignature", cmd.call_args.args[0][-1])
            self.assertEqual(cmd.call_args.kwargs["env"]["JARVIS_OLLAMA_FILE"], str(self.dest))

    @patch("tools.setup_voice.subprocess.run")
    @patch("tools.setup_voice.get_asset")
    def test_missing_english_does_not_block_persian(self, asset, run):
        def get(name, spec):
            if spec["group"] == "en":
                raise OSError("interrupted")
        asset.side_effect = get
        with self.assertRaisesRegex(RuntimeError, "unfinished"):
            voice.prepare_models({"en", "fa", "small", "wake"})
        groups = [c.args[1]["group"] for c in asset.call_args_list]
        self.assertEqual(list(dict.fromkeys(groups)), ["small", "fa", "wake", "en"])
        self.assertEqual(run.call_args.args[0][-3:], ["fa", "small", "wake"])

    @patch("tools.setup_voice.subprocess.run")
    @patch("tools.setup_voice.packages_present", return_value=True)
    def test_preinstalled_packages_skip_pip_install(self, present, run):
        run.return_value = subprocess.CompletedProcess([], 0)
        voice.prepare_packages(["-r", "file", "piper-tts==1.5.0"])
        self.assertIn("piper-tts==1.5.0", present.call_args.args[0])
        self.assertEqual(run.call_count, 1)
        self.assertEqual(run.call_args.args[0][-2:], ["pip", "check"])
