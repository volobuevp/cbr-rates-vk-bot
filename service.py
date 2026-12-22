"""Логика бота без ВКонтакте: принимаем текст, возвращаем ответ и клавиатуру.

Такой слой проверяется офлайн — demo.py и тесты вызывают его напрямую.
bot.py остаётся тонким: LongPoll, доставка сообщений, больше ничего.
"""

import datetime as dt
import re
from dataclasses import dataclass

from cbr_api import CbrApi, CbrApiError, NoRatesForDate, UnknownCurrency
from keyboards import (
    BTN_CONVERT,
    BTN_DATE,
    BTN_HELP,
    BTN_RATES,
    main_menu,
    reply_menu,
)
from texts import (
    AMOUNT_FORMAT_ERROR,
    ASK_AMOUNT,
    ASK_DATE,
    DATE_FORMAT_ERROR,
    FALLBACK,
    HELP,
    WELCOME,
    format_conversion,
    format_rates,
)

CURRENCY_ALIASES = {
    "доллар": "USD", "долларов": "USD", "доллары": "USD", "долларa": "USD", "usd": "USD", "дол": "USD",
    "евро": "EUR", "eur": "EUR", "евр": "EUR",
    "юань": "CNY", "юаня": "CNY", "юаней": "CNY", "юани": "CNY", "cny": "CNY", "юан": "CNY",
    "рубль": "RUB", "рубля": "RUB", "рублей": "RUB", "рубли": "RUB", "руб": "RUB", "rub": "RUB", "р": "RUB",
    "фунт": "GBP", "фунтов": "GBP", "gbp": "GBP",
    "иена": "JPY", "иены": "JPY", "иен": "JPY", "jpy": "JPY",
    "франк": "CHF", "франков": "CHF", "chf": "CHF",
    "лира": "TRY", "лир": "TRY", "try": "TRY",
    "тенге": "KZT", "kzt": "KZT",
    "дирхам": "AED", "дирхамов": "AED", "aed": "AED",
    "динар": "RSD", "rsd": "RSD",
    "лари": "GEL", "gel": "GEL",
    "драм": "AMD", "амд": "AMD", "amd": "AMD",
    "бат": "THB", "thb": "THB",
    "донг": "VND", "vnd": "VND",
}

DATE_RE = re.compile(r"^(\d{1,2})[.\-/](\d{1,2})[.\-/](\d{4})$")
AMOUNT_RE = re.compile(
    r"^\s*(-?\d+(?:[.,]\d+)?)\s*([A-Za-zА-Яа-я]{1,10})?\s*(?:в|->|→|>)?\s*([A-Za-zА-Яа-я]{1,10})?\s*$"
)

MAX_AMOUNT = 1_000_000_000_000

AWAIT_DATE = "date"
AWAIT_AMOUNT = "amount"


@dataclass(frozen=True)
class Reply:
    text: str
    keyboard: str | None = None


class BotService:
    def __init__(self, api: CbrApi, today_provider=dt.date.today) -> None:
        self.api = api
        self.today_provider = today_provider
        self._awaiting: dict[int, str] = {}

    # --- вход -------------------------------------------------------------

    def handle(self, user_id: int, raw_text: str) -> Reply:
        text = (raw_text or "").strip()
        low = text.lower()

        if low in {"/start", "start", "начать", "меню", "menu"}:
            self._awaiting.pop(user_id, None)
            return Reply(WELCOME, main_menu())

        waiting = self._awaiting.get(user_id)
        if waiting == AWAIT_DATE:
            return self._handle_date_text(user_id, text)
        if waiting == AWAIT_AMOUNT:
            return self._handle_amount_text(user_id, text)

        if low.startswith("/rates") or text == BTN_RATES:
            return self._rates()
        if text == BTN_DATE:
            self._awaiting[user_id] = AWAIT_DATE
            return Reply(ASK_DATE)
        if low.startswith("/date"):
            rest = low[len("/date"):].strip()
            if rest:
                return self._handle_date_text(user_id, rest)
            self._awaiting[user_id] = AWAIT_DATE
            return Reply(ASK_DATE)
        if text == BTN_CONVERT:
            self._awaiting[user_id] = AWAIT_AMOUNT
            return Reply(ASK_AMOUNT)
        if low.startswith("/convert"):
            rest = text[len("/convert"):].strip()
            if rest:
                return self._handle_amount_text(user_id, rest)
            self._awaiting[user_id] = AWAIT_AMOUNT
            return Reply(ASK_AMOUNT)
        if low.startswith("/help") or text == BTN_HELP:
            return Reply(HELP, main_menu())

        # Свободный ввод суммы «100 USD» тоже считаем конвертацией.
        if AMOUNT_RE.match(text):
            return self._handle_amount_text(user_id, text)

        return Reply(FALLBACK, main_menu())

    # --- действия ---------------------------------------------------------

    def _rates(self, date: dt.date | None = None) -> Reply:
        try:
            snapshot = self.api.today() if date is None else self.api.on_date(date)
        except NoRatesForDate as exc:
            return Reply(str(exc), main_menu())
        except CbrApiError as exc:
            return Reply(str(exc), main_menu())

        note = None
        if date is None and snapshot.date < self.today_provider():
            note = "Свежего курса на сегодня нет (не рабочий день) — показываю последний опубликованный."

        quotes = self.api.popular(snapshot)
        return Reply(format_rates(snapshot, quotes, note), reply_menu())

    def _handle_date_text(self, user_id: int, text: str) -> Reply:
        match = DATE_RE.match(text)
        if not match:
            return Reply(DATE_FORMAT_ERROR)
        day, month, year = (int(part) for part in match.groups())
        try:
            date = dt.date(year, month, day)
        except ValueError:
            return Reply("Такой даты нет в календаре. Проверьте день и месяц.")

        self._awaiting.pop(user_id, None)
        return self._rates(date)

    def _handle_amount_text(self, user_id: int, text: str) -> Reply:
        match = AMOUNT_RE.match(text)
        if not match:
            return Reply(AMOUNT_FORMAT_ERROR)
        amount_raw, first, second = match.groups()
        if not first and not second:
            return Reply(AMOUNT_FORMAT_ERROR)

        amount = float(amount_raw.replace(",", "."))
        if amount <= 0:
            return Reply("Сумма должна быть больше нуля.")
        if amount > MAX_AMOUNT:
            return Reply("Слишком большая сумма — до триллиона.")

        source = self._to_code(first) if first else "USD"
        target = self._to_code(second) if second else ("RUB" if source != "RUB" else "USD")
        if source is None or target is None:
            return Reply("Не знаю такую валюту. Пишите код: USD, EUR, CNY, RUB — или слово «доллар», «юань».")

        self._awaiting.pop(user_id, None)
        try:
            snapshot = self.api.today()
            result = self.api.convert(amount, source, target, snapshot)
        except UnknownCurrency as exc:
            return Reply(f"{exc}. Список валют ЦБ — по кнопке «{BTN_RATES}».", reply_menu())
        except (NoRatesForDate, CbrApiError) as exc:
            return Reply(str(exc), main_menu())

        return Reply(
            format_conversion(amount, source, target, result, snapshot),
            reply_menu(),
        )

    @staticmethod
    def _to_code(word: str | None) -> str | None:
        if not word:
            return None
        word = word.strip().lower()
        if word in CURRENCY_ALIASES:
            return CURRENCY_ALIASES[word]
        if len(word) == 3 and word.isalpha():
            return word.upper()
        return None
