"""Офлайн-демонстрация: те же ответы, что в ВК, но в консоли.

    python demo.py           # на записанном ответе ЦБ (data/cbr_daily_sample.json)
    python demo.py --live    # на живом API ЦБ (ключ не нужен)

Нужна, чтобы показать работу бота без токена сообщества и без интернета.
"""

import datetime as dt
import json
import sys
from pathlib import Path

from cbr_api import CbrApi, RatesSnapshot, parse_snapshot
from http_client import HttpClient
from keyboards import BTN_DATE, BTN_RATES
from service import BotService

FIXTURE = Path(__file__).parent / "data" / "cbr_daily_sample.json"


class FixtureCbrApi(CbrApi):
    """Тот же интерфейс, что у настоящего API, но данные — из файла."""

    def __init__(self, snapshot: RatesSnapshot) -> None:
        super().__init__(client=HttpClient(), cache_dir=None)
        self._snapshot = snapshot

    def today(self) -> RatesSnapshot:
        return self._snapshot

    def on_date(self, date: dt.date) -> RatesSnapshot:
        from cbr_api import NoRatesForDate

        if date != self._snapshot.date:
            raise NoRatesForDate(
                f"На {date.strftime('%d.%m.%Y')} ЦБ РФ курс не публиковал — "
                "это выходной или праздник. Возьмите ближайший рабочий день."
            )
        return self._snapshot


def run(service: BotService, script: list[str], user_id: int = 1) -> None:
    for message in script:
        reply = service.handle(user_id, message)
        print(f"\n>>> {message}")
        print(reply.text)
        print(f"[клавиатура: {'да' if reply.keyboard else 'нет'}]")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    live = "--live" in sys.argv
    if live:
        service = BotService(CbrApi(client=HttpClient(), cache_dir=".cache", cache_ttl=0))
        mode = "живой API ЦБ"
    else:
        payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
        service = BotService(FixtureCbrApi(parse_snapshot(payload)))
        mode = f"запись ответа ЦБ от {parse_snapshot(payload).date.strftime('%d.%m.%Y')}"

    print(f"Демо-режим: {mode}")

    script = [
        "/start",
        BTN_RATES,
        "100 USD",
        "5000 юаней в рубли",
        BTN_DATE,
        "вчера",          # не дата — покажем ошибку формата
        "15.12.2026",     # рабочий день, но в записи его нет — покажем отказ
        BTN_DATE,
        "22.12.2026",     # есть в записи
        "100500 RUB",     # команду не поняли — вернём подсказку меню
    ]
    run(service, script)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
