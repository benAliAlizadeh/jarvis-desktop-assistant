"""Persistent local reservations, independent of chat history and profile restores."""
from dataclasses import dataclass
from datetime import date
import re
import sqlite3

from .cloud_api import Blocked, OUTPUT, Profile, TASKS, payload
from .language import tr

UNIT = 1000000
MAXIMUM = 1000000 * UNIT


def dollars(text):
    """Parse decimal USD directly into integer microdollars."""
    text = text.strip().translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩٫", "01234567890123456789."))
    if re.fullmatch(r"[0-9]{1,7}(?:\.[0-9]{1,6})?", text):
        whole, _, fraction = text.partition(".")
        value = int(whole) * UNIT + int(fraction.ljust(6, "0"))
        if 0 < value <= MAXIMUM:
            return value
    raise Blocked(tr("Enter positive USD values with up to six decimal places.",
                     "مبلغ دلاری مثبت با حداکثر شش رقم اعشار وارد کن."))


def money(value):
    return f"{value // UNIT}.{value % UNIT:06d}".rstrip("0").rstrip(".")


def valid(*values):
    if not all(type(n) is int and 0 < n <= MAXIMUM for n in values):
        raise Blocked(tr("A required price, limit or credit is unknown or exhausted.",
                         "تعرفه، سقف هزینه یا اعتبار نامشخص است یا به پایان رسیده."))


def estimate(task, text, body, incoming, outgoing):
    valid(incoming)
    if task == "speech":
        return (len(text) * incoming + 999) // 1000
    valid(outgoing)
    # Allow one input token per encoded byte plus a margin for provider framing.
    return ((len(body) + 1024) * incoming + OUTPUT * outgoing + UNIT - 1) // UNIT


@dataclass(frozen=True)
class Quote:
    day: str
    task: str
    position: int
    profile_id: int
    profile: Profile
    body: bytes
    cost: int
    available: int
    day_left: int
    month_left: int


