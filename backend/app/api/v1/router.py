"""
Корневой роутер версии API v1.

Эндпоинты подключаются к ``api_router`` по мере реализации этапов.
"""

from fastapi import APIRouter

from .auth import router as auth_router

# Корневой роутер версии API v1. Эндпоинты подключаются по мере реализации этапов.
api_router: APIRouter = APIRouter(prefix="/api/v1")
api_router.include_router(auth_router)
