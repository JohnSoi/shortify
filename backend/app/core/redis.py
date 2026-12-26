"""
Асинхронный клиент Redis и проверка доступности.
"""

import logging
from typing import Any
from urllib.parse import SplitResult, urlsplit

from redis.asyncio import Redis

from .config import settings
from .consts import UTF8_ENCODING
from .logging import redact_log_value

logger: logging.Logger = logging.getLogger(__name__)

redis_client: Any = Redis.from_url(
    settings.redis_url,
    decode_responses=True,
    encoding=UTF8_ENCODING,
)


def _describe_redis_target(redis_url: str) -> str:
    """
    Возвращает безопасное описание адреса Redis без пароля и имени пользователя.
    """

    try:
        parsed: SplitResult = urlsplit(redis_url)
        host: str = parsed.hostname or "unknown"
        port: int = parsed.port or 6379
    except ValueError:
        return "invalid_url"

    database: str = parsed.path or "/0"
    auth_state: str = "with_password" if parsed.password else "without_password"
    scheme: str = parsed.scheme or "redis"

    return f"{scheme}://{host}:{port}{database} ({auth_state})"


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
        формирования ответа ``503`` в ``/health``. Для диагностики в лог
        пишется предупреждение с безопасным описанием адреса Redis (без
        пароля), типом и текстом ошибки.

    Examples:
        >>> import asyncio
        >>> asyncio.run(check_redis())
        True
    """
    try:
        return bool(await redis_client.ping())
    except Exception as exc:
        target: str = _describe_redis_target(settings.redis_url)
        logger.warning(
            "Проверка Redis не удалась: %s (%s)",
            target,
            type(exc).__name__,
            extra={
                "event": "redis_health_check_failed",
                "redis_target": target,
                "error_type": type(exc).__name__,
                "error": redact_log_value("error", str(exc)),
            },
        )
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
