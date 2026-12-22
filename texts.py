"""Тексты и форматирование. Отдельно от логики — чтобы править слова без правки кода."""

from cbr_api import Quote, RatesSnapshot

WELCOME = (
    "Привет! Я бот курсов ЦБ РФ.\n\n"
    "Умею:\n"
    "• 💱 Курсы ЦБ — официальные курсы на сегодня\n"
    "• 📅 Курс на дату — курс на любой прошедший рабочий день\n"
    "• 🔄 Конвертер — пересчёт суммы по курсу ЦБ\n\n"
    "Выбирайте кнопку или пишите команды: /rates, /date, /convert, /help"
)

HELP = (
    "Команды:\n"
    "/rates — курсы на сегодня\n"
    "/date 15.12.2026 — курс ЦБ на дату\n"
    "/convert 100 USD RUB — конвертация по курсу ЦБ\n"
    "/help — эта справка\n\n"
    "Курсы — официальные данные ЦБ РФ (cbr-xml-daily.ru)."
)

ASK_DATE = "Пришлите дату в формате ДД.ММ.ГГГГ, например 15.12.2026."
ASK_AMOUNT = (
    "Напишите сумму и валюты, например:\n"
    "100 USD RUB — сколько рублей в 100 долларах\n"
    "5000 CNY — то же, но рубли подставлю сам"
)

DATE_FORMAT_ERROR = "Не понял дату. Нужен формат ДД.ММ.ГГГГ, например 15.12.2026."
AMOUNT_FORMAT_ERROR = (
    "Не понял сумму. Пример: 100 USD RUB или просто 100 (тогда 100 долларов в рублях)."
)

FALLBACK = "Не понял. Нажмите кнопку меню или отправьте /help."


def format_rates(snapshot: RatesSnapshot, quotes: list[Quote], note: str | None = None) -> str:
    lines = [f"Курсы ЦБ РФ на {snapshot.date.strftime('%d.%m.%Y')}"]
    if note:
        lines.append(note)
    lines.append("")
    for quote in quotes:
        lines.append(
            f"{quote.char_code} — {money(quote.unit_value, 4)} ₽"
            f"{_change(quote.change, quote.change_percent)}"
        )
    lines.append("")
    lines.append("Значения — за 1 единицу валюты (у JPY ЦБ публикует за 100).")
    return "\n".join(lines)


def format_conversion(
    amount: float,
    source: str,
    target: str,
    result: float,
    snapshot: RatesSnapshot,
) -> str:
    rate = snapshot.rate_to_rub(source) / snapshot.rate_to_rub(target)
    return (
        f"{money(amount, 2)} {source} = {money(result, 2)} {target}\n"
        f"По курсу ЦБ на {snapshot.date.strftime('%d.%m.%Y')}: 1 {source} = {money(rate, 4)} {target}"
    )


def money(value: float, digits: int) -> str:
    """Русский формат: пробел между тысячами, запятая в дробной части."""
    text = f"{value:,.{digits}f}".replace(",", " ").replace(".", ",")
    return text


def _change(change: float, percent: float) -> str:
    if abs(change) < 0.00005:
        return ""
    arrow = "▲" if change > 0 else "▼"
    sign = "+" if change > 0 else "−"
    return f" {arrow} {sign}{money(abs(change), 4)} ({sign}{abs(percent):.2f}%)"
