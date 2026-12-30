import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from urllib.error import HTTPError
from urllib.request import urlopen
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

from jarvis.memory import Memory
from jarvis.ui import Window
from jarvis.live_desk import camera_request
from jarvis.windows import chrome_path


class CityCameras(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_user_commands_update_the_open_desk(self):
        db = Memory(":memory:")
        self.addCleanup(db.close)
        w = Window(db, scan=False)
        self.addCleanup(w.close)
        self.addCleanup(w.close_live_desk)
        with patch("jarvis.windows.open_url") as opened:
            w.entry.setText("open live camera in Istanbul")
            w.submit()
            desk = w.live_desk
            opened.assert_called_once_with(desk.url, "chrome")
            with urlopen(desk.url, timeout=2) as response:
                self.assertIn(b"youtube.com/embed/", response.read())
            with urlopen(desk.url + "land", timeout=2) as response:
                land = json.load(response)
                self.assertIn(-99, land["38"])
            with urlopen(desk.url + "city_globe.js", timeout=2) as response:
                self.assertEqual(response.headers.get_content_type(), "text/javascript")
            def state():
                with urlopen(desk.url + "state/test", timeout=2) as response:
                    return json.load(response)["requested"]
            self.assertIn("istanbul", state())
            decision = w.assess_voice("دوربین زنده توکیو رو باز کن")
            self.assertEqual(decision.route, "allowed")
            w.run_spoken(decision, "chrome")
            self.assertEqual(set(state()), {"istanbul", "tokyo"})
            self.assertEqual(opened.call_count, 1)
            for phrase in ("دوربین‌های زنده هلسینکی و توکیو رو باز کن", "open live cameras in Helsinki and Tokyo"):
                decision = w.assess_voice(phrase)
                self.assertEqual((decision.route, decision.action.target), ("allowed", "helsinki,tokyo"))
            w.run_spoken(decision, "chrome")
            self.assertEqual(set(state()), {"istanbul", "tokyo", "helsinki"})
            self.assertEqual(w.assess_voice("open live cameras in Tokyo and shut down").route, "repeat")
            with self.assertRaises(HTTPError) as denied:
                urlopen(desk.url + "other", timeout=2)
            self.assertEqual(denied.exception.code, 404)
            w.entry.setText("close live cameras")
            w.submit()
            self.assertIsNone(w.live_desk)

    def test_only_named_camera_requests_open_a_feed(self):
        self.assertEqual(camera_request("open world desk"), "desk")
        self.assertEqual(camera_request("لایو کراکوف رو باز کن"), "krakow")
        for text in ("open tokyo webcam", "show live camera in tokyo", "لایو توکیو رو پخش کن"):
            self.assertEqual(camera_request(text), "tokyo")
        for text in ("open tokyo", "show webcam", "never open tokyo webcam", "open https://example.org"):
            self.assertFalse(camera_request(text))

    def test_world_desk_starts_with_the_operator_player(self):
        from jarvis.live_desk import LiveDesk
        desk = LiveDesk("fa")
        self.addCleanup(desk.close)
        desk.show("desk", lambda url: None)
        with urlopen(desk.url + "state/viewer", timeout=2) as response:
            state = json.load(response)
        self.assertEqual(set(state["requested"]), {"krakow"})
        self.assertEqual(state["places"]["krakow"][3], "https://horncam.mkilinski.dev/")
        self.assertEqual(state["places"]["krakow"][6], "Europe/Warsaw")

    def test_blocked_player_switches_automatically_and_close_cancels_it(self):
        chrome = chrome_path()
        if not chrome:
            self.skipTest("Desktop Chrome is required for the player test")
        from jarvis.live_desk import CAMERAS, TIMELAPSES
        state = dict(language="fa", places=CAMERAS, timelapses=TIMELAPSES, requested={"helsinki": 1})
        page = Path(__file__).resolve().parents[1] / "jarvis" / "live_desk.html"
        # Block all remote resources. The real desk must recover from the SDK load error.
        policy = """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'">"""
        fixture = f"<script>window.fetch = async () => ({{ok: true, json: async () => ({json.dumps(state)})}});</script>"
        check = """<script>
          const checkBackup = setInterval(() => {
            const card = document.getElementById('helsinki');
            const frame = card?.querySelector('iframe');
            if (!frame || !frame.src.includes('webcams.windy.com')) return;
            clearInterval(checkBackup);
            const url = new URL(frame.src);
            const city = [...document.querySelectorAll('nav button')].find(b => b.textContent.includes('هلسینکی'));
            city.click();
            if (url.searchParams.get('autoplay') !== 'true' || frame !== card.querySelector('iframe') || !card.isConnected) return;
            card.querySelector('.source button').click();
            setTimeout(() => {
              if (!document.querySelector('article, iframe') && city.getAttribute('aria-pressed') === 'false') {
                document.body.dataset.testResult = 'passed';
              }
            }, 1000);
          }, 50);
        </script>"""
        html = page.read_text(encoding="utf-8").replace('<meta charset="utf-8">', '<meta charset="utf-8">' + policy)
        html = html.replace('<script src="city_globe.js"></script>', fixture).replace("</html>", check + "</html>")
        with tempfile.TemporaryDirectory(prefix="jarvis-camera-test-", ignore_cleanup_errors=True) as temp:
            root = Path(temp)
            entry = root / "index.html"
            entry.write_text(html, encoding="utf-8")
            result = subprocess.run([str(chrome), "--headless=new", "--disable-extensions", "--disable-background-networking",
                                     "--no-first-run", "--user-data-dir=" + str(root / "browser"), "--dump-dom",
                                     "--virtual-time-budget=15000", entry.as_uri()],
                                    capture_output=True, timeout=40, check=True)
        self.assertIn(b'data-test-result="passed"', result.stdout)

    def test_only_the_isolated_movement_window_can_request_video(self):
        from jarvis.live_desk import LiveDesk
        desk = LiveDesk("en")
        self.addCleanup(desk.close)
        controller = desk.url.replace("127.0.0.1", "localhost")
        with urlopen(desk.url, timeout=2) as response:
            self.assertIn("camera=()", response.headers["Permissions-Policy"])
        with urlopen(controller + "movement", timeout=2) as response:
            self.assertEqual(response.headers["Permissions-Policy"], "microphone=(), camera=(self)")
            self.assertIn("default-src 'none'", response.headers["Content-Security-Policy"])
            self.assertIn("frame-ancestors 'none'", response.headers["Content-Security-Policy"])
        for url in (desk.url + "movement", controller + "state/test", controller):
            with self.assertRaises(HTTPError) as denied:
                urlopen(url, timeout=2)
            self.assertEqual(denied.exception.code, 404)
