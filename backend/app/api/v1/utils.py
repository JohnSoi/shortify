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
from app.models import ApiKey, Link
from app.schemas import ApiKeyCreateResponse, ApiKeyResponse, LinkResponse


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


def build_short_url(short_code: str) -> str:
    """
    Собирает полный короткий URL на основе ``BASE_URL``.

    Args:
        short_code: Короткий код или алиас ссылки.

    Returns:
        str: URL вида ``{BASE_URL}/{short_code}`` без двойных слэшей.

    Notes:
        Базовый URL берётся из настроек приложения ``BASE_URL``.

    Examples:
        >>> build_short_url("abc1234")
        'http://localhost:8080/abc1234'
    """
    base_url: str = settings.base_url.rstrip("/")
    short_url: str = f"{base_url}/{short_code}"

    return short_url


def build_link_response(link: Link) -> LinkResponse:
    """
    Преобразует ORM-модель ссылки в публичную схему ответа API.

    Args:
        link: ORM-модель ``Link``.

    Returns:
        LinkResponse: Схема без хэша пароля, но с флагом ``has_password`` и
        полным ``short_url``.

    Notes:
        Используется всеми эндпоинтами управления ссылками, чтобы ответы
        имели единый набор полей.

    Examples:
        >>> response = build_link_response(link)
        >>> response.has_password is (link.password_hash is not None)
        True
    """
    link_response: LinkResponse = LinkResponse(
        id=link.id,
        short_code=link.short_code,
        short_url=build_short_url(link.short_code),
        original_url=link.original_url,
        is_custom_alias=link.is_custom_alias,
        title=link.title,
        has_password=link.password_hash is not None,
        expires_at=link.expires_at,
        is_active=link.is_active,
        clicks_count=link.clicks_count,
        created_via=link.created_via,
        created_at=link.created_at,
        updated_at=link.updated_at,
    )

    return link_response


def build_api_key_response(api_key: ApiKey) -> ApiKeyResponse:
    """
    Преобразует ORM-модель API-ключа в публичную схему метаданных.

    Args:
        api_key: ORM-модель ``ApiKey``.

    Returns:
        ApiKeyResponse: Метаданные ключа без хэша и полного секрета.

    Notes:
        Используется списком ключей и как база для ответа создания.

    Examples:
        >>> response = build_api_key_response(api_key)
        >>> response.is_revoked is api_key.is_revoked
        True
    """
    api_key_response: ApiKeyResponse = ApiKeyResponse(
        id=api_key.id,
        name=api_key.name,
        prefix=api_key.prefix,
        scopes=list(api_key.scopes),
        expires_at=api_key.expires_at,
        last_used_at=api_key.last_used_at,
        is_revoked=api_key.is_revoked,
        created_at=api_key.created_at,
    )

    return api_key_response


def build_created_api_key_response(
    api_key: ApiKey,
    plain_key: str,
) -> ApiKeyCreateResponse:
    """
    Формирует ответ создания API-ключа с одноразовым полным секретом.

    Args:
        api_key: ORM-модель созданного ключа.
        plain_key: Полный секретный ключ ``shrt_...``.

    Returns:
        ApiKeyCreateResponse: Метаданные ключа и поле ``plain_key``.

    Notes:
        ``plain_key`` возвращается клиенту только этим ответом и не хранится
        в базе данных.

    Examples:
        >>> response = build_created_api_key_response(api_key, plain_key)
        >>> response.plain_key == plain_key
        True
    """
    metadata: ApiKeyResponse = build_api_key_response(api_key)
    created_response: ApiKeyCreateResponse = ApiKeyCreateResponse(
        **metadata.model_dump(),
        plain_key=plain_key,
    )

    return created_response
