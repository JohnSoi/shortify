"""
Служебные утилиты сервисов Shortify: генерация кодов и инвалидация кэша.
"""

import secrets
from typing import Any

from app.core import settings

from .consts import BASE62_ALPHABET, LINK_CACHE_KEY_PREFIX


def generate_short_code(length: int | None = None) -> str:
    """
    Генерирует случайный короткий код в алфавите Base62.

    Args:
        length: Длина кода. По умолчанию используется
            ``DEFAULT_CODE_LENGTH`` из настроек (7 символов).

    Returns:
        str: Случайная строка из символов ``0-9A-Za-z`` указанной длины.

    Notes:
        Использует криптостойкий генератор ``secrets.choice``. Уникальность
        кода обеспечивается на уровне сервиса повтором при коллизии.

    Examples:
        >>> code = generate_short_code()
        >>> len(code)
        7
    """
    code_length: int = length if length is not None else settings.default_code_length
    code: str = "".join(secrets.choice(BASE62_ALPHABET) for _ in range(code_length))

    return code


def build_link_cache_key(short_code: str) -> str:
    """
    Формирует ключ Redis для кэша редиректа короткой ссылки.

    Args:
        short_code: Короткий код или алиас ссылки (регистр не важен).

    Returns:
        str: Ключ вида ``link:{code_lower}``.

    Notes:
        Ключ используется для кэширования данных редиректа (этап 4) и их
        немедленной инвалидации при обновлении или удалении ссылки.

    Examples:
        >>> build_link_cache_key("Promo")
        'link:promo'
    """
    key: str = f"{LINK_CACHE_KEY_PREFIX}{short_code.lower()}"

    return key


async def invalidate_link_cache(redis: Any, short_code: str) -> None:
    """
    Удаляет закэшированные данные редиректа короткой ссылки из Redis.

    Args:
        redis: Асинхронный клиент Redis.
        short_code: Короткий код или алиас ссылки.

    Returns:
        None: Функция ничего не возвращает.

    Notes:
        Вызывается после обновления или удаления ссылки для мгновенного
        сброса кэша. Отсутствие ключа не является ошибкой.

    Examples:
        >>> await invalidate_link_cache(redis, "Promo")
    """
    key: str = build_link_cache_key(short_code)
    await redis.delete(key)
