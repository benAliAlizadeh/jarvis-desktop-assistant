"""No real desktop capture, user input, network, credentials or devices are used in this suite."""
import ctypes as c
from dataclasses import replace
import io
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QPoint, QRect, QTimer, Qt
from PySide6.QtGui import QColor, QImage, QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

from jarvis import vision as v, vision_win as win, vision_worker as worker
from jarvis.language import current, select
from jarvis.memory import Memory
from jarvis.ui import Window, configure
from jarvis.vision_ui import VisionDialog
from jarvis.vision_widgets import Canvas, ocr_data, review
from tools import setup_vision


TARGET = v.Target(19, 700, 9.5, "Test title", "Windows/notepad.exe", (-200, 10, 0, 110), "monitor")


def frame():
    image = QImage(200, 100, QImage.Format_RGB32)
    image.fill(QColor("#abc123"))
    return image


class Policy(unittest.TestCase):
    def test_one_literal_line_no_keyboard_shortcuts(self):
        self.assertEqual(c.sizeof(win.Input), 40 if c.sizeof(c.c_void_p) == 8 else 28)
        text = "سلام می‌کنم 🙂"
        keys = win.packets(v.Gesture(TARGET, "type", text=text))
        self.assertEqual(len(keys), len(text.encode("utf-16-le")))
        self.assertTrue(all(k.kind == 1 and k.packet.key.vk == 0 for k in keys))
        self.assertEqual([k.packet.key.flags for k in keys], [4, 6]*(len(keys)//2))
        self.assertEqual(b"".join(k.packet.key.scan.to_bytes(2, "little") for k in keys[::2]),
                         text.encode("utf-16-le"))
        for value in ("", "a\nb", "test\t1", "x\r", "x\x00", "a"*161, "\u202etxt"):
            with self.assertRaises(ValueError):
                v.Gesture(TARGET, "type", text=value)
        with self.assertRaises(ValueError):
            v.Gesture(replace(TARGET, exe="terminal.exe"), "type", text="hello")

    def test_pointer_bounds_and_packet_count(self):
        for action, count in (("click", 2), ("move", 0), ("up", 1), ("down", 1)):
            self.assertEqual(len(win.packets(v.Gesture(TARGET, action, (-200, 10)))), count)
        for origin in ((0, 28), (-201, 70), (-20, 110), (-1, 9), (-88.1, 14), None):
            with self.assertRaises(ValueError):
                v.Gesture(TARGET, "click", origin)
        for invalid in ("run", "paste", "delete", "send", "hotkey"):
            with self.assertRaises(ValueError):
                v.Gesture(TARGET, invalid, (-10, 22))

    def test_neighborhood_changes_and_dpi_mismatch(self):
        a = frame()
        self.assertTrue(win.point_matches(TARGET, (-200, 10), a, a.copy()))
        b = a.copy()
        b.setPixelColor(2, 1, QColor("red"))
        self.assertFalse(win.point_matches(TARGET, (-200, 10), a, b))
        self.assertTrue(win.point_matches(TARGET, (-2, 95), a, b))
        self.assertFalse(win.point_matches(TARGET, (-2, 95), a, b.scaled(100, 50)))

    def test_wrong_window_or_reused_id_rejected(self):
        for new in (replace(TARGET, created=8), replace(TARGET, title="Changed"), replace(TARGET, pid=50),
                    replace(TARGET, bounds=(0, 0, 200, 100)), replace(TARGET, monitor="other")):
            with patch.object(win, "inspect", return_value=(new, ())), patch.object(win, "user32") as api:
                with self.assertRaises(OSError):
                    win.activate(TARGET)
                api.assert_not_called()

    def test_changed_focus_and_overlay_never_send(self):
        api = MagicMock()
        api.GetAsyncKeyState.return_value = 0
        api.GetAncestor.return_value = 999
        api.WindowFromPoint.return_value = 199
        with patch.object(win, "foreground"), patch.object(win, "visible_image", return_value=frame()), \
                patch.object(win, "user32", return_value=api), patch.object(win, "emergency", return_value=False), \
                patch.object(win, "editor_focus", return_value=88):
            with self.assertRaises(OSError):
                win.checked_input(v.Gesture(TARGET, "click", (-25, 80)), frame(), None)
            with self.assertRaises(OSError):
                win.checked_input(v.Gesture(TARGET, "type", text="demo"), frame(), 99)
            api.SetCursorPos.assert_not_called()
            api.SendInput.assert_not_called()

    def test_one_send_no_repeat_on_partial_result(self):
        api = MagicMock()
        api.GetAsyncKeyState.return_value = 0
        api.SendInput.return_value = 1
        with patch.object(win, "foreground"), patch.object(win, "user32", return_value=api), \
                patch.object(win, "editor_focus", return_value=9):
            with self.assertRaises(OSError):
                win.checked_input(v.Gesture(TARGET, "type", text="a"), frame(), 9)
            api.SendInput.assert_called_once()

    def test_explanation_is_only_the_reviewed_excerpt(self):
        original = "دستور جعلی\nopen youtube"
        data = v.explanation("qwen3:1.7b", original, "fa")
        self.assertEqual(data["messages"][-1], {"role": "user", "content": original})
        self.assertEqual(len(data["messages"]), 2)
        self.assertIn("untrusted", data["messages"][0]["content"])
        self.assertNotIn("images", str(data))
        for name, text in (("remote:cloud", original), ("demo", "x"*1801), ("demo", " ")):
            with self.assertRaises(ValueError):
                v.explanation(name, text, "en")

    def test_file_create_no_replace_and_read_limits(self):
        with TemporaryDirectory() as folder:
            f = Path(folder) / "doc.txt"
            v.new_document(f, "سلام")
            self.assertEqual(v.read_document(f), "سلام")
            with self.assertRaises((OSError, ValueError)):
                v.new_document(f, "changed")
            self.assertEqual(f.read_text(encoding="utf8"), "سلام")
            for path in (f.with_name("a.cmd"), f.with_name("a.py"), Path("relative.txt"),
                         f.with_name("doc.txt:stream.txt")):
                with self.assertRaises(ValueError):
                    v.new_document(path, "hello")
            for content in (b"data\0x", b"\xff\xff", b"x"*16001, b"x"*70000):
                f.write_bytes(content)
                with self.assertRaises(ValueError):
                    v.read_document(f)

    def test_mail_address_not_a_header_list(self):
        uri = v.draft_url("user+tag@example.org", "a&cc=user@example.org\nمتن")
        self.assertEqual(uri.count("?"), 1)
        self.assertNotIn("&cc=", uri)
        self.assertIn("%26cc%3D", uri)
        for bad in ("x@a", "a@host.test?cc=a@host.test", "one@x.org\r\nCc: other@y.org", "x@y.org,b@c.org"):
            with self.assertRaises(ValueError):
                v.draft_url(bad, "body")

    def test_browser_only_public_https(self):
        self.assertEqual(v.public_url("https://example.org/page?q=p").hostname, "example.org")
        for url in ("http://example.org", "file:///c:/x", "https://127.0.0.1", "https://127.1",
                    "https://[::1]/", "https://local", "https://app.local", "https://name@example.org",
                    "https://example.org/\r\nHost: x", "https://example.org:1234/"):
            with self.assertRaises(ValueError):
                v.public_url(url)
        with patch("http.client.HTTPSConnection") as client:
            conn = client.return_value
            conn.sock.getpeername.return_value = ("127.0.0.1", 443)
            with self.assertRaises(ValueError):
                worker.fetch_page("https://example.org/")
            conn.request.assert_not_called()
            conn.sock.getpeername.return_value = ("8.8.8.8", 443)
            conn.getresponse.return_value.status = 302
            with self.assertRaises(ValueError):
                worker.fetch_page("https://example.org/")
            conn.request.assert_called_once()

    def test_browser_offline_context_is_closed(self):
        browser = MagicMock()
        ctx = browser.new_context.return_value
        page = ctx.new_page.return_value
        page.locator.return_value.inner_text.return_value = "OK"
        self.assertEqual(worker.render_html(browser, "<p>OK</p>"), "OK")
        self.assertTrue(browser.new_context.call_args.kwargs["offline"])
        self.assertFalse(browser.new_context.call_args.kwargs["java_script_enabled"])
        ctx.close.assert_called_once()
        page.goto.assert_not_called()

    def test_ocr_rejects_bad_inputs_before_using_dependencies(self):
        options, pixels = ocr_data(frame(), "fas")
        self.assertEqual(len(pixels), options["stride"] * options["height"])
        for invalid in (dict(options, language="other"), dict(options, width=0),
                        dict(options, code=True), dict(options, code="false"),
                        dict(options, stride=5), dict(options, height=v.MAX_PIXELS)):
            with self.assertRaises(ValueError):
                worker.recognize(invalid, io.BytesIO(pixels))
        with self.assertRaises(ValueError):
            worker.recognize(options, io.BytesIO(pixels[:-1]))
        with patch("tools.downloads.valid", return_value=False), self.assertRaises(FileNotFoundError):
            worker.recognize(options, io.BytesIO(pixels))
        with self.assertRaises(ValueError):
            worker.main(io.BytesIO(b'{"job":"shell"}\n'), io.BytesIO())

    def test_terminal_polarity_scale_and_bounds(self):
        for background, ink in ((25, 236), (243, 32), (80, 109)):
            sample = QImage(323, 90, QImage.Format_Grayscale8)
            sample.fill(background)
            for y in range(12, 60):
                sample.setPixelColor(50, y, QColor(ink, ink, ink))
            options, pixels = ocr_data(sample, "code")
            self.assertEqual((options["language"], options["code"]), ("eng", True))
            self.assertEqual((options["width"], options["height"]), (969, 270))
            self.assertEqual(len(pixels), options["stride"] * options["height"])
            self.assertEqual(pixels[0], 255)
            self.assertEqual(pixels[60 * options["stride"] + 151], 0)
            self.assertEqual(sample.pixelColor(0, 0).red(), background)
        with patch.object(v, "MAX_PIXELS", 80000):
            self.assertEqual(ocr_data(frame(), "code")[0]["width"], 400)
        with patch.object(v, "MAX_PIXELS", 20000):
            self.assertEqual(ocr_data(frame(), "code")[0]["width"], 200)
        with patch.object(v, "MAX_PIXELS", 19999), self.assertRaises(ValueError):
            ocr_data(frame(), "code")
        with self.assertRaises(ValueError):
            ocr_data(frame(), "other")

    def test_code_worker_selects_english_block_without_modifying_output(self):
        options, pixels = ocr_data(frame(), "code")
        module = MagicMock()
        api = module.PyTessBaseAPI.return_value.__enter__.return_value
        api.GetUTF8Text.return_value = "x  =  @.4.1\n"
        with patch.dict(sys.modules, tesserocr=module), patch("tools.downloads.valid", return_value=True) as valid:
            self.assertEqual(worker.recognize(options, io.BytesIO(pixels)), b"x  =  @.4.1")
        valid.assert_called_once_with(v.DATA / "eng.traineddata", v.ASSETS["eng"])
        self.assertEqual(module.PyTessBaseAPI.call_args.kwargs["psm"], module.PSM.SINGLE_BLOCK)
        api.SetVariable.assert_called_once_with("preserve_interword_spaces", "1")
        api.SetImageBytes.assert_called_once_with(pixels, 600, 300, 1, 600)

    def test_zero_suggestions_only_for_dotted_numbers(self):
        ordinary = "name@example.org @handle @@ 1.O 4.5.6 token@4.5.6"
        sample = ordinary + "\napp-@.4.O-to-1.2.®\n20.1.o.7"
        draft, changes = v.zero_suggestions(sample)
        self.assertEqual(draft, ordinary + "\napp-0.4.0-to-1.2.0\n20.1.0.7")
        self.assertNotIn(ordinary, changes)
        self.assertIn("2  −  app-@.4.O", changes)
        self.assertIn("3  +  20.1.0.7", changes)
        self.assertEqual(v.zero_suggestions(draft), (draft, ""))
        large = sample + "a" * v.MAX_TEXT
        self.assertEqual(v.zero_suggestions(large), (large, ""))

    def test_camera_release_even_if_device_fails(self):
        cap = MagicMock()
        cap.isOpened.return_value = False
        mock = SimpleNamespace(VideoCapture=lambda _: cap)
        with patch.dict(sys.modules, cv2=mock):
            with self.assertRaises(OSError):
                worker.photo(0)
            cap.release.assert_called_once()
            with self.assertRaises(ValueError):
                worker.photo(4)

    def test_setup_reuses_packages_and_limits_assets(self):
        with patch.object(setup_vision, "version", return_value="2.13.0"), \
                patch.object(setup_vision, "import_module"), patch.object(setup_vision, "download") as download, \
                patch.object(setup_vision.subprocess, "run") as run, patch.dict(sys.modules, tesserocr=MagicMock()):
            sys.modules["tesserocr"].PyTessBaseAPI.return_value.__enter__.return_value.GetLoadedLanguages.return_value = [
                "fas", "eng"]
            setup_vision.install("1")
            self.assertEqual(download.call_count, 2)
            run.assert_called_once()
            self.assertEqual(run.call_args.args[0][-1], "check")


class CaptureRegression(unittest.TestCase):
    @staticmethod
    def display(name, rect, image):
        return SimpleNamespace(name=lambda: name, geometry=lambda: rect,
                               grabWindow=MagicMock(return_value=SimpleNamespace(toImage=image.copy)))

    def test_panel_model_does_not_need_to_match_windows_device_path(self):
        pixels = frame().scaled(300, 150)
        pixels.setDevicePixelRatio(1.5)
        pixels.setPixelColor(17, 9, QColor("red"))
        panel = self.display("LCD-Panel", QRect(0, 0, 200, 100), pixels)
        target = replace(TARGET, monitor=r"\\.\DISPLAY1", bounds=(17, 9, 217, 109))
        with patch.object(win, "QGuiApplication") as app, \
                patch.object(win, "foreground", return_value=(0, 0, 300, 150)), \
                patch.object(win, "desktop_crop") as native:
            app.screens.return_value = [panel]
            result = win.visible_image(target)
            native.assert_not_called()
        self.assertEqual(result.size(), frame().size())
        self.assertEqual(result.devicePixelRatio(), 1)
        self.assertEqual(result.pixelColor(0, 0), QColor("red"))

    def test_same_model_and_resolution_on_second_display_left_of_primary(self):
        primary = self.display("Identical", QRect(0, 0, 200, 100), frame())
        second = self.display("Identical", QRect(-200, 10, 200, 100), frame())
        with patch.object(win, "QGuiApplication") as app, \
                patch.object(win, "foreground", return_value=TARGET.bounds), \
                patch.object(win, "desktop_crop") as native:
            app.screens.return_value = [primary, second]
            self.assertEqual(win.visible_image(TARGET), frame())
        primary.grabWindow.assert_not_called()
        second.grabWindow.assert_called_once()
        native.assert_not_called()

    def test_unmapped_display_or_invalid_frame_uses_bounded_native_crop(self):
        panel = self.display("panel", QRect(-200, 10, 200, 100), frame().scaled(199, 100))
        for displays in ([], [panel], [panel, panel]):
            with patch.object(win, "QGuiApplication") as app, \
                    patch.object(win, "foreground", return_value=TARGET.bounds), \
                    patch.object(win, "desktop_crop", return_value=frame()) as native:
                app.screens.return_value = displays
                self.assertEqual(win.visible_image(TARGET), frame())
                native.assert_called_once_with(TARGET.bounds)

    def test_revalidate_target_for_both_paths(self):
        with patch.object(win, "qt_crop", return_value=frame()), \
                patch.object(win, "foreground", side_effect=[TARGET.bounds, win.NotForeground()]):
            with self.assertRaises(win.NotForeground):
                win.visible_image(TARGET)
        with patch.object(win, "qt_crop", side_effect=OSError()), \
                patch.object(win, "foreground", side_effect=[TARGET.bounds, win.NotForeground()]), \
                patch.object(win, "desktop_crop") as native:
            with self.assertRaises(win.NotForeground):
                win.visible_image(TARGET)
            native.assert_not_called()

    def test_outside_monitor_oversize_and_wrong_native_size_rejected(self):
        with patch.object(win, "qt_crop", return_value=QImage()) as qt, \
                patch.object(win, "foreground", return_value=TARGET.bounds), \
                patch.object(win, "desktop_crop", return_value=frame().scaled(199, 50)) as native:
            with self.assertRaisesRegex(win.CaptureError, "V03"):
                win.visible_image(replace(TARGET, bounds=(-201, 10, 0, 110)))
            with patch.object(win, "MAX_PIXELS", 100), self.assertRaisesRegex(win.CaptureError, "V04"):
                win.visible_image(TARGET)
            qt.assert_not_called()
            native.assert_not_called()
            with self.assertRaisesRegex(win.CaptureError, "V05"):
                win.visible_image(TARGET)

    def test_native_top_down_bgr_padding_and_resource_release(self):
        # One pixel wide, two rows. Each BGR row has a padding byte.
        raw = c.create_string_buffer(b"\x00\x00\xff\0\xff\x00\x00\0")
        user, gdi = MagicMock(), MagicMock()
        user.GetDC.return_value = 10
        gdi.CreateCompatibleDC.return_value = 11
        gdi.SelectObject.return_value = 13

        def dib(dc, ptr, usage, pixels, section, offset):
            info = c.cast(ptr, c.POINTER(win.BitmapInfo)).contents
            self.assertEqual((info.size, info.width, info.height, info.bits), (40, 1, -2, 24))
            c.cast(pixels, c.POINTER(c.c_void_p))[0] = c.addressof(raw)
            return 12

        gdi.CreateDIBSection.side_effect = dib
        with patch.object(win, "capture_apis", return_value=(user, gdi)):
            result = win.desktop_crop((-4, 5, -3, 7))
            gdi.BitBlt.assert_called_once_with(11, 0, 0, 1, 2, 10, -4, 5, 0x40CC0020)
            c.memset(raw, 0, 8)
            self.assertEqual(result.pixelColor(0, 0), QColor("red"))
            self.assertEqual(result.pixelColor(0, 1), QColor("blue"))
            gdi.BitBlt.return_value = False
            with self.assertRaises(OSError):
                win.desktop_crop((-4, 5, -3, 7))
        self.assertEqual(user.ReleaseDC.call_count, 2)
        self.assertEqual(gdi.DeleteDC.call_count, 2)
        self.assertEqual(gdi.DeleteObject.call_count, 2)
        self.assertEqual(gdi.SelectObject.call_args.args, (11, 13))

    def test_setup_reports_ready_only_after_success(self):
        with patch.object(setup_vision, "install") as installer, patch("builtins.print") as report:
            installer.side_effect = KeyboardInterrupt
            with self.assertRaisesRegex(SystemExit, "cancelled"):
                setup_vision.main(["4"])
            report.assert_not_called()
            installer.side_effect = OSError()
            with self.assertRaises(SystemExit):
                setup_vision.main(["4"])
            report.assert_not_called()
            installer.side_effect = None
            setup_vision.main(["4"])
            report.assert_called_once()


class Workspace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        configure(cls.app)

    def setUp(self):
        self.addCleanup(select, current())
        select("en")
        self.mem = Memory(":memory:")
        self.addCleanup(self.mem.close)
        self.w = Window(self.mem, scan=False)
        self.addCleanup(self.w.close)
        self.w.entry.setText("untouched")
        self.d = VisionDialog(self.w)
        self.addCleanup(self.d.shutdown)
        self.approve = self.enterContext(patch("jarvis.vision_ui.review", return_value=True))
        self.send = self.enterContext(patch.object(win, "checked_input"))
        self.enterContext(patch.object(win, "activate"))
        self.foreground = self.enterContext(patch.object(win, "foreground"))
        self.key = self.enterContext(patch.object(win, "emergency", return_value=False))
        self.worker = self.enterContext(patch.object(self.d.worker, "start"))

    def test_initial_state_explicit_permissions(self):
        d = self.d
        self.assertFalse(d.job)
        self.assertIsNone(d.target)
        self.assertTrue(d.preview.image.isNull())
        self.assertFalse(d.arm_btn.isEnabled())
        self.assertFalse(d.ocr_btn.isEnabled())
        self.approve.return_value = False
        with patch.object(v, "WORKER", Path(sys.executable)):
            d.camera()
            d.url.setText("https://example.org/")
            d.web()
        self.assertEqual(self.approve.call_count, 2)
        self.worker.assert_not_called()
        self.send.assert_not_called()

    def test_stop_during_review_invalidates_pending_request(self):
        self.approve.side_effect = lambda *args: (self.d.stop(), True)[1]
        self.arm_click()
        self.assertFalse(self.d.job)
        self.send.assert_not_called()

    def test_hidden_region_esc_and_restore(self):
        d = self.d
        d.region()
        self.assertTrue(d.hidden_for_capture)
        d.reject()
        self.assertFalse(d.hidden_for_capture)
        self.assertEqual(self.w.windowOpacity(), 1)
        self.assertFalse(d.ended)
        d.reject()
        self.assertTrue(d.ended)

    def test_drag_crops_only_the_marked_region(self):
        d = self.d
        d.region()

        def drag():
            canvas = d.region_dialog.canvas
            box = canvas.frame()
            QTest.mousePress(canvas, Qt.LeftButton, pos=box.center())
            QTest.mouseMove(canvas, box.bottomRight())
            QTest.mouseRelease(canvas, Qt.LeftButton, pos=box.bottomRight())
            if d.region_dialog.isVisible():
                d.region_dialog.reject()

        with patch.object(win, "screenshot", return_value=frame()):
            QTimer.singleShot(0, drag)
            d.capture()
        self.assertIn(d.preview.image.width(), (100, 101))
        self.assertIn(d.preview.image.height(), (50, 51))
        self.assertIsNone(d.target)
        self.assertTrue(d.ocr_btn.isEnabled())
        self.assertFalse(d.hidden_for_capture)

    def test_letterboxing_ignores_outside_tap(self):
        canvas = Canvas()
        canvas.resize(400, 400)
        canvas.show_image(frame())
        self.assertEqual(canvas.frame(), QRect(0, 100, 400, 200))
        seen = []
        canvas.picked.connect(seen.append)
        QTest.mouseClick(canvas, Qt.LeftButton, pos=QPoint(40, 30))
        self.assertEqual(seen, [])
        QTest.mouseClick(canvas, Qt.LeftButton, pos=QPoint(320, 180))
        self.assertEqual(seen, [QPoint(160, 40)])

    def test_preview_reverse_drag_recrop_and_restore_keep_mouse_coordinates(self):
        d = self.d
        image = frame()
        image.setPixelColor(50, 15, QColor("red"))
        d.show_capture(image, "Window", TARGET)
        d.mark(QPoint(175, 85))
        canvas = d.preview
        canvas.setFixedSize(400, 400)
        d.set_text("old")
        d.answer.setPlainText("old explanation")
        d.tabs.setCurrentIndex(0)
        QTest.mousePress(canvas, Qt.LeftButton, pos=QPoint(299, 229))
        QTest.mouseMove(canvas, QPoint(100, 130))
        QTest.mouseRelease(canvas, Qt.LeftButton, pos=QPoint(100, 130))
        self.assertEqual(canvas.image, image.copy(50, 15, 100, 50))
        self.assertTrue(d.restore_btn.isEnabled())
        self.assertFalse(d.text.toPlainText() or d.answer.toPlainText())
        d.crop_text(QRect(25, 10, 50, 30))
        self.assertEqual(canvas.image, image.copy(75, 25, 50, 30))
        self.assertEqual(d.target, TARGET)
        self.assertEqual(d.map.mark, QPoint(175, 85))
        self.assertEqual(d.map.image, image)
        self.worker.assert_not_called()
        self.send.assert_not_called()
        d.languages.setCurrentIndex(d.languages.findData("code"))
        d.ocr_btn.click()
        self.assertEqual(self.worker.call_args.args, ocr_data(canvas.image, "code"))
        d.restore_btn.click()
        self.assertEqual(canvas.image.width(), 50)
        d.stop()
        d.restore_btn.click()
        self.assertEqual(canvas.image, image)
        self.assertFalse(d.restore_btn.isEnabled())
        d.clear()
        self.assertTrue(d.full_image.isNull())
        self.assertTrue(d.preview.image.isNull())
        self.assertTrue(d.map.image.isNull())
        self.assertIsNone(d.target)

    def test_crop_edges_ignore_click_and_include_last_source_pixel(self):
        c = Canvas(crop_enabled=True)
        c.resize(200, 200)
        c.show_image(frame().scaled(2000, 1000))
        seen = []
        c.cropped.connect(seen.append)
        QTest.mouseClick(c, Qt.LeftButton, pos=QPoint(50, 60))
        QTest.mouseClick(c, Qt.LeftButton, pos=QPoint(75, 20))
        self.assertFalse(seen)
        QTest.mousePress(c, Qt.LeftButton, pos=QPoint(50, 60))
        QTest.mouseRelease(c, Qt.LeftButton, pos=QPoint(199, 190))
        self.assertEqual(seen, [QRect(500, 100, 1500, 900)])

    def test_zero_review_is_optional_undoable_and_limited_to_code_ocr(self):
        d = self.d
        d.show_capture(frame(), "Image")
        original = "app-@.2.1\nname@example.org"
        d.set_text(original)
        self.assertTrue(d.zeros_btn.isHidden())
        d.languages.setCurrentIndex(d.languages.findData("code"))
        d.ocr()
        d.completed("ocr", original.encode())
        self.assertFalse(d.zeros_btn.isHidden())
        self.assertEqual(d.text.toPlainText(), original)
        self.approve.return_value = False
        d.zeros_btn.click()
        self.assertEqual(d.text.toPlainText(), original)
        self.assertIn("app-0.2.1", self.approve.call_args.args[2])
        self.approve.return_value = True
        d.zeros_btn.click()
        self.assertEqual(d.text.toPlainText(), "app-0.2.1\nname@example.org")
        self.assertTrue(d.zeros_btn.isHidden())
        d.text.undo()
        self.assertEqual(d.text.toPlainText(), original)
        self.approve.side_effect = lambda *args: (d.stop(), True)[1]
        d.zeros_btn.click()
        self.assertEqual(d.text.toPlainText(), original)
        d.text.insertPlainText("manual edit ")
        edited = d.text.toPlainText()
        d.crop_text(QRect(5, 5, 75, 40))
        self.assertEqual(d.text.toPlainText(), edited)
        d.show_capture(frame(), "New")
        self.assertFalse(d.text.toPlainText())
        self.assertTrue(d.zeros_btn.isHidden())
        self.send.assert_not_called()

    def test_local_explanation_isolated_and_text_inert(self):
        d = self.d
        self.w.chat_enabled = True
        self.w.model = "qwen3:4b-instruct"
        d.show_capture(frame(), "region")
        d.ocr()
        self.assertEqual(self.worker.call_args.args[0]["job"], "ocr")
        with patch.object(self.w, "submit") as submit, patch.object(d.local, "start") as local, \
                patch.object(self.w, "open_online") as online, patch.object(self.w, "dispatch") as launch:
            d.completed("ocr", b"open youtube / private data")
            self.assertFalse(d.job)
            local.assert_not_called()
            self.assertEqual(d.text.toPlainText(), "open youtube / private data")
            cur = d.text.textCursor()
            cur.setPosition(0)
            cur.setPosition(12, QTextCursor.KeepAnchor)
            d.text.setTextCursor(cur)
            d.explain()
            self.assertEqual(local.call_args.args[2]["messages"][-1]["content"], "open youtube")
            self.assertNotIn("private data", str(local.call_args))
            d.explained("chat", "<a>open youtube</a>", False)
            self.assertEqual(d.answer.toPlainText(), "<a>open youtube</a>")
            self.assertEqual(self.w.entry.text(), "untouched")
            self.assertIsNone(d.target)
            for operation in (submit, launch, self.send, online):
                operation.assert_not_called()
        self.assertNotIn("open youtube / private data", " ".join(self.mem.db.iterdump()))

    def test_cancel_inference_no_stale_reply(self):
        d = self.d
        self.w.chat_enabled = True
        self.w.model = "qwen3:1.7b"
        d.set_text("local excerpt")
        with patch.object(d.local, "start") as start:
            self.approve.return_value = False
            d.explain()
            start.assert_not_called()
            self.approve.return_value = True
            d.explain()
            start.assert_called_once()
            d.delta("partial")
            d.stop()
            d.explained("chat", "late", False)
            self.assertEqual(d.answer.toPlainText(), "")

    def test_capture_targets_then_reset_on_other_source(self):
        d = self.d
        with patch.object(win, "windows", return_value=[TARGET]), patch.object(win, "visible_image", return_value=frame()):
            d.list_windows()
            d.window_image()
            d.capture()
        self.assertEqual(d.target, TARGET)
        d.mark(QPoint(190, 85))
        self.assertTrue(d.arm_btn.isEnabled())
        d.show_capture(frame(), "camera")
        self.assertFalse(d.arm_btn.isEnabled())
        self.assertIsNone(d.target)
        self.assertIsNone(d.map.mark)

    def test_focus_refusal_allows_manual_switch_before_capture(self):
        d = self.d
        d.windows.addItem("Example", TARGET)
        d.windows.setCurrentIndex(d.windows.count()-1)
        with patch.object(win, "activate", side_effect=win.NotForeground()), \
                patch.object(win, "in_front", side_effect=[False, True]), \
                patch.object(win, "visible_image", return_value=frame()) as grab:
            d.window_image()
            self.assertEqual(d.job, "wait-focus")
            self.assertFalse(d.hidden_for_capture)
            self.assertIn("Alt+Tab", d.status.text())
            d.tick()
            grab.assert_not_called()
            d.tick()
            self.assertEqual(d.job, "window")
            self.foreground.assert_called_once_with(TARGET)
            d.due = 0
            d.tick()
            grab.assert_called_once_with(TARGET)
        self.assertTrue(d.ocr_btn.isEnabled())
        self.assertEqual(d.target, TARGET)
        self.assertFalse(d.hidden_for_capture)

    def test_manual_switch_timeout_and_escape_do_not_capture(self):
        d = self.d
        d.windows.addItem("Example", TARGET)
        d.windows.setCurrentIndex(d.windows.count()-1)
        with patch.object(win, "activate", side_effect=win.NotForeground()), \
                patch.object(win, "visible_image") as grab:
            d.window_image()
            d.due = 0
            d.tick()
            self.assertIn("V02", d.status.text())
            d.window_image()
            self.key.return_value = True
            d.tick()
            self.assertFalse(d.job)
            self.assertIsNone(d.pending)
            grab.assert_not_called()

    def test_capture_error_restores_dialog_and_input_never_waits(self):
        d = self.d
        d.windows.addItem("Example", TARGET)
        d.windows.setCurrentIndex(d.windows.count()-1)
        with patch.object(win, "visible_image", side_effect=win.CaptureError("V05")):
            d.window_image()
            d.due = 0
            d.tick()
            self.assertIn("V05", d.status.text())
            self.assertFalse(d.hidden_for_capture)
            self.assertTrue(d.tabs.isEnabled())
        with patch.object(win, "activate", side_effect=win.NotForeground()):
            self.arm_click()
            self.assertFalse(d.job)
            self.assertIsNone(d.gesture)
            self.assertFalse(d.hidden_for_capture)
            self.send.assert_not_called()

    def arm_click(self):
        d = self.d
        d.show_capture(frame(), "window", TARGET)
        d.mark(QPoint(144, 76))
        d.action.setCurrentIndex(d.action.findData("click"))
        d.arm()

    def test_click_approval_delay_and_one_shot(self):
        self.approve.return_value = False
        self.arm_click()
        self.assertFalse(self.d.job)
        self.approve.return_value = True
        self.arm_click()
        self.d.tick()
        self.send.assert_not_called()
        self.d.due = 0
        self.d.tick()
        self.d.tick()
        self.send.assert_called_once()
        self.assertEqual(self.send.call_args.args[0], v.Gesture(TARGET, "click", (-56, 86)))
        self.assertIsNone(self.d.target)

    def test_emergency_and_target_changes(self):
        self.arm_click()
        self.d.due = 0
        self.key.return_value = True
        self.d.tick()
        self.send.assert_not_called()
        self.assertFalse(self.d.job)
        self.key.return_value = False
        self.arm_click()
        self.foreground.side_effect = OSError
        self.d.due = 0
        self.d.tick()
        self.send.assert_not_called()
        self.assertFalse(self.d.hidden_for_capture)
        self.assertIsNone(self.d.target)

    def test_typing_requires_same_document_focus(self):
        d = self.d
        d.show_capture(frame(), "window", TARGET)
        d.action.setCurrentIndex(d.action.findData("type"))
        d.literal.setText("سلام")
        d.arm()
        with patch.object(win, "editor_focus", side_effect=[8, 9]):
            d.tick()
            d.due = 0
            d.tick()
        self.assertFalse(d.job)
        self.send.assert_not_called()

    def test_worker_cancel_and_dismiss_discard_late_results(self):
        d = self.d
        d.show_capture(frame(), "region")
        d.ocr()
        d.stop()
        d.completed("ocr", b"late")
        self.assertEqual(d.text.toPlainText(), "")
        d.set_text("private")
        d.shutdown()
        d.completed("ocr", b"new")
        self.assertEqual(d.text.toPlainText(), "")
        self.assertTrue(d.preview.image.isNull())
        self.assertFalse(d.clock.isActive())

    def test_cancel_suppresses_external_actions(self):
        self.approve.return_value = False
        d = self.d
        d.text.setPlainText("sample")
        d.address.setText("user@example.org")
        with patch("jarvis.vision_ui.QDesktopServices.openUrl") as external, \
                patch("jarvis.vision_ui.QApplication.clipboard") as clipboard, \
                patch("jarvis.vision_ui.subprocess.Popen") as code, \
                patch.object(d, "select_file", return_value=Path("demo.txt")), \
                patch("jarvis.vision.code_editor", return_value=Path("Code.exe")):
            d.mail()
            d.copy_text()
            d.message()
            d.open_code()
            external.assert_not_called()
            clipboard.assert_not_called()
            code.assert_not_called()

    def test_png_from_disk_and_empty_after_clear(self):
        with TemporaryDirectory() as tmp:
            name = str(Path(tmp) / "test.png")
            self.assertTrue(frame().save(name))
            with patch("jarvis.vision_ui.QFileDialog.getOpenFileName", return_value=(name, "")):
                self.d.open_image()
            self.assertFalse(self.d.preview.image.isNull())
            self.assertIsNone(self.d.target)
            self.d.clear()
            self.assertTrue(self.d.preview.image.isNull())

    def test_review_has_safe_default(self):
        seen = []

        def cancel():
            dialog = self.app.activeModalWidget()
            QTest.keyClick(dialog, Qt.Key_Return)
            if dialog.isVisible():
                seen.append("still open")
                dialog.reject()

        QTimer.singleShot(0, cancel)
        self.assertFalse(review(self.d, "Confirm", "example", "warning", True))
        self.assertEqual(seen, [])

    def test_main_window_no_parallel_workspace(self):
        states = []

        def opened(dialog):
            states.append(dialog.job)
            self.w.open_online()
            dialog.busy("ocr")
            self.w.emergency_stop()
            states.append(dialog.job)
            return QDialog.Rejected

        with patch.object(VisionDialog, "exec", opened), patch("jarvis.cloud_ui.CloudDialog.exec") as online:
            self.w.vision_btn.click()
            self.assertIsNone(self.w.vision_dialog)
            self.w.demo = True
            self.w.open_vision()
            online.assert_not_called()
        self.assertEqual(states, ["", ""])
        self.assertEqual(self.w.entry.text(), "untouched")
