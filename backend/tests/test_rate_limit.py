"""
Тесты Redis rate limiter: атомарный счётчик, заголовки и ответ 429.
"""

import time
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from fastapi import Response as FastAPIResponse
from fastapi import status
from httpx import AsyncClient, Response

from app.core import (
    SECONDS_PER_DAY,
    RateLimitExceededError,
    RateLimitResult,
    check_rate_limit,
    enforce_rate_limit,
    redis_client,
    seconds_until_utc_midnight,
    settings,
)


async def test_check_rate_limit_counts_and_sets_ttl() -> None:
    """
    Счётчик увеличивается атомарно, а ключ получает TTL окна.
    """
    key: str = f"rl:test:{uuid4().hex}"

    try:
        first: RateLimitResult = await check_rate_limit(
            redis_client,
            key=key,
            limit=2,
            window_seconds=60,
        )
        second: RateLimitResult = await check_rate_limit(
            redis_client,
            key=key,
            limit=2,
            window_seconds=60,
        )
        third: RateLimitResult = await check_rate_limit(
            redis_client,
            key=key,
            limit=2,
            window_seconds=60,
        )
        ttl: int = int(await redis_client.ttl(key))

        assert first.allowed is True
        assert first.remaining == 1
        assert first.limit == 2
        assert first.reset_at > int(time.time())
        assert first.retry_after > 0
        assert second.allowed is True
        assert second.remaining == 0
        assert third.allowed is False
        assert third.remaining == 0
        assert third.retry_after >= 1
        assert 0 < ttl <= 60
    finally:
        await redis_client.delete(key)


async def test_enforce_rate_limit_headers_and_exception() -> None:
    """
    enforce_rate_limit выставляет заголовки успеха и 429 с Retry-After.
    """
    key: str = f"rl:test:{uuid4().hex}"

    try:
        response: FastAPIResponse = FastAPIResponse()
        allowed_result: RateLimitResult = await enforce_rate_limit(
            redis_client,
            key=key,
            limit=1,
            window_seconds=60,
            response=response,
        )

        assert allowed_result.allowed is True
        assert response.headers["X-RateLimit-Limit"] == "1"
        assert response.headers["X-RateLimit-Remaining"] == "0"
        assert int(response.headers["X-RateLimit-Reset"]) > int(time.time())
        assert "Retry-After" not in response.headers

        with pytest.raises(RateLimitExceededError) as exc_info:
            await enforce_rate_limit(
                redis_client,
                key=key,
                limit=1,
                window_seconds=60,
            )

        error: RateLimitExceededError = exc_info.value
        assert error.status_code == status.HTTP_429_TOO_MANY_REQUESTS
        assert error.error_code == "rate_limit_exceeded"
        assert error.headers is not None
        assert error.headers["X-RateLimit-Limit"] == "1"
        assert error.headers["X-RateLimit-Remaining"] == "0"
        assert error.headers["X-RateLimit-Reset"]
        assert int(error.headers["Retry-After"]) >= 1
    finally:
        await redis_client.delete(key)


async def test_check_rate_limit_rejects_invalid_parameters() -> None:
    """
    Нулевой лимит или окно отклоняются с ValueError.
    """
    with pytest.raises(ValueError):
        await check_rate_limit(redis_client, key="rl:test:invalid", limit=0, window_seconds=60)

    with pytest.raises(ValueError):
        await check_rate_limit(redis_client, key="rl:test:invalid", limit=1, window_seconds=0)


def test_seconds_until_utc_midnight() -> None:
    """
    Функция корректно считает секунды до полуночи UTC.
    """
    before_midnight: int = seconds_until_utc_midnight(datetime(2026, 1, 1, 23, 59, 30, tzinfo=UTC))
    at_midnight: int = seconds_until_utc_midnight(datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC))

    assert before_midnight == 30
    assert at_midnight == SECONDS_PER_DAY


async def test_login_rate_limit_returns_429_and_headers(api_client: AsyncClient) -> None:
    """
    После исчерпания лимита логин возвращает 429 с X-RateLimit-* и Retry-After.
    """
    payload: dict[str, str] = {
        "email": "test-rate-limit@example.com",
        "password": "wrong-password",
    }

    for attempt in range(settings.auth_rate_limit):
        response: Response = await api_client.post("/api/v1/auth/login", json=payload)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert response.headers["X-RateLimit-Limit"] == str(settings.auth_rate_limit)
        assert response.headers["X-RateLimit-Remaining"] == str(settings.auth_rate_limit - attempt - 1)
        assert int(response.headers["X-RateLimit-Reset"]) > int(time.time())

    limited_response: Response = await api_client.post("/api/v1/auth/login", json=payload)

    assert limited_response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
    assert limited_response.headers["X-RateLimit-Limit"] == str(settings.auth_rate_limit)
    assert limited_response.headers["X-RateLimit-Remaining"] == "0"
    assert limited_response.headers["X-RateLimit-Reset"]
    assert int(limited_response.headers["Retry-After"]) >= 1
    body: dict[str, Any] = limited_response.json()
    assert body["error"]["code"] == "rate_limit_exceeded"
