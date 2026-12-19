"""
Асинхронный клиент Redis и проверка доступности.
"""

from typing import Any

from redis.asyncio import Redis

from .config import settings
from .consts import UTF8_ENCODING

redis_client: Any = Redis.from_url(
    settings.redis_url,
    decode_responses=True,
    encoding=UTF8_ENCODING,
)


async def get_redis() -> Any:
    """
    Возвращает общий асинхронный клиент Redis.

    Returns:
        Any: Экземпляр ``redis.asyncio.Redis`` с декодированием ответов в
        строки.

    Notes:
        Клиент создаётся один раз на уровне модуля и переиспользуется всеми
        запросами; подключение устанавливается лениво при первой команде.

    Examples:
        >>> from fastapi import Depends
        >>> async def handler(redis: Redis = Depends(get_redis)) -> None:
        ...     await redis.ping()
    """
    return redis_client


async def check_redis() -> bool:
    """
    Проверяет доступность Redis командой ``PING``.

    Returns:
        bool: ``True``, если Redis ответил на ``PING``, иначе ``False``.

    Notes:
        Ошибки соединения перехватываются и возвращаются как ``False`` для
        формирования ответа ``503`` в ``/health``.

    Examples:
        >>> import asyncio
        >>> asyncio.run(check_redis())
        True
    """
    try:
        return bool(await redis_client.ping())
    except Exception:
        return False


async def close_redis() -> None:
    """
    Закрывает соединение с Redis при завершении приложения.

    Returns:
        None: Функция ничего не возвращает.

    Notes:
        Вызывается из ``lifespan`` FastAPI после остановки сервера.

    Examples:
        >>> import asyncio
        >>> asyncio.run(close_redis())
    """
    await redis_client.aclose()
