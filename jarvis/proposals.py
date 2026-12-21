"""Prepare a local preview. Only the explicit confirmation button executes it."""
from PySide6.QtWidgets import QFrame, QInputDialog, QPlainTextEdit, QVBoxLayout

from .commands import Action, key, search, strip_request
from .intents import APP_NAMES, PLAYERS, intent_body
from .language import tr
from .voice_ui import input_turn
from .widgets import button, label, row


class Proposals:
    def proposal_card(self):
        self.proposal = None
        self.review_card = QFrame(objectName="box")
        layout = QVBoxLayout(self.review_card)
        self.review_title = label("", "answer")
        self.review_title.setWordWrap(True)
        self.preview_target = QPlainTextEdit()
        self.preview_target.setReadOnly(True)
        self.preview_target.setMinimumHeight(45)
        self.preview_target.setMaximumHeight(95)
        layout.addWidget(self.review_title)
        layout.addWidget(self.preview_target)
        self.approve = button(tr("Confirm", "تأیید و اجرا"), self.confirm_proposal, "primary")
        self.learn = button(tr("Save as shortcut", "ثبت میانبر"), self.learn_proposal)
        self.reject = button(tr("Cancel", "لغو"), self.dismiss_proposal)
        layout.addLayout(row(self.approve, self.reject, None, self.learn))
        self.cards.addWidget(self.review_card)

    def cancel_suggestion(self, *_):
        if getattr(self, "ai", None) and self.ai.operation == "intent":
            self.cancel_chat()
        self.dismiss_proposal()

    def dismiss_proposal(self):
        if self.proposal is None:
            return
        self.proposal = None
        self.preview_target.clear()
        if self.cards.currentWidget() is self.review_card:
            self.cards.setCurrentIndex(0)
        self.stop_playback()
        self.last_reply = ""
        self.refresh_playback()
        self.update_controls()

    @input_turn
    def suggest_command(self):
        text = self.entry.text().strip()
        if not self.chat_enabled or self.question or self.proposal or self.active or self.demo:
            return
        if not text or len(text) > 500:
            self.ai_notice(tr("Enter a request up to 500 characters.", "درخواستی تا ۵۰۰ نویسه بنویس."))
            return
        action = self.planner.plan(text)
        if action.kind == "proposal":
            self.offer(action.label, text, self.voice_turn)
        elif action.kind != "unknown":
            self.ai_notice(tr("Recognized command. Use Run.", "فرمان شناخته شد. برای اجرای آن «اجرا» را بزن."))
        elif self.has_model():
            self.dismiss_proposal()
            self.stop_playback()
            self.question, self.chat_voice = text, self.voice_turn
            self.ai_notice(tr("Finding a suggestion…", "بررسی فرمان پیشنهادی…"))
            self.ai.start("intent", self.model, intent_body(self.model, text, self.keep.currentData()))
            self.update_controls()

    def offered_app(self, names):
        for name in names:
            app = self.planner.apps.get(name)
            if app and app.kind in ("exe", "store", "link"):
                return app
        return None

    def offer(self, code, raw, spoken=False):
        if self.entry.text().strip() != raw or self.active or self.pages.currentIndex() != 0:
            return
        self.dismiss_proposal()
        action = None
        if code in APP_NAMES:
            action = self.offered_app(APP_NAMES[code])
        elif code == "movie":
            players = []
            for name in PLAYERS:
                app = self.offered_app((name,))
                if app and app not in players:
                    players.append(app)
            items = [f"{i+1}. {app.label}" for i, app in enumerate(players)]
            items.append(tr("Search YouTube", "جست‌وجو در یوتیوب"))
            choice, ok = QInputDialog.getItem(self, tr("Watch a movie", "تماشای فیلم"),
                                             tr("Choose a player", "کدام پخش‌کننده؟"), items, 0, False)
            if not ok:
                return
            if choice != items[-1]:
                action = players[items.index(choice)]
        if code == "music" or (code == "movie" and action is None):
            term, ok = QInputDialog.getText(self, "YouTube", tr("Song or artist?", "نام آهنگ یا خواننده؟")
                                            if code == "music" else tr("Movie title?", "اسم فیلم؟"))
            if not ok or not term.strip() or len(term) > 200:
                return
            action = search(term.strip(), "youtube")
        elif code == "reminder":
            action = Action("reminder", tr("Draft a reminder", "ساخت پیش‌نویس یادآور"), strip_request(raw, self.memory.settings()))
        elif code in ("volume_down", "volume_up"):
            action = Action("down", tr("Lower system volume", "کم کردن صدای سیستم")) if code == "volume_down" else Action(
                "up", tr("Raise system volume", "زیاد کردن صدای سیستم"))
        elif code == "status":
            action = Action("status", tr("Show CPU and RAM", "گزارش پردازنده و حافظه"))
        if action is None:
            self.say(tr("No matching installed app. Check Shortcuts.", "برنامهٔ مناسب پیدا نشد. میانبرها را بررسی کن.")
                     if code in APP_NAMES else tr("No matching action. Please be more specific.",
                                                   "فرمان مشخصی پیدا نکردم. درخواستت را دقیق‌تر بگو."), True)
            return
        if (self.entry.text().strip() != raw or self.active or self.pages.currentIndex() != 0
                or not self.isVisible() or self.isMinimized() or self.question):
            return
        self.proposal = (raw, action, spoken)
        self.review_title.setText(tr("Suggested action • ", "فرمان پیشنهادی • ") + action.label)
        self.preview_target.setPlainText(action.target or action.label)
        self.learn.setVisible(action.kind in ("exe", "link", "store") and len(raw) <= 80)
        self.cards.setCurrentWidget(self.review_card)
        self.update_controls()
        self.reject.setFocus()
        prompt = tr(f"{action.label}. Confirm this suggestion?", f"{action.label}، تأیید می‌کنی؟")
        self.voice_reply(prompt, from_voice=spoken)

    def reviewed_proposal(self):
        if not self.proposal or self.active or self.question or self.cards.currentWidget() is not self.review_card:
            return
        raw, action, spoken = self.proposal
        self.dismiss_proposal()
        if raw != self.entry.text().strip() or self.pages.currentIndex() != 0 or not self.isVisible():
            return
        if action.kind in ("exe", "link", "store") and action not in self.planner.apps.values():
            self.say(tr("App list changed. Try again.", "فهرست برنامه‌ها عوض شد. دوباره امتحان کن."), True)
            return
        return raw, action, spoken

    def learn_proposal(self):
        result = self.reviewed_proposal()
        if not result:
            return
        raw, action, _ = result
        if action.kind not in ("exe", "store", "link") or self.planner.resolve(action.label) != action:
            self.say(tr("Use Shortcuts to select a unique destination.", "در بخش میانبرها مقصد را انتخاب کن."), True)
            return
        if len(raw) > 80 or key(strip_request(raw, self.memory.settings())) == key(action.label):
            return
        self.go(1)
        self.kind.setCurrentIndex(self.kind.findData("alias"))
        self.alias.setText(strip_request(raw, self.memory.settings()))
        self.target.setText(action.label)
        self.save_shortcut(taught=True)

    @input_turn
    def confirm_proposal(self):
        result = self.reviewed_proposal()
        if not result:
            return
        _, action, _ = result
        if action.kind == "reminder":
            self.draft(action.target)
        elif action.kind == "status":
            self.entry.clear()
            self.show_stats()
        elif action.kind in ("up", "down"):
            self.run_control(action)
        elif action.kind in ("exe", "store", "link", "search"):
            self.launch_reviewed(action, self.memory.settings())
