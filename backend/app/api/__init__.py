"""
Пакет API-слоя Shortify.

Реэкспортирует роутеры, используемые за пределами пакета ``app.api``.
"""

from .metrics import router as metrics_router
from .redirect import router as redirect_router

__all__ = ["metrics_router", "redirect_router"]
