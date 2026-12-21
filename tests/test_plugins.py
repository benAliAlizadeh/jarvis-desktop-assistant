"""Offline command pack validation, storage and opt-in controls."""
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

from jarvis import plugins, ROOT
from jarvis.commands import Planner
from jarvis.language import current, select
from jarvis.memory import Memory
from jarvis.routines import compile_steps
from jarvis.ui import Window, configure
from jarvis.voice_config import quick_action

EXAMPLE = ROOT / "docs/example-plugin.json"


def manifest(**fields):
    data = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    return json.dumps({**data, **fields}).encode()


class Packs(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "plugins.sqlite3"
        self.packs = plugins.Catalog(self.file)
        self.example = plugins.from_file(EXAMPLE)

    def test_exact_permission_persistence_and_revocation(self):
        self.assertFalse(self.file.exists())
        self.assertFalse(self.packs.grants)
        ident = "jarvis.device"
        with self.assertRaises(plugins.Rejected):
            self.packs.configure(ident, ["clock.read"])
        self.packs.configure(ident, ["memory.read"])
        new = plugins.Catalog(self.file)
        self.assertEqual(new.resolve("رم آزاد")[1].action, "memory")
        self.assertEqual(new.resolve("FREE MEMORY")[1].action, "memory")
        with self.assertRaises(plugins.Rejected):
            new.resolve("باتری")
        new.configure(ident, [])
        self.assertFalse(plugins.Catalog(self.file).grants)

    def test_upgrade_requires_new_grants_and_cannot_downgrade(self):
        pack = self.example
        self.packs.install(pack)
        self.assertFalse(self.packs.grants)
        self.packs.configure(pack.id, ["text.show"])
        with self.assertRaises(plugins.Rejected):
            self.packs.install(pack)
        self.assertEqual(self.packs.resolve("استراحت")[0], pack)
        self.packs.install(plugins.parse(manifest(version="1.10.0")))
        with self.assertRaises(plugins.Rejected):
            self.packs.install(plugins.parse(manifest(version="1.9.0")))
        new = plugins.Catalog(self.file)
        self.assertEqual(new.packs[pack.id].version, "1.10.0")
        self.assertFalse(new.grants)
        new.remove(pack.id)
        self.assertNotIn(pack.id, plugins.Catalog(self.file).packs)
        with self.assertRaises(plugins.Rejected):
            new.remove("jarvis.clock")

    def test_conflicts_are_rejected_before_enabling(self):
        self.packs.install(self.example)
        self.packs.configure(self.example.id, ["browser.open"])
        other = plugins.parse(manifest(id="other.reading"))
        self.packs.install(other)
        self.packs.configure(other.id, ["text.show"])
        with self.assertRaises(plugins.Rejected):
            self.packs.configure(other.id, ["browser.open"])
        self.assertEqual(self.packs.resolve("python docs")[0], self.example)
        self.assertEqual(self.packs.resolve("استراحت")[0], other)

    def test_invalid_envelopes_and_commands(self):
        for raw in [b"\xff", b"{" * 5000, b'{"id":2,"id":3}', b" " * (plugins.LIMIT + 1),
                    manifest(api=True), manifest(api=2), manifest(id="jarvis.spoof"), manifest(name="\u202eX"),
                    manifest(version="1.x"), manifest(permissions=["shell"]), manifest(permissions=[{}]),
                    manifest(permissions=["text.show"]), manifest(code="test"), manifest(commands=[]),
                    manifest(commands=[{"action": "python", "phrases": ["script"]}])]:
            with self.subTest(raw=raw[:60]), self.assertRaises(plugins.Rejected):
                plugins.parse(raw)
        data = json.loads(manifest())
        for fields in [dict(phrases=["Example", "example"]), dict(value="file:///local"),
                       dict(value="http://example.com"), dict(value="https://example.com/?data=foo"),
                       dict(value="https://a@b.com"), dict(value="https://example.com\\file"),
                       dict(action=[]), dict(phrases=[""]), dict(phrases=["phrase\nline"]), dict(shell=True)]:
            commands = [dict(data["commands"][0], **fields), *data["commands"][1:]]
            with self.subTest(fields=fields), self.assertRaises(plugins.Rejected):
                plugins.parse(manifest(commands=commands))

    def test_storage_and_bundle_failures_do_not_prevent_core_launches(self):
        self.file.write_bytes(b"damaged")
        damaged = plugins.Catalog(self.file, bundles=self.file.parent)
        self.assertFalse(damaged.available)
        self.assertFalse(damaged.grants)
        self.assertTrue(damaged.issues)
        mem = Memory(":memory:")
        self.addCleanup(mem.close)
        self.assertEqual(Planner(mem).plan("open youtube").kind, "web")

    def test_damaged_grant_or_changed_bundled_source_fails_closed(self):
        for pack in self.packs.packs.values():
            self.packs.configure(pack.id, pack.permissions)
        db = sqlite3.connect(self.file)
        with db:
            db.execute("UPDATE plugins SET source='{}' WHERE id='jarvis.clock'")
            db.execute("INSERT INTO plugins VALUES('broken.pack','invalid','shell')")
        db.close()
        new = plugins.Catalog(self.file)
        self.assertEqual(new.issues, 2)
        self.assertFalse("jarvis.clock" in new.grants)
        self.assertEqual(new.resolve("battery")[1].action, "battery")

    def test_planning_never_executes_and_core_aliases_take_priority(self):
        mem = Memory(":memory:")
        self.addCleanup(mem.close)
        planner = Planner(mem)
        for phrase in ("plugin time", "افزونه ساعت", "افزونه باتری", "Jarvis, plugin missing"):
            self.assertEqual(planner.plan(phrase).kind, "plugin")
            self.assertFalse(quick_action(phrase, planner))
            with self.assertRaises(ValueError):
                compile_steps([phrase], planner)
        mem.put("plugin time", "alias", "youtube")
        self.assertEqual(planner.plan("plugin time").kind, "web")
        self.assertEqual(planner.plan("system status").kind, "status")
        self.assertEqual(planner.plan("shutdown computer").kind, "shutdown")


class Controls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        configure(cls.app)

    def setUp(self):
        self.addCleanup(select, current())
        select("fa")
        self.mem = Memory(":memory:")
        self.addCleanup(self.mem.close)
        self.w = Window(self.mem, scan=False)
        self.addCleanup(self.w.close)
        self.w.show()
        self.w.go(2)
        self.w.settings_tabs.setCurrentIndex(3)
        self.app.processEvents()

    def test_disabled_and_unknown_stay_local_even_with_chat(self):
        w = self.w
        w.chat_enabled = True
        w.go(0)
        with patch.object(w, "ask_model") as model, patch.object(w, "dispatch") as launch, \
                patch("psutil.sensors_battery") as battery:
            for phrase in ("افزونه باتری", "plugin missing", "plugin open youtube"):
                w.example(phrase)
                w.submit()
            model.assert_not_called()
            launch.assert_not_called()
            battery.assert_not_called()

    def test_enable_confirm_cancel_insert_and_disable(self):
        w = self.w
        self.assertFalse(w.settings_save.isVisible())
        w.plugin_checks["clock.read"].setChecked(True)
        with patch("jarvis.plugin_ui.ask", return_value=False):
            w.grant_plugin()
        self.assertFalse(w.plugins.grants)
        w.plugin_checks["clock.read"].setChecked(True)
        with patch("jarvis.plugin_ui.ask", return_value=True):
            w.grant_plugin()
        w.plugin_insert.click()
        self.assertEqual(w.pages.currentIndex(), 0)
        self.assertEqual(w.entry.text(), "افزونه ساعت")
        w.submit()
        self.assertRegex(w.answer.text(), r"^\d\d:\d\d$")
        w.disable_plugin()
        self.assertFalse(w.plugins.grants)

    def test_import_remove_and_every_link_needs_separate_consent(self):
        w = self.w
        with patch("jarvis.plugin_ui.QFileDialog.getOpenFileName", return_value=(str(EXAMPLE), "")), \
                patch("jarvis.plugin_ui.ask", return_value=True):
            w.import_plugin()
            self.assertFalse(w.plugins.grants)
            w.plugin_checks["browser.open"].setChecked(True)
            w.grant_plugin()
        w.go(0)
        w.example("plugin python docs")
        with patch.object(w, "dispatch") as launch, patch("jarvis.plugin_ui.ask", return_value=False) as confirm:
            w.submit()
            launch.assert_not_called()
            self.assertIn("https://docs.python.org/3/", confirm.call_args.args[2])
            confirm.return_value = True
            w.submit()
            launch.assert_called_once()
            self.assertIsNone(w.planner.last)
            w.remove_plugin()
        self.assertNotIn("example.reading", w.plugins.packs)

    def test_revocation_during_review_prevents_launch(self):
        w = self.w
        pack = plugins.from_file(EXAMPLE)
        w.plugins.install(pack)
        w.plugins.configure(pack.id, pack.permissions)

        def revoke(*args):
            w.plugins.configure(pack.id, ())
            return True

        with patch.object(w, "dispatch") as launch, patch("jarvis.plugin_ui.ask", side_effect=revoke):
            w.run_plugin("python docs")
            launch.assert_not_called()

    def test_sensor_offline_then_local_action(self):
        w = self.w
        w.plugins.configure("jarvis.device", ["battery.read"])
        with patch("psutil.sensors_battery", side_effect=OSError):
            w.run_plugin("battery")
            self.assertEqual(w.answer.objectName(), "bad")
        with patch("psutil.sensors_battery", return_value=SimpleNamespace(percent=64, power_plugged=False)):
            w.run_plugin("باتری")
            self.assertIn("64%", w.answer.text())
        with patch.object(w, "dispatch", side_effect=lambda action, browser: action) as launch, \
                patch("jarvis.ui.desktop.focus", return_value=False):
            w.example("open YouTube")
            w.submit()
            launch.assert_called_once()
