"""
Точка входа FastAPI-приложения Shortify.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.routing import Route

from app.api import metrics_router, redirect_router
from app.api.v1 import api_router, health_router
from app.core import (
    RequestContextMiddleware,
    close_redis,
    configure_logging,
    configure_sentry,
    configure_tracing,
    dispose_database,
    register_exception_handlers,
    settings,
    shutdown_tracing,
)
from app.mcp import mcp_http_app, mcp_server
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
        На время работы приложения запускается менеджер MCP-сессий для
        Streamable HTTP эндпоинта ``/mcp``. После завершения работы
        последовательно закрываются читатель базы GeoIP, соединение с Redis
        и пул соединений SQLAlchemy.

    Examples:
        >>> app = FastAPI(lifespan=lifespan)
    """
    async with mcp_server.session_manager.run():
        try:
            yield
        finally:
            close_geoip_reader()
            await close_redis()
            await dispose_database()
            shutdown_tracing()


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
    configure_logging()
    configure_sentry()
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
    app.add_middleware(RequestContextMiddleware)

    app.include_router(health_router)
    app.include_router(api_router)
    app.include_router(metrics_router)

    # MCP Streamable HTTP эндпоинт и редирект по коротким кодам подключаются
    # после API, чтобы не перехватывать системные пути.
    mcp_route: Route = Route("/mcp", endpoint=mcp_http_app, include_in_schema=False)
    app.router.routes.append(mcp_route)
    app.include_router(redirect_router)
    register_exception_handlers(app)
    configure_tracing(app)

    return app


app: FastAPI = create_app()