class Budget:
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=1)
        self.db.execute("PRAGMA trusted_schema=OFF")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS models(
            id INTEGER PRIMARY KEY AUTOINCREMENT, service TEXT NOT NULL, model TEXT NOT NULL,
            endpoint TEXT NOT NULL, voice TEXT NOT NULL, incoming INTEGER NOT NULL, outgoing INTEGER NOT NULL,
            UNIQUE(service,model,endpoint,voice));
        CREATE TABLE IF NOT EXISTS routes(task TEXT PRIMARY KEY, first_id INTEGER, second_id INTEGER);
        CREATE TABLE IF NOT EXISTS limits(id INTEGER PRIMARY KEY, daily INTEGER, monthly INTEGER);
        CREATE TABLE IF NOT EXISTS credit(account TEXT PRIMARY KEY, day TEXT, remaining INTEGER);
        CREATE TABLE IF NOT EXISTS reserved(day TEXT PRIMARY KEY, amount INTEGER NOT NULL);
        """)

    def close(self):
        self.db.close()

    def models(self):
        rows = self.db.execute("SELECT id,service,model,endpoint,voice,incoming,outgoing FROM models ORDER BY id")
        return {i: (Profile(s, m, url, voice), a, b) for i, s, m, url, voice, a, b in rows}

    def save_model(self, profile, incoming, outgoing):
        valid(incoming)
        if profile.service == "eleven":
            outgoing = 0
        else:
            valid(outgoing)
        key = (profile.service, profile.model, profile.endpoint, profile.voice)
        with self.db:
            self.db.execute("""INSERT INTO models(service,model,endpoint,voice,incoming,outgoing)
              VALUES (?,?,?,?,?,?) ON CONFLICT(service,model,endpoint,voice)
              DO UPDATE SET incoming=excluded.incoming,outgoing=excluded.outgoing""", (*key, incoming, outgoing))
            return self.db.execute("SELECT id FROM models WHERE service=? AND model=? AND endpoint=? AND voice=?",
                                   key).fetchone()[0]

    def remove(self, ident):
        with self.db:
            self.db.execute("DELETE FROM routes WHERE first_id=?", (ident,))
            self.db.execute("UPDATE routes SET second_id=NULL WHERE second_id=?", (ident,))
            self.db.execute("DELETE FROM models WHERE id=?", (ident,))

    def route(self, task):
        return self.db.execute("SELECT first_id,second_id FROM routes WHERE task=?", (task,)).fetchone() or (None, None)

    def save_route(self, task, first, second):
        models = self.models()
        ids = [i for i in (first, second) if i is not None]
        if (task not in TASKS or (second is not None and (first is None or second == first))
                or any(i not in models or (models[i][0].service == "eleven") != (task == "speech") for i in ids)):
            raise Blocked(tr("Choose a primary model and a different optional backup.",
                             "مدل اصلی را انتخاب کن. مدل جایگزین باید متفاوت باشد."))
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO routes VALUES (?,?,?)", (task, first, second))

    def set_limits(self, daily, monthly):
        valid(daily, monthly)
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO limits VALUES (1,?,?)", (daily, monthly))

    def limits(self):
        return self.db.execute("SELECT daily,monthly FROM limits WHERE id=1").fetchone() or (0, 0)

    def set_credit(self, account, amount):
        valid(amount)
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO credit VALUES (?,?,?)", (account, date.today().isoformat(), amount))

    def clear_credit(self, account):
        with self.db:
            self.db.execute("DELETE FROM credit WHERE account=?", (account,))

    def available(self, account, day):
        row = self.db.execute("SELECT remaining FROM credit WHERE account=? AND day=?", (account, day)).fetchone()
        return row[0] if row else 0

    def spent(self, day):
        daily, monthly = self.db.execute("""SELECT SUM(CASE WHEN day=? THEN amount ELSE 0 END), SUM(amount)
             FROM reserved WHERE substr(day,1,7)=?""", (day, day[:7])).fetchone()
        return daily or 0, monthly or 0

    def quote(self, task, text, position=0):
        day = date.today().isoformat()
        if task not in TASKS or position not in (0, 1):
            raise Blocked(tr("Invalid task.", "نوع کار معتبر نیست."))
        ident = self.route(task)[position]
        models = self.models()
        if ident not in models:
            raise Blocked(tr("Choose an approved model for this task.", "برای این کار یک مدل مجاز انتخاب کن."))
        profile, incoming, outgoing = models[ident]
        body = payload(profile, task, text)
        cost = estimate(task, text, body, incoming, outgoing)
        daily, monthly = self.limits()
        credit = self.available(profile.account, day)
        if not daily or not monthly:
            raise Blocked(tr("Save both limits in Budget.", "در «بودجه» هر دو سقف هزینه را ذخیره کن."))
        if not credit:
            raise Blocked(tr("Confirm today's remaining credit in Budget.",
                             "در «بودجه» اعتبار باقی‌ماندهٔ امروز را تأیید کن."))
        valid(cost, daily, monthly, credit)
        used, month = self.spent(day)
        if (not all(type(n) is int and n >= 0 for n in (used, month)) or
                cost > min(daily - used, monthly - month, credit)):
            raise Blocked(tr("Estimate exceeds remaining credit or spending limits.",
                             "هزینهٔ برآوردی از اعتبار یا سقف باقی‌مانده بیشتر است."))
        return Quote(day, task, position, ident, profile, body, cost, credit, daily - used, monthly - month)

    def reserve(self, accepted, text):
        # Commit before network I/O. A timeout does not prove that a provider did no work.
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            current = self.quote(accepted.task, text, accepted.position)
            if current != accepted:
                raise Blocked(tr("Request or budget changed. Review again.", "درخواست یا بودجه تغییر کرد. دوباره بررسی کن."))
            self.db.execute("""INSERT INTO reserved VALUES (?,?) ON CONFLICT(day)
                             DO UPDATE SET amount=amount+excluded.amount""", (current.day, current.cost))
            self.db.execute("UPDATE credit SET remaining=remaining-? WHERE account=? AND day=?",
                            (current.cost, current.profile.account, current.day))
