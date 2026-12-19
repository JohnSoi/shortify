"""
Схемы запросов и ответов эндпоинтов API v1.
"""

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """
    Схема ответа эндпоинта проверки состояния сервиса.

    Attributes:
        status: Итоговый статус ``ok`` или ``error``.
        db: Статус PostgreSQL (``ok`` или ``error``).
        redis: Статус Redis (``ok`` или ``error``).
        geoip: Признак наличия файла локальной базы GeoLite2.
    """

    status: str
    db: str
    redis: str
    geoip: bool
