"""
Rate limiter на Redis: атомарный счётчик запросов и заголовки лимитов.
"""

from datetime import UTC, datetime, time, timedelta
from typing import Any, cast

from fastapi import Request, Response

from .consts import (
    RATE_LIMIT_LIMIT_HEADER,
    RATE_LIMIT_LUA_SCRIPT,
    RATE_LIMIT_REMAINING_HEADER,
    RATE_LIMIT_RESET_HEADER,
    RETRY_AFTER_HEADER,
)
from .exceptions import RateLimitExceededError
from .metrics import record_rate_limit_exceeded
from .schemas import RateLimitResult


async def check_rate_limit(
    redis: Any,
    *,
    key: str,
    limit: int,
    window_seconds: int,
) -> RateLimitResult:
    """
    Атомарно увеличивает счётчик запросов в Redis и проверяет лимит.

    Args:
        redis: Асинхронный клиент Redis.
        key: Полный ключ счётчика (например, ``rl:auth:127.0.0.1``).
        limit: Максимальное число запросов в окне.
        window_seconds: Длительность окна в секундах.

    Returns:
        RateLimitResult: Текущее состояние лимита и заголовков.

    Raises:
        ValueError: Если ``limit`` или ``window_seconds`` не положительны.

    Notes:
        Инкремент и установка TTL выполняются одним Lua-скриптом, поэтому
        операция атомарна и не допускает гонок между запросами. Время сброса
        вычисляется по часам Redis (``TIME``), чтобы не зависеть от часов
        приложения.

    Examples:
        >>> import asyncio
        >>> result = asyncio.run(
        ...     check_rate_limit(redis, key="rl:test:1", limit=5, window_seconds=60)
        ... )
        >>> result.remaining
        4
    """

    if limit <= 0 or window_seconds <= 0:
        raise ValueError("Лимит и окно должны быть положительными")

    raw_result: Any = await redis.eval(RATE_LIMIT_LUA_SCRIPT, 1, key, window_seconds)
    values: list[int] = cast(list[int], raw_result)
    count: int = int(values[0])
    ttl: int = max(int(values[1]), 0)
    reset_at: int = int(values[2])
    remaining: int = max(limit - count, 0)

    result: RateLimitResult = RateLimitResult(
        allowed=count <= limit,
        limit=limit,
        remaining=remaining,
        reset_at=reset_at,
        retry_after=ttl,
    )

    return result


def build_rate_limit_headers(result: RateLimitResult, *, include_retry_after: bool = True) -> dict[str, str]:
    """
    Формирует HTTP-заголовки состояния rate limit.

    Args:
        result: Результат проверки лимита.
        include_retry_after: Добавлять ли ``Retry-After`` (обязателен для
            ответов ``429``).

    Returns:
        dict[str, str]: Заголовки ``X-RateLimit-Limit``,
        ``X-RateLimit-Remaining``, ``X-RateLimit-Reset`` и при необходимости
        ``Retry-After``.

    Notes:
        Заголовки имеют строковые значения, готовые для подстановки в ответ.

    Examples:
        >>> from app.core import RateLimitResult
        >>> result = RateLimitResult(True, 10, 9, 1766145600, 60)
        >>> build_rate_limit_headers(result)["X-RateLimit-Limit"]
        '10'
    """
    headers: dict[str, str] = {
        RATE_LIMIT_LIMIT_HEADER: str(result.limit),
        RATE_LIMIT_REMAINING_HEADER: str(result.remaining),
        RATE_LIMIT_RESET_HEADER: str(result.reset_at),
    }

    if include_retry_after and not result.allowed:
        headers[RETRY_AFTER_HEADER] = str(max(result.retry_after, 1))

    return headers


async def enforce_rate_limit(
    redis: Any,
    *,
    key: str,
    limit: int,
    window_seconds: int,
    response: Response | None = None,
    request: Request | None = None,
) -> RateLimitResult:
    """
    Проверяет лимит и прерывает запрос ошибкой ``429`` при превышении.

    Args:
        redis: Асинхронный клиент Redis.
        key: Полный ключ счётчика.
        limit: Максимальное число запросов в окне.
        window_seconds: Длительность окна в секундах.
        response: Необязательный объект ответа FastAPI, в который добавляются
            заголовки ``X-RateLimit-*`` при успешной проверке.
        request: Необязательный объект запроса; используется, чтобы сохранить
            заголовки лимита для ответов с доменными ошибками эндпоинта.

    Returns:
        RateLimitResult: Результат проверки, если лимит не превышен.

    Raises:
        RateLimitExceededError: Если количество запросов превысило лимит.
            Исключение содержит заголовки ``X-RateLimit-*`` и ``Retry-After``.

    Notes:
        При успешной проверке заголовки ``X-RateLimit-Limit``,
        ``X-RateLimit-Remaining`` и ``X-RateLimit-Reset`` добавляются в
        переданный ``response`` и сохраняются в ``request.state`` для
        последующего слияния обработчиками ошибок. Для ответа ``429``
        заголовки передаются через ``RateLimitExceededError.headers``.

    Examples:
        >>> import asyncio
        >>> result = asyncio.run(
        ...     enforce_rate_limit(redis, key="rl:test:2", limit=5, window_seconds=60)
        ... )
        >>> result.allowed
        True
    """
    result: RateLimitResult = await check_rate_limit(
        redis,
        key=key,
        limit=limit,
        window_seconds=window_seconds,
    )

    if not result.allowed:
        record_rate_limit_exceeded(key)
        headers: dict[str, str] = build_rate_limit_headers(result)
        raise RateLimitExceededError(headers=headers)

    success_headers: dict[str, str] = build_rate_limit_headers(result, include_retry_after=False)

    if response is not None:
        for header_name, header_value in success_headers.items():
            response.headers[header_name] = header_value

    if request is not None:
        request.state.rate_limit_headers = success_headers

    return result


def get_client_ip(request: Request) -> str:
    """
    Возвращает IP-адрес клиента из запроса.

    Args:
        request: Объект запроса Starlette/FastAPI.

    Returns:
        str: IP-адрес клиента либо ``"unknown"``, если он не определён.

    Notes:
        За доверенным обратным прокси Uvicorn с ``--proxy-headers`` сам
        подставляет адрес из ``X-Forwarded-For`` в ``request.client.host``,
        поэтому ручной разбор заголовков не требуется.

    Examples:
        >>> get_client_ip(request)  # doctest: +SKIP
        '203.0.113.10'
    """
    client: Any = request.client

    if client is None or getattr(client, "host", None) is None:
        return "unknown"

    return str(client.host)


def seconds_until_utc_midnight(now: datetime | None = None) -> int:
    """
    Вычисляет число секунд до следующей полуночи UTC.

    Args:
        now: Текущее время с таймзоной. По умолчанию используется
            ``datetime.now(UTC)``.

    Returns:
        int: Положительное число секунд до ближайшей полуночи UTC.

    Notes:
        Используется для суточных лимитов (например, гостевого создания
        ссылок), чтобы окно сбрасывалось ровно в 00:00 UTC.

    Examples:
        >>> from datetime import UTC, datetime
        >>> seconds_until_utc_midnight(datetime(2026, 1, 1, 23, 59, 30, tzinfo=UTC))
        30
    """
    current: datetime = now.astimezone(UTC) if now is not None else datetime.now(UTC)
    tomorrow: datetime = datetime.combine(current.date() + timedelta(days=1), time.min, tzinfo=UTC)
    seconds: int = int((tomorrow - current).total_seconds())

    return max(seconds, 1)
