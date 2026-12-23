"""
Точка входа FastAPI-приложения Shortify.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.redirect import router as redirect_router
from app.api.v1 import api_router, health_router
from app.core import (
    close_redis,
    dispose_database,
    register_exception_handlers,
    settings,
)
from app.services import close_geoip_reader


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """
    Управляет жизненным циклом внешних подключений приложения.

    Args:
        app: Экземпляр FastAPI, для которого выполняется lifespan-хук.

    Yields:
        None: Управление возвращается приложению на время его работы.

    Notes:
        После завершения работы приложения последовательно закрываются
        читатель базы GeoIP, соединение с Redis и пул соединений SQLAlchemy.

    Examples:
        >>> app = FastAPI(lifespan=lifespan)
    """
    yield
    close_geoip_reader()
    await close_redis()
    await dispose_database()


def create_app() -> FastAPI:
    """
    Создаёт и настраивает экземпляр FastAPI-приложения Shortify.

    Returns:
        FastAPI: Приложение с настроенным CORS, lifespan и подключёнными
        роутерами.

    Notes:
        Используется как фабрика для тестов и как основа модульного
        экземпляра ``app`` для Uvicorn. Новые роутеры подключаются здесь по
        мере реализации этапов.

    Examples:
        >>> app = create_app()
        >>> app.title
        'Shortify'
    """
    app: FastAPI = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health_router)
    app.include_router(api_router)
    app.include_router(redirect_router)

    register_exception_handlers(app)

    return app


app: FastAPI = create_app()
