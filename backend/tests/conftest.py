"""
Общие фикстуры pytest для тестов бэкенда.
"""

import os
from collections.abc import AsyncIterator, Iterator

# Значения по умолчанию для локального запуска тестов на хосте: в Docker Compose
# порты PostgreSQL и Redis проброшены на localhost, а переменные окружения
# контейнера (если тесты запускаются внутри него) имеют приоритет.
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://shortify:shortify@localhost:15432/shortify")
os.environ.setdefault("REDIS_URL", "redis://localhost:16379/0")

import pytest
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.core import AsyncSessionLocal, dispose_database, redis_client
from app.main import app
from app.models import User

TEST_EMAIL_PATTERN: str = "test-%@example.com"
RATE_LIMIT_KEY_PATTERN: str = "rl:*"
REFRESH_KEY_PATTERN: str = "refresh:*"


async def _clear_test_state() -> None:
    """
    Удаляет тестовых пользователей и служебные ключи Redis перед/после теста.
    """
    async with AsyncSessionLocal() as session:
        await session.execute(delete(User).where(User.email.like(TEST_EMAIL_PATTERN)))
        await session.commit()

    for pattern in (RATE_LIMIT_KEY_PATTERN, REFRESH_KEY_PATTERN):
        keys: list[str] = [key async for key in redis_client.scan_iter(match=pattern)]

        if keys:
            await redis_client.delete(*keys)


@pytest.fixture
def client() -> Iterator[TestClient]:
    """
    Тестовый клиент FastAPI с корректным запуском lifespan.
    """
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
async def api_client() -> AsyncIterator[AsyncClient]:
    """
    Асинхронный HTTP-клиент к приложению с очисткой БД и Redis до и после теста.
    """
    await _clear_test_state()

    transport: ASGITransport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://testserver") as async_client:
        yield async_client

    await _clear_test_state()
    await dispose_database()
    await redis_client.connection_pool.disconnect()
