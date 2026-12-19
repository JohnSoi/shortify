"""
Пакет первой версии API Shortify.

Реэкспортирует только роутеры, используемые за пределами пакета ``app.api.v1``.
"""

from .health import router as health_router
from .router import api_router

__all__ = ["api_router", "health_router"]
