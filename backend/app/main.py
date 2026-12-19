from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.health import router as health_router
from app.api.v1.router import api_router
from app.core.config import settings
from app.core.database import dispose_database
from app.core.exceptions import register_exception_handlers
from app.core.redis import close_redis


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
        соединение с Redis и пул соединений SQLAlchemy.

    Examples:
        >>> app = FastAPI(lifespan=lifespan)
    """
    yield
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
    app = FastAPI(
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
    register_exception_handlers(app)

    return app


app = create_app()
