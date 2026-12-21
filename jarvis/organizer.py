"""Reminder inbox, notes, privacy controls and local backup management."""
from datetime import datetime, timedelta
from pathlib import Path
import sqlite3

from PySide6.QtCore import QDateTime, QTimer, Qt
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDateTimeEdit, QFileDialog, QInputDialog, QListWidget,
    QListWidgetItem, QMessageBox, QTabWidget, QVBoxLayout, QWidget,
)

from .language import tr
from .schedule import parse, local_time
from .widgets import ask, button, combo, label, line, row


def selected(view):
    item = view.currentItem()
    return item.data(Qt.UserRole) if item else None


def add(view, text, data):
    item = QListWidgetItem(text)
    item.setData(Qt.UserRole, data)
    view.addItem(item)


def clock(text):
    return (text or "").replace("T", " ")[:16]


class Organizer:
    def organizer(self, layout):
        self.alert = button("", self.open_inbox, "alert")
        self.alert.hide()
        layout.addWidget(self.alert)
        self.book = QTabWidget()
        self.page().addWidget(self.book)
        self.reminder_page()
        self.notes_page()
        self.activity_page()
        self.data_page()
        self.book.currentChanged.connect(self.refresh_book)
        self.due_timer = QTimer(self, interval=10000)
        self.due_timer.timeout.connect(self.poll)
        self.due_timer.start()
        self.prune_timer = QTimer(self, interval=3600000)
        self.prune_timer.timeout.connect(self.cleanup)
        self.prune_timer.start()
        self.poll(first=True)

    def book_page(self, title):
        page = QWidget()
        self.book.addTab(page, title)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(14, 16, 14, 14)
        layout.setSpacing(12)
        return layout

    def refresh_book(self, *_):
        self.refresh_reminders()
        self.refresh_notes()
        self.refresh_activity()

    def open_inbox(self):
        self.show_main()
        self.go(5)
        self.book.setCurrentIndex(0)

    def reminder_page(self):
        page = self.book_page(tr("Reminders", "یادآورها"))
        self.subject = line(tr("What should I remind you about?", "چی رو یادت بندازم؟"))
        self.subject.setMaxLength(300)
        self.when = QDateTimeEdit()
        self.when.setDisplayFormat("yyyy-MM-dd   HH:mm:ss")
        self.when.setLayoutDirection(Qt.LeftToRight)
        self.when.setCalendarPopup(True)
        self.when.setMinimumWidth(225)
        self.repeat = combo([("once", tr("Once", "یک بار")), ("daily", tr("Daily", "روزانه")),
                             ("weekly", tr("Weekly", "هفتگی"))])
        self.save_time = button("", self.save_reminder, "primary")
        page.addLayout(row(self.subject, button(tr("New", "جدید"), self.reset_reminder)))
        page.addLayout(row(self.when, self.repeat, None, self.save_time))
        self.reminder_hint = label("", "tiny")
        page.addWidget(self.reminder_hint)
        self.inbox = QListWidget()
        self.inbox.itemDoubleClicked.connect(self.edit_reminder)
        page.addWidget(self.inbox, 1)
        self.done = button(tr("Done", "انجام شد"), self.finish_reminder)
        self.snooze = button(tr("Snooze 10 min", "۱۰ دقیقه بعد"), lambda: self.finish_reminder(True))
        self.edit_time = button(tr("Edit", "ویرایش"), self.edit_reminder)
        self.drop_time = button(tr("Delete", "حذف"), lambda: self.delete_row(self.inbox, "reminders"), "danger")
        self.inbox.currentRowChanged.connect(self.inbox_buttons)
        page.addLayout(row(self.done, self.snooze, None, self.edit_time, self.drop_time))
        self.reset_reminder()

    def reset_reminder(self):
        self.edit_id = None
        self.subject.clear()
        self.repeat.setCurrentIndex(0)
        self.when.setDateTime(QDateTime.currentDateTime().addSecs(600))
        self.save_time.setText(tr("Add reminder", "ثبت یادآور"))
        self.reminder_hint.setText(tr("Local time • Missed reminders appear on the next launch.",
                                      "زمان محلی • یادآورهای عقب‌افتاده در اجرای بعدی نمایش داده می‌شوند."))

    def draft(self, text):
        try:
            draft = parse(text)
        except ValueError as exc:
            self.say(str(exc), True)
            return
        when = draft.when
        if draft.ambiguous:
            options = [tr("AM", "صبح"), tr("PM", "بعدازظهر")]
            choice, ok = QInputDialog.getItem(self, tr("Choose time", "انتخاب زمان"),
                                              tr("AM or PM?", "صبح یا بعدازظهر؟"), options, 0, False)
            if not ok:
                return
            hour = when.hour % 12 + 12 * options.index(choice)
            when = local_time(datetime.now(), hour, when.minute, draft.tomorrow)
        self.open_inbox()
        self.reset_reminder()
        self.subject.setText(draft.text)
        if when:
            self.when.setDateTime(QDateTime(when))
        elif draft.tomorrow:
            self.when.setDateTime(QDateTime.currentDateTime().addDays(1))
        self.repeat.setCurrentIndex(self.repeat.findData(draft.repeat))
        self.reminder_hint.setText(tr("Draft • Check the title and local time, then click Add reminder.",
                                      "پیش‌نویس • عنوان و زمان محلی را بررسی کن و «ثبت یادآور» را بزن."))
        if not when:
            self.reminder_hint.setText(tr("Choose the local date and time before saving.",
                                          "پیش از ثبت، تاریخ و زمان محلی را انتخاب کن."))
        self.subject.setFocus()
        self.entry.clear()

    def save_reminder(self):
        when = self.when.dateTime().toPython().replace(tzinfo=None)
        if when <= datetime.now():
            self.reminder_hint.setText(tr("Choose a future date and time.", "زمانی در آینده انتخاب کن."))
            return
        try:
            self.memory.schedule(self.subject.text(), when, self.repeat.currentData(), self.edit_id)
        except ValueError as exc:
            self.reminder_hint.setText(str(exc))
            return
        self.reset_reminder()
        self.refresh_reminders()
        self.reminder_hint.setText(tr("Saved for ", "ذخیره شد برای ") + when.strftime("%Y-%m-%d %H:%M"))

    def edit_reminder(self, *_):
        record = selected(self.inbox)
        if not record:
            return
        ident, title, due, repeat, pending, snooze = record
        self.edit_id = ident
        self.subject.setText(title)
        self.repeat.setCurrentIndex(self.repeat.findData(repeat))
        when = datetime.fromisoformat(snooze or due) if snooze or due else datetime.now() + timedelta(minutes=10)
        self.when.setDateTime(QDateTime(when))
        self.save_time.setText(tr("Save changes", "ذخیره تغییرات"))
        self.reminder_hint.setText(tr("Saving will replace this schedule.", "ذخیره، زمان‌بندی قبلی را جایگزین می‌کند."))

    def inbox_buttons(self, *_):
        record = selected(self.inbox)
        for widget in (self.done, self.snooze):
            widget.setEnabled(bool(record and record[4]))
        for widget in (self.edit_time, self.drop_time):
            widget.setEnabled(bool(record))

    def refresh_reminders(self):
        old = selected(self.inbox)
        self.inbox.clear()
        count = 0
        for record in self.memory.reminders():
            ident, title, due, repeat, pending, snooze = record
            tag = self.repeat.itemText(self.repeat.findData(repeat))
            if pending:
                count += 1
                tag = tr("Due", "رسیده") + " • " + tag
            elif snooze:
                tag = tr("Snoozed", "معوق") + " • " + tag
            add(self.inbox, f"{clock(pending or snooze or due)}    ·    {tag}    ·    {title}", record)
            if old and old[0] == ident:
                self.inbox.setCurrentRow(self.inbox.count() - 1)
        if self.inbox.currentRow() < 0 and self.inbox.count():
            self.inbox.setCurrentRow(0)
        self.inbox_buttons()
        self.alert.setText(tr(f"Reminders due: {count}   •   Open inbox", f"یادآورهای رسیده‌ • {count}   |   نمایش"))
        self.alert.setVisible(count > 0)
        return count

    def poll(self, first=False):
        fired = self.memory.check_due()
        if not fired and not first:
            return
        count = self.refresh_reminders()
        if self.pages.currentIndex() == 8:
            self.refresh_dashboard()
        if count:
            title = tr("Reminder", "یادآور")
            body = tr(f"{count} due. Open Jarvis to review.", f"{count} یادآور رسیده. جارویس رو باز کن.")
            if self.tray is not None:
                self.tray.showMessage(title, body)
            elif not first and self.mini.isVisible():
                self.show_main()
            if not first:
                QApplication.alert(self)

    def finish_reminder(self, later=False):
        record = selected(self.inbox)
        if record and record[4]:
            self.memory.acknowledge(record[0], later)
            if self.edit_id == record[0]:
                self.reset_reminder()
            self.refresh_reminders()

    def notes_page(self):
        page = self.book_page(tr("Notes", "یادداشت‌ها"))
        page.addWidget(label(tr("Private notes on this device", "یادداشت‌های شخصی این دستگاه"), "hello"))
        self.note_input = line(tr("Add a note or edit a selected entry", "یادداشت جدید یا ویرایش مورد انتخاب شده"))
        self.note_input.setMaxLength(1000)
        self.note_input.returnPressed.connect(self.save_note)
        self.note_save = button("", self.save_note, "primary")
        page.addLayout(row(self.note_input, self.note_save, button(tr("New", "جدید"), self.reset_note)))
        self.notebook = QListWidget()
        self.notebook.setWordWrap(True)
        self.notebook.itemDoubleClicked.connect(self.edit_note)
        page.addWidget(self.notebook, 1)
        page.addLayout(row(button(tr("Edit", "ویرایش"), self.edit_note), None,
                           button(tr("Delete", "حذف"), lambda: self.delete_row(self.notebook, "notes"), "danger")))
        self.reset_note()

    def reset_note(self):
        self.note_input.clear()
        self.note_save.setText(tr("Add note", "ثبت یادداشت"))
        self.note_id = None

    def edit_note(self, *_):
        record = selected(self.notebook)
        if record:
            self.note_id = record[0]
            self.note_input.setText(record[1])
            self.note_save.setText(tr("Save changes", "ذخیره تغییرات"))

    def save_note(self):
        if self.note_input.text().strip():
            self.memory.note(self.note_input.text(), self.note_id)
            self.reset_note()
            self.refresh_notes()

    def refresh_notes(self):
        self.notebook.clear()
        for record in self.memory.notes():
            add(self.notebook, record[1], record)

    def delete_row(self, view, table):
        record = selected(view)
        if record and ask(self, tr("Delete", "حذف"), tr("Delete this item?", "این مورد حذف بشه؟")):
            self.memory.forget(table, record[0])
            if table == "reminders" and self.edit_id == record[0]:
                self.reset_reminder()
            if table == "notes" and self.note_id == record[0]:
                self.reset_note()
            self.refresh_book()

    def activity_page(self):
        page = self.book_page(tr("History", "تاریخچه"))
        prefs = self.memory.settings()
        self.logging = QCheckBox(tr("Remember launches and routines", "ثبت نام برنامه‌ها و روال‌ها"))
        self.logging.setChecked(prefs["history"] == "yes")
        self.habits = QCheckBox(tr("Suggest frequent actions", "پیشنهاد کارهای پرتکرار"))
        self.habits.setChecked(prefs["habits"] == "yes")
        self.habits.setEnabled(self.logging.isChecked())
        self.logging.toggled.connect(self.habits.setEnabled)
        self.retention = combo([(str(n), tr(f"{n} days", f"{n} روز")) for n in (1, 7, 30, 90)])
        self.retention.setCurrentIndex(self.retention.findData(prefs["retention"]))
        page.addLayout(row(self.logging, self.habits, None, self.retention,
                           button(tr("Apply", "اعمال"), self.save_history, "primary")))
        page.addWidget(label(tr("Last 300 names only. No raw commands or queries. Changing retention can delete older entries.",
                                "۳۰۰ نام آخر، بدون متن خام دستور و جست‌وجو. تغییر مدت نگهداری ممکن است موارد قدیمی را حذف کند."), "tiny"))
        self.recent = QListWidget()
        page.addWidget(self.recent, 1)
        page.addLayout(row(button(tr("Forget selected", "فراموشی انتخاب‌شده"),
                                  lambda: self.delete_row(self.recent, "activity")), None,
                           button(tr("Clear history", "پاک کردن تاریخچه"), self.wipe, "danger")))
        self.frequent = combo([])
        self.fill = button(tr("Copy to command bar", "انتقال به کادر دستور"), self.use_hint)
        page.addLayout(row(label(tr("Suggestions", "پیشنهادها"), "tiny"), self.frequent, None, self.fill))

    def cleanup(self):
        self.memory.prune()
        self.refresh_activity()

    def save_history(self):
        if int(self.retention.currentData()) < int(self.memory.settings()["retention"]):
            if not ask(self, tr("Shorter history", "کاهش زمان نگهداری"),
                       tr("Delete entries older than the selected period?", "موارد قدیمی‌تر از مدت انتخاب شده حذف بشن؟")):
                return
        self.memory.save(history="yes" if self.logging.isChecked() else "no",
                         habits="yes" if self.habits.isChecked() and self.logging.isChecked() else "no",
                         retention=self.retention.currentData())
        self.cleanup()

    def refresh_activity(self):
        self.recent.clear()
        for record in self.memory.history_rows():
            add(self.recent, clock(record[2]) + "    ·    " + record[1], record)
        self.frequent.clear()
        for name, count in self.memory.suggestions():
            self.frequent.addItem(f"{name}    × {count}", name)
        self.fill.setEnabled(self.frequent.count() > 0)
        if not self.frequent.count():
            self.frequent.addItem(tr("No suggestions yet", "هنوز پیشنهادی نیست"), "")

    def use_hint(self):
        if self.frequent.currentData():
            self.go(0)
            self.example(self.frequent.currentData())

    def wipe(self):
        if ask(self, tr("Clear history", "پاک کردن تاریخچه"),
               tr("Delete all recorded launches and suggestions?", "همهٔ تاریخچه و پیشنهادها پاک بشن؟")):
            self.memory.clear_history()
            self.refresh_activity()

    def data_page(self):
        page = self.book_page(tr("Backups", "پشتیبان"))
        page.addWidget(label(tr("Local profile", "پروفایل محلی"), "hello"))
        for text in [tr("Backups include settings, shortcuts, routines, reminders, notes and any retained history.",
                        "پشتیبان شامل تنظیمات، میانبرها، روال‌ها، یادآورها، یادداشت‌ها و تاریخچهٔ نگهداری‌شده است."),
                     tr("The file is not encrypted. Store it privately outside Git. Only restore a backup you trust.",
                        "فایل رمزگذاری نشده است. آن را بیرون از گیت نگه دار و فقط فایل مورد اعتماد را بازیابی کن."),
                     tr("Restore keeps your current language, permissions and recording choices. Jarvis will close afterward.",
                        "بازیابی، زبان، مجوزها و انتخاب فعلی ثبت تاریخچه را حفظ می‌کند. بعد از آن جارویس بسته می‌شود.")]:
            hint = label(text)
            hint.setWordWrap(True)
            page.addWidget(hint)
        page.addStretch()
        backup = button(tr("Save backup", "ذخیره پشتیبان"), self.export_profile, "primary")
        restore = button(tr("Restore…", "بازیابی…"), self.import_profile)
        backup.setEnabled(not self.demo)
        restore.setEnabled(not self.demo)
        page.addLayout(row(backup, restore, None))

    def export_profile(self):
        name = datetime.now().strftime("Jarvis-%Y%m%d-%H%M%S.sqlite3")
        path = QFileDialog.getSaveFileName(self, tr("New backup", "پشتیبان جدید"), str(Path.home() / name),
                                           "SQLite (*.sqlite3)")[0]
        if path:
            try:
                self.memory.backup(path)
                QMessageBox.information(self, "Jarvis", tr("Backup saved.", "پشتیبان ذخیره شد."))
            except (OSError, ValueError, sqlite3.Error) as exc:
                QMessageBox.warning(self, "Jarvis", str(exc))

    def import_profile(self):
        if self.active:
            QMessageBox.warning(self, "Jarvis", tr("Stop the routine first.", "اول روال را متوقف کن."))
            return
        path = QFileDialog.getOpenFileName(self, tr("Choose a trusted backup", "انتخاب پشتیبان معتبر"),
                                           str(Path.home()), "SQLite (*.sqlite3)")[0]
        if not path or not ask(self, tr("Restore profile", "بازیابی پروفایل"),
                               tr("Replace local data and close Jarvis? A safety copy will be saved.",
                                  "اطلاعات جایگزین و جارویس بسته بشه؟ یک نسخه از اطلاعات فعلی نگه داشته می‌شه.")):
            return
        try:
            old = self.memory.restore(path)
        except (OSError, ValueError, sqlite3.Error, RecursionError) as exc:
            QMessageBox.warning(self, "Jarvis", str(exc))
            return
        self.due_timer.stop()
        self.prune_timer.stop()
        QMessageBox.information(self, "Jarvis", tr("Reopen Jarvis. Previous profile saved at:\n",
                                                   "جارویس را دوباره باز کن. پشتیبان قبلی در مسیر زیر ذخیره شد.\n") + str(old))
        self.close()
