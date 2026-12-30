import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from jarvis.memory import Memory
from jarvis.language import tr
from jarvis.ui import Window, configure


class Desktop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        configure(cls.app)

    def setUp(self):
        self.db = Memory(":memory:")
        self.w = Window(self.db, scan=False)
        self.w.show()
        self.app.processEvents()

    def tearDown(self):
        self.w.close()
        self.db.close()
        self.app.processEvents()

    def test_settings_navigation_and_compact_layout(self):
        from PySide6.QtWidgets import QComboBox
        w = self.w
        w.resize(780, 560)
        self.app.processEvents()
        self.assertTrue(w.compact_nav.isVisible())
        w.go(2)
        self.assertEqual(w.settings_tabs.currentIndex(), w.settings_home)
        self.assertFalse(w.settings_save.isVisible())
        w.open_setting(2, 0)
        self.assertTrue(w.settings_save.isVisible())
        w.settings_back.click()
        self.assertEqual(w.settings_tabs.currentIndex(), w.settings_home)
        finder = w.findChild(QComboBox, "settingsFinder")
        index = next(i for i in range(finder.count()) if tuple(finder.itemData(i)) == (6, 1))
        finder.activated.emit(index)
        self.assertEqual((w.pages.currentIndex(), w.voice_section.currentIndex()), (6, 1))
        self.assertTrue(w.v_wake.isVisible())
        self.assertFalse(w.v_threshold.isVisible())
        w.advanced_wake.click()
        self.assertTrue(w.v_threshold.isVisible())
        w.go(0)
        self.assertFalse(w.home_tools.isVisible())
        w.more_tools.click()
        self.assertTrue(w.home_tools.isVisible())

    def test_preferences(self):
        self.w.go(2)
        self.w.title.setText("")
        self.w.motion.setChecked(False)
        self.w.save_prefs()
        self.assertIn(tr("friend", "دوست من"), self.w.greeting.text())
        self.assertFalse(self.w.orb.timer.isActive())

    def test_idle_and_mini(self):
        self.assertFalse(self.w.orb.timer.isActive())
        self.w.show_mini()
        self.assertTrue(self.w.mini.isVisible())
        self.w.show_main()
        self.assertFalse(self.w.mini.timer.isActive())
        self.assertTrue(self.w.isVisible())

    @patch("jarvis.ui.windows.launch", side_effect=lambda a, b: a)
    @patch("jarvis.ui.ask", return_value=True)
    def test_teaching(self, confirm, launch):
        self.w.example("هر وقت گفتم موزیک، اسپاتیفای رو باز کن")
        self.w.submit()
        confirm.assert_called_once()
        launch.assert_not_called()
        self.w.example("موزیک")
        self.w.submit()
        self.assertEqual(launch.call_args.args[0].target, "https://open.spotify.com/")
        self.assertEqual(self.w.listing.count(), 1)
        self.w.listing.setCurrentRow(0)
        self.w.remove_shortcut()
        self.assertFalse(self.db.shortcuts())

    @patch("jarvis.ui.windows.launch")
    @patch("jarvis.ui.ask", return_value=False)
    def test_refuse_unknown(self, ask, launch):
        self.w.example("غیرقابل تشخیص")
        self.w.submit()
        ask.assert_called_once()
        launch.assert_not_called()

    @patch("jarvis.ui.windows.launch")
    @patch("jarvis.ui.ask", return_value=False)
    def test_refuse_known(self, ask, launch):
        self.db.save(confirm="yes")
        self.w.example("یوتیوب")
        self.w.submit()
        ask.assert_called_once()
        launch.assert_not_called()
