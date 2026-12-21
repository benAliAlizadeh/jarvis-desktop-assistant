"""Plugin controls. Selecting a command fills the input without executing it."""
from html import escape

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QFrame,
                               QHBoxLayout, QListWidget, QListWidgetItem, QVBoxLayout)

from . import plugins
from .commands import Action, key
from .language import current, tr
from .widgets import ask, button, label, row


def permission_name(code):
    return {"clock.read": tr("Local clock", "ساعت دستگاه"), "battery.read": tr("Battery status", "وضعیت باتری"),
            "memory.read": tr("Available RAM", "مقدار رم آزاد"), "text.show": tr("Show text", "نمایش متن"),
            "browser.open": tr("Open links with confirmation", "باز کردن لینک با تأیید")}[code]


def example_phrase(command):
    fa = current() == "fa"
    phrase = next((s for s in command.phrases if any("\u0600" <= c <= "\u06ff" for c in s) == fa),
                  command.phrases[0])
    return tr("plugin ", "افزونه ") + phrase


class PluginSettings:
    def plugin_settings(self):
        path = self.memory.path
        self.plugins = plugins.Catalog(path.with_name("plugins.sqlite3") if path else None)
        page = self.settings_tab(tr("Plugins", "افزونه‌ها"))
        self.plugin_picker = QComboBox()
        self.plugin_picker.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.plugin_picker.setMinimumContentsLength(24)
        self.plugin_picker.currentIndexChanged.connect(self.plugin_selected)
        self.plugin_import = button(tr("Import JSON", "افزودن از فایل"), self.import_plugin)
        self.plugin_import.setEnabled(self.plugins.available)
        self.plugin_remove = button(tr("Remove", "حذف"), self.remove_plugin, "danger")
        page.addLayout(row(self.plugin_picker, self.plugin_import, self.plugin_remove))
        self.plugin_state = label("", "aiState")
        self.plugin_id = label("", "tiny")
        self.plugin_id.setLayoutDirection(Qt.LeftToRight)
        page.addLayout(row(self.plugin_state, None, self.plugin_id))
        split = QHBoxLayout()
        self.plugin_commands = QListWidget()
        self.plugin_commands.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.plugin_commands.itemDoubleClicked.connect(self.insert_plugin)
        commands = QVBoxLayout()
        commands.addWidget(label(tr("Commands", "فرمان‌ها"), "aiState"))
        commands.addWidget(self.plugin_commands)
        self.plugin_insert = button(tr("Use in assistant", "انتقال به دستیار"), self.insert_plugin)
        commands.addWidget(self.plugin_insert)
        split.addLayout(commands, 5)
        box = QFrame(objectName="box")
        controls = QVBoxLayout(box)
        controls.setContentsMargins(16, 12, 16, 12)
        controls.addWidget(label(tr("Permissions", "دسترسی‌ها"), "aiState"))
        self.plugin_checks = {}
        for code in sorted(set(plugins.PERMISSION.values())):
            check = QCheckBox(permission_name(code))
            self.plugin_checks[code] = check
            controls.addWidget(check)
        controls.addStretch()
        self.plugin_enable = button(tr("Apply access", "اعمال دسترسی"), self.grant_plugin, "primary")
        self.plugin_off = button(tr("Disable", "غیرفعال کردن"), self.disable_plugin)
        controls.addLayout(row(self.plugin_enable, self.plugin_off))
        split.addWidget(box, 4)
        page.addLayout(split, 1)
        self.plugin_note = label("", "tiny")
        self.plugin_note.setWordWrap(True)
        page.addWidget(self.plugin_note)
        self.reload_plugins()

    def reload_plugins(self, ident=""):
        picker = self.plugin_picker
        picker.blockSignals(True)
        picker.clear()
        for pack in self.plugins.packs.values():
            picker.addItem(f"{pack.title}    •    v{pack.version}", pack.id)
        picker.setCurrentIndex(max(0, picker.findData(ident)))
        picker.blockSignals(False)
        self.plugin_selected()

    def plugin_selected(self, *_):
        ident = self.plugin_picker.currentData()
        pack = self.plugins.packs.get(ident)
        self.plugin_commands.clear()
        selected = self.plugins.grants.get(ident, ())
        for code, check in self.plugin_checks.items():
            check.setVisible(bool(pack and code in pack.permissions))
            check.setChecked(code in selected)
        self.plugin_enable.setEnabled(bool(pack and self.plugins.available))
        self.plugin_off.setEnabled(bool(selected))
        self.plugin_remove.setVisible(bool(pack and not pack.bundled))
        self.plugin_remove.setEnabled(self.plugins.available)
        self.plugin_insert.setEnabled(bool(pack))
        self.plugin_id.setText(ident or "")
        self.plugin_state.setText(tr("Enabled", "فعال") if selected else tr("Disabled", "غیرفعال"))
        self.plugin_note.setText(tr(
            "Select permissions and apply. Commands are inserted for review. Importing a new version clears its permissions.",
            "دسترسی‌ها را انتخاب و اعمال کن. فرمان برای بررسی به دستیار منتقل می‌شود. با تغییر نسخه باید دوباره مجوز بدهی."))
        if self.plugins.issues:
            self.plugin_note.setText(tr("Some plugins or permissions could not be loaded. Other commands still work.",
                                        "بعضی افزونه‌ها یا مجوزها بارگیری نشدند. بقیهٔ فرمان‌ها در دسترس‌اند."))
        if not pack:
            return
        for cmd in pack.commands:
            phrase = example_phrase(cmd)
            access = tr("Allowed", "مجاز") if cmd.permission in selected else tr("Off", "خاموش")
            operation = {"time": tr("Time", "ساعت"), "date": tr("Date", "تاریخ")}.get(
                cmd.action, permission_name(cmd.permission))
            detail = operation + "   •   " + access
            item = QListWidgetItem(phrase + "\n" + detail + ("\n" + cmd.value if cmd.value else ""))
            item.setData(Qt.UserRole, (phrase, cmd.permission))
            item.setToolTip("<p>" + "<br>".join(map(escape, (*cmd.phrases, cmd.value))) + "</p>")
            self.plugin_commands.addItem(item)
        self.plugin_commands.setCurrentRow(0)

    def grant_plugin(self):
        ident = self.plugin_picker.currentData()
        pack = self.plugins.packs[ident]
        grants = {code for code in pack.permissions if self.plugin_checks[code].isChecked()}
        if not grants:
            self.disable_plugin()
            return
        message = f"{pack.title}  •  {pack.version}\n{ident}\n\n" + "\n".join(map(permission_name, sorted(grants)))
        if not ask(self, tr("Allow selected permissions?", "دسترسی‌های انتخابی فعال شوند؟"), message):
            self.plugin_selected()
            return
        try:
            self.plugins.configure(ident, grants)
            self.plugin_selected()
        except plugins.Rejected as error:
            self.plugin_selected()
            self.plugin_note.setText(str(error))

    def disable_plugin(self):
        try:
            self.plugins.configure(self.plugin_picker.currentData(), ())
            self.plugin_selected()
        except plugins.Rejected as error:
            self.plugin_note.setText(str(error))

    def import_plugin(self):
        file, _ = QFileDialog.getOpenFileName(self, tr("Choose a plugin", "انتخاب افزونه"), "", "JSON (*.json)")
        if not file:
            return
        try:
            pack = plugins.from_file(file)
            previous = self.plugins.packs.get(pack.id)
            source = f"{previous.version} → " if previous else ""
            info = tr("Starts disabled. Existing grants will be cleared.", "در شروع خاموش است. دسترسی‌های قبلی پاک می‌شوند.")
            if not ask(self, tr("Install plugin?", "افزونه نصب شود؟"),
                       f"{pack.name}   •   {source}{pack.version}\n{pack.id}\n{', '.join(pack.permissions)}\n\n{info}"):
                return
            self.plugins.install(pack)
            self.reload_plugins(pack.id)
        except plugins.Rejected as error:
            self.plugin_note.setText(str(error))
        except OSError:
            self.plugin_note.setText(tr("Cannot read this file.", "خواندن فایل ممکن نیست."))

    def remove_plugin(self):
        ident = self.plugin_picker.currentData()
        pack = self.plugins.packs[ident]
        if not pack.bundled and ask(self, tr("Remove plugin and grants?", "افزونه و مجوزهایش حذف شوند؟"), ident):
            try:
                self.plugins.remove(ident)
                self.reload_plugins()
            except plugins.Rejected as error:
                self.plugin_note.setText(str(error))

    def insert_plugin(self, *_):
        item = self.plugin_commands.currentItem()
        if not item or self.asleep:
            return
        phrase, required = item.data(Qt.UserRole)
        if required not in self.plugins.grants.get(self.plugin_picker.currentData(), ()):
            self.plugin_note.setText(tr("First allow this permission and apply.", "اول دسترسی این فرمان را انتخاب و اعمال کن."))
            return
        planned = self.planner.plan(phrase)
        if planned.kind != "plugin" or planned.label != key(phrase).partition(" ")[2]:
            self.plugin_note.setText(tr("An existing command uses this phrase.", "فرمان دیگری از این عبارت استفاده می‌کند."))
            return
        if self.entry.text() and not ask(self, tr("Replace current draft?", "متن فعلی جایگزین شود؟"), phrase):
            return
        self.go(0)
        self.example(phrase)

    def run_plugin(self, phrase):
        try:
            pack, command = self.plugins.resolve(phrase)
            if command.action == "link":
                if not ask(self, tr("Open this link?", "لینک باز شود؟"), f"{pack.id}\n{command.value}"):
                    return
                if self.asleep or self.exiting or (pack, command) != self.plugins.resolve(phrase):
                    return
                self.dispatch(Action("web", pack.title, command.value), self.memory.settings()["browser"])
                result = tr("Link sent to browser.", "لینک به مرورگر فرستاده شد.")
            else:
                result = plugins.answer(command)
            self.entry.clear()
            self.say(result)
        except plugins.Rejected as error:
            self.say(str(error), True)
        except (OSError, ValueError):
            self.say(tr("Plugin action failed.", "فرمان افزونه اجرا نشد."), True)
