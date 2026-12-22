"""Офлайн-тесты: сеть не нужна, данные — запись ответа ЦБ."""

import datetime as dt
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from cbr_api import CbrApiError, NoRatesForDate, parse_snapshot  # noqa: E402
from demo import FixtureCbrApi  # noqa: E402
from service import BotService  # noqa: E402

FIXTURE = ROOT / "data" / "cbr_daily_sample.json"


def fixture_payload() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


class ParseTests(unittest.TestCase):
    def test_snapshot_parsed(self) -> None:
        snapshot = parse_snapshot(fixture_payload())
        self.assertIn("USD", snapshot.quotes)
        self.assertEqual(snapshot.date, dt.date(2026, 12, 22))

    def test_nominal_used_for_unit_value(self) -> None:
        snapshot = parse_snapshot(fixture_payload())
        jpy = snapshot.quotes["JPY"]
        self.assertEqual(jpy.nominal, 100)
        self.assertAlmostEqual(jpy.unit_value, jpy.value / 100, places=6)

    def test_rub_rate_is_one(self) -> None:
        snapshot = parse_snapshot(fixture_payload())
        self.assertEqual(snapshot.rate_to_rub("RUB"), 1.0)

    def test_broken_payload_raises(self) -> None:
        with self.assertRaises(CbrApiError):
            parse_snapshot({"Date": "нет даты", "Valute": {}})


class ServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.snapshot = parse_snapshot(fixture_payload())
        self.api = FixtureCbrApi(self.snapshot)
        self.service = BotService(self.api, today_provider=lambda: dt.date(2026, 12, 22))

    def test_start_shows_menu(self) -> None:
        reply = self.service.handle(1, "/start")
        self.assertIn("Курсы ЦБ", reply.text)
        self.assertIsNotNone(reply.keyboard)

    def test_rates_contains_currency_codes(self) -> None:
        reply = self.service.handle(1, "💱 Курсы ЦБ")
        self.assertIn("USD", reply.text)
        self.assertIn("CNY", reply.text)

    def test_conversion_plain_number(self) -> None:
        reply = self.service.handle(1, "100")
        self.assertIn("USD", reply.text)
        self.assertIn("RUB", reply.text)

    def test_conversion_with_words(self) -> None:
        reply = self.service.handle(1, "5000 юаней в рубли")
        self.assertIn("CNY", reply.text)
        self.assertIn("RUB", reply.text)

    def test_conversion_math(self) -> None:
        usd = self.snapshot.rate_to_rub("USD")
        reply = self.service.handle(1, "0.5 USD RUB")
        expected = 0.5 * usd
        self.assertIn(f"{expected:.2f}".replace(".", ","), reply.text)

    def test_date_flow(self) -> None:
        self.service.handle(1, "📅 Курс на дату")
        reply = self.service.handle(1, "22.12.2026")
        self.assertIn("22.12.2026", reply.text)

    def test_bad_date_format_keeps_waiting(self) -> None:
        self.service.handle(1, "📅 Курс на дату")
        first = self.service.handle(1, "вчера")
        self.assertIn("ДД.ММ.ГГГГ", first.text)
        second = self.service.handle(1, "22.12.2026")
        self.assertIn("22.12.2026", second.text)

    def test_no_rates_for_date(self) -> None:
        reply = self.service.handle(1, "/date 15.12.2026")
        self.assertIn("не публиковал", reply.text)

    def test_unknown_currency(self) -> None:
        reply = self.service.handle(1, "100 XYZ")
        self.assertIn("XYZ", reply.text)

    def test_negative_amount_rejected(self) -> None:
        reply = self.service.handle(1, "/convert -5 USD RUB")
        self.assertIn("больше нуля", reply.text)

    def test_fallback(self) -> None:
        reply = self.service.handle(1, "привет, как дела")
        self.assertIn("/help", reply.text)

    def test_states_are_per_user(self) -> None:
        self.service.handle(1, "📅 Курс на дату")
        reply = self.service.handle(2, "22.12.2026")
        self.assertNotIn("22.12.2026", reply.text)  # у второго пользователя нет ожидания


class ErrorPathTests(unittest.TestCase):
    def test_no_rates_exception_message_is_readable(self) -> None:
        api = FixtureCbrApi(parse_snapshot(fixture_payload()))
        with self.assertRaises(NoRatesForDate) as ctx:
            api.on_date(dt.date(2026, 12, 15))
        self.assertIn("15.12.2026", str(ctx.exception))


if __name__ == "__main__":
    unittest.main(verbosity=2)
