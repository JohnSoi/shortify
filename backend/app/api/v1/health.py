"""
Роуты для проверки состояния сервиса.
"""

import asyncio

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

import app.core as core

from .schemas import HealthResponse
from .utils import is_geoip_available

router: APIRouter = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse, summary="Проверка состояния сервиса")
async def health_check() -> HealthResponse | JSONResponse:
    """
    Возвращает состояние зависимостей приложения.

    Returns:
        HealthResponse | JSONResponse: При доступных PostgreSQL и Redis —
        ``HealthResponse`` со статусом ``ok`` (HTTP 200). Если хотя бы одна
        зависимость недоступна — ``JSONResponse`` со статусом ``error`` и
        HTTP 503.

    Notes:
        Проверки PostgreSQL и Redis выполняются параллельно через
        ``asyncio.gather``. Наличие файла GeoLite2 не влияет на итоговый
        статус: при его отсутствии приложение продолжает работать.

    Examples:
        >>> import asyncio
        >>> response = asyncio.run(health_check())
        >>> response.status
        'ok'
    """
    checks: tuple[bool, bool] = await asyncio.gather(
        core.check_database(),
        core.check_redis(),
    )
    db_ok, redis_ok = checks

    payload: HealthResponse = HealthResponse(
        status="ok" if db_ok and redis_ok else "error",
        db="ok" if db_ok else "error",
        redis="ok" if redis_ok else "error",
        geoip=is_geoip_available(),
    )

    if not (db_ok and redis_ok):
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(),
        )

    return payload
