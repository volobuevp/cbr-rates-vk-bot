"""Настройки проекта — только из .env, в коде секретов нет."""

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


class ConfigError(RuntimeError):
    """Конфигурация неполная — говорим это человеку, а не падаем трейсбеком."""


@dataclass(frozen=True)
class Config:
    vk_token: str
    vk_group_id: int | None
    cache_ttl_seconds: int


def load_config() -> Config:
    token = (os.getenv("VK_GROUP_TOKEN") or "").strip()
    if not token:
        raise ConfigError(
            "Не задан VK_GROUP_TOKEN. Скопируйте .env.example в .env "
            "и вставьте токен сообщества ВКонтакте."
        )

    group_id_raw = (os.getenv("VK_GROUP_ID") or "").strip()
    group_id = int(group_id_raw) if group_id_raw.isdigit() else None

    ttl_raw = (os.getenv("CBR_CACHE_TTL") or "1800").strip()
    ttl = int(ttl_raw) if ttl_raw.isdigit() else 1800

    return Config(vk_token=token, vk_group_id=group_id, cache_ttl_seconds=ttl)
