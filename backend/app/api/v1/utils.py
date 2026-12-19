"""
Вспомогательные утилиты API v1.
"""

from pathlib import Path

from fastapi import Response

from app.core import (
    REFRESH_COOKIE_NAME,
    REFRESH_COOKIE_PATH,
    SECONDS_PER_DAY,
    settings,
)


def is_geoip_available() -> bool:
    """
    Проверяет наличие файла локальной базы GeoLite2 без его загрузки.

    Returns:
        bool: ``True``, если путь из настроек задан и указывает на
        существующий файл.

    Notes:
        Файл базы не открывается, поэтому проверка не создаёт нагрузку и
        безопасна при отсутствии GeoLite2.

    Examples:
        >>> is_geoip_available()
        False
    """
    path: str = settings.geoip_db_path

    return bool(path) and Path(path).is_file()


def set_refresh_cookie(response: Response, refresh_token: str) -> None:
    """
    Устанавливает httpOnly cookie с refresh-токеном.

    Args:
        response: Объект ответа FastAPI.
        refresh_token: JWT refresh-токен.

    Notes:
        Cookie имеет путь ``/api/v1/auth``, ``HttpOnly``, ``SameSite=Lax`` и
        флаг ``Secure`` в продакшене (``ENVIRONMENT=production``). Срок жизни
        равен ``REFRESH_TOKEN_EXPIRE_DAYS`` суток.

    Examples:
        >>> from fastapi import Response
        >>> response = Response()
        >>> set_refresh_cookie(response, "refresh.jwt.token")
    """
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        max_age=settings.refresh_token_expire_days * SECONDS_PER_DAY,
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
        path=REFRESH_COOKIE_PATH,
    )


def clear_refresh_cookie(response: Response) -> None:
    """
    Удаляет refresh cookie из браузера клиента.

    Args:
        response: Объект ответа FastAPI.

    Notes:
        Путь и атрибуты cookie должны совпадать с установленными в
        ``set_refresh_cookie``, иначе браузер не удалит cookie.

    Examples:
        >>> from fastapi import Response
        >>> response = Response()
        >>> clear_refresh_cookie(response)
    """
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
    )
