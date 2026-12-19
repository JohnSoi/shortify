from typing import Any

from redis.asyncio import Redis

from app.core.config import settings

redis_client: Any = Redis.from_url(
    settings.redis_url,
    decode_responses=True,
    encoding="utf-8",
)


async def get_redis() -> Any:
    """FastAPI-зависимость: общий асинхронный клиент Redis."""
    return redis_client


async def check_redis() -> bool:
    """Проверяет доступность Redis командой PING."""
    try:
        return bool(await redis_client.ping())
    except Exception:
        return False


async def close_redis() -> None:
    """Закрывает соединение с Redis при завершении приложения."""
    await redis_client.aclose()
