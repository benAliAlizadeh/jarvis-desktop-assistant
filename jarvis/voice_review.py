"""Local review of failed voice inputs. Only explicit corrections become speech rules."""
import sqlite3
from time import time_ns

from PySide6.QtWidgets import QCheckBox, QComboBox, QFormLayout, QLineEdit

from . import voice_config as config
from .language import tr
from .widgets import ask, button, label, row


REASONS = {
    "unmatched": ("Unknown command", "فرمان ناشناخته"),
    "uncertain": ("Uncertain transcript", "برداشت نامطمئن"),
    "unclear": ("Unclear speech", "گفتار نامفهوم"),
    "short": ("Too short", "صدای خیلی کوتاه"),
    "silent": ("No input", "بدون سیگنال"),
    "weak": ("Low input", "صدای ضعیف"),
    "clipped": ("Input overloaded", "اشباع صدا"),
    "incomplete": ("Incomplete recording", "صدای ناقص"),
    "device": ("Microphone or recognizer error", "خطای میکروفن یا مدل"),
}


class VoiceReview:
    def __init__(self, owner, layout):
        self.owner = owner
        self.db = None
        profile = owner.memory.path
        self.path = profile.with_suffix(".voice-review.sqlite3") if profile else None
        self.enabled = QCheckBox(tr("Keep the last 100 distinct recognition problems on this device",
                                    "نگهداری ۱۰۰ خطای شنیدن اخیر روی این دستگاه"))
        self.enabled.setChecked(owner.voice_prefs.get("voice_review_log") == "yes")
        self.enabled.toggled.connect(self.toggle)
        layout.addWidget(self.enabled)
        self.entries = QComboBox()
        self.entries.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.entries.currentIndexChanged.connect(self.select)
        layout.addWidget(self.entries)
        form = QFormLayout()
        self.heard, self.meant = QLineEdit(), QLineEdit()
        self.heard.setPlaceholderText(tr("Heard word or phrase", "واژه یا عبارت شنیده‌شده"))
        self.meant.setPlaceholderText(tr("What you meant", "چیزی که واقعاً گفتی"))
        form.addRow(tr("Heard", "شنیده‌شده"), self.heard)
        form.addRow(tr("Correction", "شکل درست"), self.meant)
        layout.addLayout(form)
        self.learn = button(tr("Save correction", "ثبت اصلاح"), self.apply, "primary")
        self.clear = button(tr("Clear list", "پاک کردن فهرست"), self.clear_log)
        layout.addLayout(row(self.learn, None, self.clear))
        self.status = label("", "tiny")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        layout.addStretch()
        self.reload()

    def connect(self):
        if self.db is None:
            self.db = sqlite3.connect(self.path or ":memory:", timeout=1)
            self.db.execute("""CREATE TABLE IF NOT EXISTS issues(
                heard TEXT, reason TEXT, model TEXT, lang TEXT, hits INTEGER, latest INTEGER,
                UNIQUE(heard, reason, model, lang))""")
        return self.db

    def toggle(self, on):
        self.owner.memory.save(voice_review_log="yes" if on else "no")
        self.owner.voice_prefs["voice_review_log"] = "yes" if on else "no"

    def failure(self):
        self.status.setText(tr("Could not access the local error list.", "دسترسی به فهرست محلی خطاها ممکن نشد."))

    def record(self, text, reason):
        if not self.enabled.isChecked() or reason not in REASONS:
            return
        model, lang = self.owner.v_model.currentData(), self.owner.v_lang.currentData()
        try:
            with self.connect() as db:
                db.execute("""INSERT INTO issues VALUES (?,?,?,?,1,?)
                    ON CONFLICT(heard,reason,model,lang) DO UPDATE SET hits=hits+1,latest=excluded.latest""",
                           (text.strip()[:500], reason, model, lang, time_ns()))
                db.execute("DELETE FROM issues WHERE rowid IN (SELECT rowid FROM issues ORDER BY latest DESC LIMIT -1 OFFSET 100)")
            self.reload()
        except sqlite3.Error:
            self.failure()

    def reload(self):
        old = self.entries.currentData()
        rows = []
        try:
            if self.db is not None or (self.path and self.path.exists()):
                rows = self.connect().execute("SELECT rowid,heard,reason,model,lang,hits FROM issues ORDER BY latest DESC").fetchall()
        except sqlite3.Error:
            self.failure()
            return
        self.entries.blockSignals(True)
        self.entries.clear()
        for ident, text, reason, model, lang, hits in rows:
            caption = tr(*REASONS[reason]) + f" ×{hits}  ·  {model} / {lang}"
            self.entries.addItem(f"{caption}  ·  {text}" if text else caption, (ident, text))
        index = next((i for i in range(len(rows)) if self.entries.itemData(i) == old), 0)
        self.entries.setCurrentIndex(index)
        self.entries.blockSignals(False)
        if not rows or old != self.entries.currentData():
            self.select()
        self.clear.setEnabled(bool(rows))
        if not rows:
            self.status.setText(tr("No recognition problems recorded yet.", "هنوز خطایی ثبت نشده است."))

    def select(self, *_):
        item = self.entries.currentData()
        text = item[1] if item else ""
        self.heard.setText(text.strip(" .!،。"))
        self.meant.clear()
        can_edit = bool(text) and not config.protected_speech(text)
        for widget in (self.heard, self.meant, self.learn):
            widget.setEnabled(can_edit)
        self.status.setText(tr("Choose the mistaken word or the whole phrase.", "واژهٔ اشتباه یا کل عبارت را اصلاح کن.")
                            if can_edit else tr("No correctable command in this entry.", "این مورد متن فرمان قابل اصلاح ندارد."))

    def apply(self):
        item = self.entries.currentData()
        if not item or not self.learn.isEnabled():
            return
        left, right = self.heard.text().strip(), self.meant.text().strip()
        try:
            saved = self.owner.memory.settings().get("voice_rules", "")
            rules = config.add_correction(saved, item[1], left, right)
            draft = config.add_correction(self.owner.v_rules.toPlainText(), item[1], left, right)
            self.owner.memory.save(voice_rules=rules)
            self.owner.voice_prefs["voice_rules"] = rules
            self.owner.v_rules.setPlainText(draft)
            with self.connect() as db:
                db.execute("DELETE FROM issues WHERE rowid=?", (item[0],))
        except ValueError:
            self.status.setText(tr("Use a word or phrase from the transcript and its correction (1–60 characters, up to 24 rules).",
                                   "یک واژه یا عبارت از متن شنیده‌شده و شکل درستش را بنویس (۱ تا ۶۰ نویسه، حداکثر ۲۴ قاعده)."))
            return
        except sqlite3.Error:
            self.failure()
            return
        self.reload()
        self.owner.invalidate_voice()
        self.status.setText(tr("Saved. You can edit this rule in Corrections.", "ثبت شد. قاعده در «اصلاح نام‌ها» قابل ویرایش است."))

    def clear_log(self):
        if not ask(self.owner, tr("Clear recognition problems?", "فهرست خطاهای شنیدن پاک شود؟"),
                   tr("Saved correction rules stay available.", "اصلاح‌هایی که ثبت کرده‌ای باقی می‌مانند.")):
            return
        try:
            with self.connect() as db:
                db.execute("DELETE FROM issues")
            self.reload()
        except sqlite3.Error:
            self.failure()

    def close(self):
        if self.db is not None:
            self.db.close()
            self.db = None
