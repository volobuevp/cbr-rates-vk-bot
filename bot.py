"""Точка входа: ВК-бот на LongPoll. Вся логика — в service.py.

Запуск:
    python bot.py

Требуется VK_GROUP_TOKEN в .env — токен сообщества с правами на сообщения.
LongPoll не требует публичного адреса и белого IP: бот сам опрашивает ВК.
"""

import sys

from cbr_api import CbrApi
from config import ConfigError, load_config
from http_client import HttpClient
from service import BotService


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    try:
        config = load_config()
    except ConfigError as exc:
        print(f"Ошибка настройки: {exc}")
        return 1

    # Импорт внутри main: demo.py и тесты работают без установленного vkbottle.
    from vkbottle.bot import Bot, Message

    bot = Bot(config.vk_token)
    service = BotService(
        CbrApi(
            client=HttpClient(),
            cache_dir=".cache",
            cache_ttl=config.cache_ttl_seconds,
        )
    )

    @bot.on.message()
    async def handle_message(message: Message) -> None:
        reply = service.handle(message.peer_id, message.text or "")
        await message.answer(reply.text, keyboard=reply.keyboard)

    print("Бот запущен. LongPoll слушает сообщения сообщества.")
    bot.run_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
