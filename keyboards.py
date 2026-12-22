"""Клавиатуры ВКонтакте в виде готового JSON.

Собираем обычными словарями, без зависимости от vkbottle:
сервисный слой остаётся проверяемым без установленной библиотеки бота.
"""

import json

BTN_RATES = "💱 Курсы ЦБ"
BTN_DATE = "📅 Курс на дату"
BTN_CONVERT = "🔄 Конвертер"
BTN_HELP = "ℹ️ Помощь"


def _text_button(label: str, color: str = "secondary") -> dict:
    return {"action": {"type": "text", "label": label, "payload": "{}"}, "color": color}


def main_menu() -> str:
    buttons = [
        [_text_button(BTN_RATES, "primary"), _text_button(BTN_DATE, "primary")],
        [_text_button(BTN_CONVERT, "positive"), _text_button(BTN_HELP)],
    ]
    return json.dumps({"one_time": False, "inline": False, "buttons": buttons}, ensure_ascii=False)


def reply_menu() -> str:
    """Клавиатура под ответом: назад к меню и повтор действия."""
    buttons = [[_text_button(BTN_RATES, "primary"), _text_button(BTN_CONVERT, "positive")]]
    return json.dumps({"one_time": False, "inline": False, "buttons": buttons}, ensure_ascii=False)
