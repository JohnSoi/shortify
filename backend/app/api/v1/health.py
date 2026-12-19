import asyncio
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.core.config import settings
from app.core.database import check_database
from app.core.redis import check_redis

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str
    db: str
    redis: str
    geoip: bool


def _is_geoip_available() -> bool:
    """Проверяет наличие файла локальной базы GeoLite2 без его загрузки."""
    path = settings.geoip_db_path
    return bool(path) and Path(path).is_file()


@router.get("/health", response_model=HealthResponse, summary="Проверка состояния сервиса")
async def health_check() -> HealthResponse | JSONResponse:
    """Возвращает состояние зависимостей приложения: PostgreSQL, Redis и GeoIP."""
    db_ok, redis_ok = await asyncio.gather(check_database(), check_redis())
    payload = HealthResponse(
        status="ok" if db_ok and redis_ok else "error",
        db="ok" if db_ok else "error",
        redis="ok" if redis_ok else "error",
        geoip=_is_geoip_available(),
    )
    if not (db_ok and redis_ok):
        return JSONResponse(status_code=503, content=payload.model_dump())
    return payload
