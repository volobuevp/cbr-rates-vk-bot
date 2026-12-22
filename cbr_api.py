"""Модуль работы с API ЦБ РФ: курсы на сегодня, на дату, конвертация.

Источник — публичное зеркало cbr-xml-daily.ru (данные ЦБ РФ, ключ не нужен):
    https://www.cbr-xml-daily.ru/daily_json.js
    https://www.cbr-xml-daily.ru/archive/YYYY/MM/DD/daily_json.js

Здесь только домен и разбор данных: сеть — в http_client, тексты — в texts.
"""

import datetime as dt
import json
from dataclasses import dataclass
from pathlib import Path

from http_client import HttpClient, HttpNotFoundError

CBR_DAILY_URL = "https://www.cbr-xml-daily.ru/daily_json.js"
CBR_ARCHIVE_URL = "https://www.cbr-xml-daily.ru/archive/{year:04d}/{month:02d}/{day:02d}/daily_json.js"

RUB = "RUB"
POPULAR_CODES = ("USD", "EUR", "CNY", "GBP", "JPY", "CHF", "TRY", "KZT", "AED", "RSD")


class CbrApiError(RuntimeError):
    """Общая ошибка модуля — текст пригоден для показа пользователю."""


class NoRatesForDate(CbrApiError):
    pass


class UnknownCurrency(CbrApiError):
    pass


@dataclass(frozen=True)
class Quote:
    char_code: str
    name: str
    nominal: int
    value: float
    previous: float

    @property
    def unit_value(self) -> float:
        """Сколько рублей стоит одна единица валюты (у JPY номинал 100)."""
        return self.value / self.nominal if self.nominal else self.value

    @property
    def unit_previous(self) -> float:
        return self.previous / self.nominal if self.nominal else self.previous

    @property
    def change(self) -> float:
        return self.unit_value - self.unit_previous

    @property
    def change_percent(self) -> float:
        if not self.unit_previous:
            return 0.0
        return self.change / self.unit_previous * 100


@dataclass(frozen=True)
class RatesSnapshot:
    date: dt.date
    previous_date: dt.date
    quotes: dict[str, Quote]

    def by_code(self, code: str) -> Quote | None:
        return self.quotes.get(code.upper())

    def rate_to_rub(self, code: str) -> float:
        code = code.upper()
        if code == RUB:
            return 1.0
        quote = self.by_code(code)
        if quote is None:
            raise UnknownCurrency(f"ЦБ РФ не публикует курс {code}")
        return quote.unit_value


class CbrApi:
    """Курсы ЦБ с кэшем на диск: один запрос на полчаса, а не на каждое сообщение."""

    def __init__(
        self,
        client: HttpClient | None = None,
        cache_dir: Path | str | None = ".cache",
        cache_ttl: int = 1800,
    ) -> None:
        self.client = client or HttpClient()
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.cache_ttl = cache_ttl
        if self.cache_dir:
            self.cache_dir.mkdir(parents=True, exist_ok=True)

    # --- публичные методы -------------------------------------------------

    def today(self) -> RatesSnapshot:
        return self._load(CBR_DAILY_URL, cache_key="daily")

    def on_date(self, date: dt.date) -> RatesSnapshot:
        if date > dt.date.today():
            raise NoRatesForDate("Будущую дату ЦБ ещё не публиковал.")
        url = CBR_ARCHIVE_URL.format(year=date.year, month=date.month, day=date.day)
        cache_key = f"archive-{date.isoformat()}"
        try:
            return self._load(url, cache_key=cache_key)
        except HttpNotFoundError as exc:
            # Архив отдаёт 404, когда на дату курс не публиковался (выходной/праздник).
            raise NoRatesForDate(
                f"На {date.strftime('%d.%m.%Y')} ЦБ РФ курс не публиковал — "
                "это выходной или праздник. Возьмите ближайший рабочий день."
            ) from exc

    def convert(self, amount: float, source: str, target: str, snapshot: RatesSnapshot) -> float:
        source_rate = snapshot.rate_to_rub(source)
        target_rate = snapshot.rate_to_rub(target)
        return amount * source_rate / target_rate

    def popular(self, snapshot: RatesSnapshot, codes: tuple[str, ...] = POPULAR_CODES) -> list[Quote]:
        result = []
        for code in codes:
            quote = snapshot.by_code(code)
            if quote is not None:
                result.append(quote)
        return result

    # --- внутреннее -------------------------------------------------------

    def _load(self, url: str, cache_key: str) -> RatesSnapshot:
        cached = self._read_cache(cache_key)
        if cached is not None:
            return cached

        try:
            payload = self.client.get_json(url)
        except HttpNotFoundError:
            raise
        except Exception as exc:  # сеть, таймаут, битый JSON
            stale = self._read_cache(cache_key, ignore_ttl=True)
            if stale is not None:
                return stale
            raise CbrApiError(
                "Не удалось получить курсы ЦБ. Источник недоступен — попробуйте позже."
            ) from exc

        snapshot = parse_snapshot(payload)
        self._write_cache(cache_key, payload)
        return snapshot

    def _cache_path(self, cache_key: str) -> Path | None:
        if not self.cache_dir:
            return None
        return self.cache_dir / f"cbr-{cache_key}.json"

    def _read_cache(self, cache_key: str, ignore_ttl: bool = False) -> RatesSnapshot | None:
        path = self._cache_path(cache_key)
        if path is None or not path.exists():
            return None
        age = dt.datetime.now().timestamp() - path.stat().st_mtime
        if not ignore_ttl and age > self.cache_ttl:
            return None
        try:
            return parse_snapshot(json.loads(path.read_text(encoding="utf-8")))
        except (ValueError, KeyError):
            return None

    def _write_cache(self, cache_key: str, payload: dict) -> None:
        path = self._cache_path(cache_key)
        if path is None:
            return
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def parse_snapshot(payload: dict) -> RatesSnapshot:
    """Разбор ответа cbr-xml-daily: {'Date': ..., 'Valute': {CODE: {...}}}."""
    try:
        date = _parse_date(payload["Date"])
        previous_date = _parse_date(payload.get("PreviousDate") or payload["Date"])
        raw = payload["Valute"]
    except (KeyError, TypeError, ValueError) as exc:
        raise CbrApiError("Ответ ЦБ пришёл в неожиданном формате.") from exc

    quotes: dict[str, Quote] = {}
    for code, item in raw.items():
        try:
            quotes[code.upper()] = Quote(
                char_code=item.get("CharCode", code).upper(),
                name=item.get("Name", code),
                nominal=int(item.get("Nominal", 1)),
                value=float(item["Value"]),
                previous=float(item.get("Previous", item["Value"])),
            )
        except (KeyError, TypeError, ValueError):
            continue  # одну битую строку пропускаем, остальные курсы остаются

    if not quotes:
        raise CbrApiError("В ответе ЦБ нет ни одного курса.")
    return RatesSnapshot(date=date, previous_date=previous_date, quotes=quotes)


def _parse_date(value: str) -> dt.date:
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00")).date()
