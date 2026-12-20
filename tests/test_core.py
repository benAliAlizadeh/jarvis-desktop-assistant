import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from jarvis import windows
from jarvis.commands import Action, Planner, check_shortcut, valid_url
from jarvis.memory import Memory


class Core(unittest.TestCase):
    def setUp(self):
        self.mem = Memory(":memory:")
        self.addCleanup(self.mem.close)
        self.router = Planner(self.mem)
        self.plan = self.router.plan

    def test_identity(self):
        self.assertEqual(self.mem.settings()["name"], "")
        self.assertEqual(self.mem.settings()["title"], "")
        self.assertIn("دوست من", self.plan("سلام").label)
        self.assertIn("تنظیمات", self.plan("اسمم چیه؟").label)
        self.mem.save(name="نام آزمایشی")
        self.assertIn("نام آزمایشی", self.plan("سلام").label)
        self.mem.save(title="دوست عزیز")
        self.assertIn("دوست عزیز", self.plan("سلام").label)
        self.assertIn("نام آزمایشی", self.plan("اسم من چیه؟").label)
        self.assertIn("نام آزمایشی", self.plan("What is my name?").label)

    def test_persistence(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"db"
            db = Memory(path)
            db.save(title="دوست عزیز")
            db.put("خانه", "web", "https://example.org/")
            db.close()
            db = Memory(path)
            self.assertEqual(db.settings()["title"], "دوست عزیز")
            self.assertEqual(Planner(db).plan("خانه").target, "https://example.org/")
            db.delete("خانه")
            self.assertFalse(db.shortcuts())
            db.close()

    def test_mixed_open(self):
        self.router.apps["google chrome"] = Action("exe", "Google Chrome", "chrome.exe")
        for phrase in ("جارویس، کروم رو باز کن", "کروم رو باز می‌کنی؟", "كروم رو بيار", "Open Chrome",
                       "لطفاً مرورگر رو اجرا کن", "jarvis chrome ro baz kon", "برو تو کروم"):
            with self.subTest(phrase=phrase):
                self.assertEqual(self.plan(phrase).target, "chrome.exe")

    def test_chatgpt_only_opens(self):
        for text in ("چت جی پی تی رو باز کن", "ChatGPT", "چت‌جی‌پی‌تی رو بیار"):
            self.assertEqual(self.plan(text), Action("web", "ChatGPT", "https://chatgpt.com/"))
        self.router.apps["chatgpt"] = Action("store", "ChatGPT", "X!App")
        self.assertEqual(self.plan("چت جی پی تی").kind, "store")

    def test_youtube_priority(self):
        self.assertEqual(self.plan("یوتیوب رو باز کن").target, "https://www.youtube.com/")
        self.router.apps["youtube"] = Action("link", "YouTube", "a.lnk")
        self.assertEqual(self.plan("یو تیوب").kind, "link")
        self.mem.put("یوتیوب", "web", "https://example.org/")
        self.assertEqual(self.plan("یوتیوب رو باز کن").target, "https://example.org/")

    def test_destination_queries(self):
        for phrase in ["تو یوتیوب آموزش پایتون پیدا کن", "آموزش پایتون رو توی یوتیوب سرچ کن",
                       "توی یوتیوب سرچ کن آموزش پایتون", "search YouTube for آموزش پایتون"]:
            u = urlsplit(self.plan(phrase).target)
            self.assertEqual(u.hostname, "www.youtube.com")
            self.assertEqual(parse_qs(u.query), {"search_query": ["آموزش پایتون"]})

    def test_google_and_encoding(self):
        self.mem.save(engine="duck")
        self.assertEqual(urlsplit(self.plan("تست سرچ کن").target).hostname, "duckduckgo.com")
        u = urlsplit(self.plan("داخل گوگل C++ & Git رو جست‌وجو کن").target)
        self.assertEqual(u.hostname, "www.google.com")
        self.assertEqual(parse_qs(u.query), {"q": ["C++ & Git"]})

    def test_teach_and_repeat(self):
        act = self.plan("از این به بعد هر وقت گفتم موزیک، اسپاتیفای رو باز کن")
        self.assertEqual(act, Action("teach", "موزیک", "اسپاتیفای"))
        self.assertEqual(self.mem.shortcuts(), {})
        self.mem.put(*check_shortcut(act.label, "alias", act.target))
        self.router.last = self.plan("موزیک")
        self.assertEqual(self.plan("همون برنامه قبلی رو باز کن").target, "https://open.spotify.com/")

    def test_alias_loop(self):
        self.mem.put("a", "alias", "b")
        self.mem.put("b", "alias", "a")
        self.assertEqual(self.plan("a").kind, "info")

    def test_no_automatic_unknown_launch(self):
        self.assertEqual(self.plan("یوتیوبب").kind, "suggest")
        self.assertEqual(self.plan("برنامه ناشناخته رو بیار").kind, "unknown")
        self.assertEqual(self.plan("cmd /c echo test").kind, "unknown")
        self.assertEqual(self.plan("file:///C:/x.exe").kind, "info")

    def test_url_preserves_case(self):
        self.assertEqual(self.plan("open Example.org/Aa?x=Test").target, "https://Example.org/Aa?x=Test")

    def test_bad_targets(self):
        for value in ["javascript:alert(1)", "file:///C:/file", "data:text/html,Hi", "https://user@example.com",
                      "https://a:bad", "https://", "https://ex ample.org", "https://ex.org\\test"]:
            self.assertFalse(valid_url(value))
        for value in [r"\\host\x\a.exe", "dir/a.exe", r"C:\a.bat", r"C:\a.exe /c"]:
            with self.assertRaises(ValueError):
                check_shortcut("a", "exe", value)

    def test_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            for f in ["Foo.lnk", "Uninstall.lnk", "a.txt"]:
                (Path(d)/f).touch()
            self.assertEqual(list(windows.shortcuts_in([Path(d)])), ["foo"])

    def test_browser_boundaries(self):
        url = "https://chatgpt.com/"
        with patch.object(windows, "chrome_path", return_value="chrome.exe"), \
             patch.object(windows.subprocess, "Popen") as proc, \
             patch.object(windows.os, "startfile", create=True) as start:
            windows.open_url(url, "chrome")
            proc.assert_called_once_with(["chrome.exe", "--new-tab", url])
            windows.open_url(url, "system")
            start.assert_called_once_with(url)
            with self.assertRaises(ValueError):
                windows.open_url("file:///C:/test", "chrome")

    def test_store_app_inventory(self):
        with patch.object(windows.subprocess, "run") as run:
            run.return_value.stdout = b'[{"Name":"ChatGPT","AppID":"X!App"},{"Name":"Bad","AppID":"a /b!"}]'
            self.assertEqual(list(windows.packaged_apps()), [Action("store", "ChatGPT", "X!App")])
