"""
Корневой роутер версии API v1.

Эндпоинты подключаются к ``api_router`` по мере реализации этапов.
"""

from fastapi import APIRouter

from .analytics import router as analytics_router
from .api_keys import router as api_keys_router
from .auth import router as auth_router
from .links import router as links_router
from .public_links import router as public_links_router

# Корневой роутер версии API v1. Эндпоинты подключаются по мере реализации этапов.
api_router: APIRouter = APIRouter(prefix="/api/v1")
api_router.include_router(auth_router)
api_router.include_router(public_links_router)
api_router.include_router(links_router)
api_router.include_router(analytics_router)
api_router.include_router(api_keys_router)
