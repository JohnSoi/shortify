"""
Общие фикстуры pytest для тестов бэкенда.
"""

import os
from collections.abc import AsyncIterator

# Значения по умолчанию для локального запуска тестов на хосте: в Docker Compose
# порты PostgreSQL и Redis проброшены на localhost, а переменные окружения
# контейнера (если тесты запускаются внутри него) имеют приоритет.
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://shortify:shortify@localhost:15432/shortify")
os.environ.setdefault("REDIS_URL", "redis://localhost:16379/0")

import pytest
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.core import AsyncSessionLocal, dispose_database, hash_ip_address, redis_client
from app.main import app
from app.models import Link, User

TEST_EMAIL_PATTERN: str = "test-%@example.com"
TEST_CLIENT_IP: str = "203.0.113.10"
RATE_LIMIT_KEY_PATTERN: str = "rl:*"
REFRESH_KEY_PATTERN: str = "refresh:*"
LINK_KEY_PATTERN: str = "link:*"
QR_KEY_PATTERN: str = "qr:*"


async def _clear_test_state() -> None:
    """
    Удаляет тестовые ссылки/пользователей и служебные ключи Redis.
    """
    test_ip_hash: str = hash_ip_address(TEST_CLIENT_IP)

    async with AsyncSessionLocal() as session:
        await session.execute(
            delete(Link).where(
                Link.owner_id.is_(None),
                Link.creator_ip_hash == test_ip_hash,
            )
        )
        await session.execute(delete(User).where(User.email.like(TEST_EMAIL_PATTERN)))
        await session.commit()

    for pattern in (
        RATE_LIMIT_KEY_PATTERN,
        REFRESH_KEY_PATTERN,
        LINK_KEY_PATTERN,
        QR_KEY_PATTERN,
    ):
        keys: list[str] = [key async for key in redis_client.scan_iter(match=pattern)]

        if keys:
            await redis_client.delete(*keys)


@pytest.fixture
def client() -> TestClient:
    """
    Тестовый клиент FastAPI без запуска lifespan.

    Notes:
        Менеджер MCP-сессий может быть запущен только один раз за процесс,
        поэтому общий lifespan приложения в обычных HTTP-тестах не
        запускается; MCP-тесты запускают его самостоятельно внутри одного
        теста.
    """
    return TestClient(app)


@pytest.fixture
async def api_client() -> AsyncIterator[AsyncClient]:
    """
    Асинхронный HTTP-клиент к приложению с очисткой БД и Redis до и после теста.
    """
    await _clear_test_state()

    transport: ASGITransport = ASGITransport(app=app, client=(TEST_CLIENT_IP, 12345))

    async with AsyncClient(transport=transport, base_url="http://testserver") as async_client:
        yield async_client

    await _clear_test_state()
    await dispose_database()
    await redis_client.connection_pool.disconnect()
