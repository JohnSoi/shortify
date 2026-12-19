from fastapi import APIRouter

# Корневой роутер версии API v1. Эндпоинты подключаются по мере реализации этапов.
api_router = APIRouter(prefix="/api/v1")
