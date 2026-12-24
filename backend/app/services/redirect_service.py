"""
Сервис редиректов: кэширование ссылок в Redis и проверка пароля.
"""

from datetime import UTC, datetime
from typing import Any

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import (
    CACHE_NAME_REDIRECT,
    CACHE_RESULT_HIT,
    CACHE_RESULT_MISS,
    GoneError,
    NotFoundError,
    UnauthorizedError,
    record_cache_request,
    settings,
    verify_password_async,
)
from app.models import Link
from app.schemas import CachedLink

from .utils import build_link_cache_key


def build_cached_link(link: Link) -> CachedLink:
    """
    Преобразует ORM-модель ссылки в данные для кэша редиректа.

    Args:
        link: ORM-модель ``Link``.

    Returns:
        CachedLink: Представление без хэша пароля, но с флагом
        ``has_password``.

    Notes:
        Используется при прогреве кэша после чтения ссылки из PostgreSQL.

    Examples:
        >>> cached = build_cached_link(link)
        >>> cached.has_password is (link.password_hash is not None)
        True
    """
    cached: CachedLink = CachedLink(
        id=link.id,
        original_url=link.original_url,
        expires_at=link.expires_at,
        is_active=link.is_active,
        has_password=link.password_hash is not None,
        owner_id=link.owner_id,
    )

    return cached


def is_cached_link_expired(cached: CachedLink, *, now: datetime | None = None) -> bool:
    """
    Проверяет, истёк ли срок действия ссылки.

    Args:
        cached: Данные ссылки из кэша.
        now: Текущее время (UTC). По умолчанию ``datetime.now(UTC)``.

    Returns:
        bool: ``True``, если задан ``expires_at`` и он наступил.

    Notes:
        Ссылка с ``expires_at`` равным текущему моменту считается истёкшей
        (``expires_at <= now``).

    Examples:
        >>> is_cached_link_expired(CachedLink(...))  # doctest: +SKIP
        False
    """
    if cached.expires_at is None:
        return False

    current: datetime = now if now is not None else datetime.now(UTC)

    return cached.expires_at <= current


async def _get_cached_link(redis: Any, short_code: str) -> CachedLink | None:
    """
    Читает и разбирает данные ссылки из Redis.
    """
    key: str = build_link_cache_key(short_code)
    raw: Any = await redis.get(key)

    if raw is None:
        return None

    if isinstance(raw, bytes):
        raw_text: str = raw.decode("utf-8")
    else:
        raw_text = str(raw)

    try:
        cached: CachedLink = CachedLink.model_validate_json(raw_text)
    except ValidationError:
        await redis.delete(key)

        return None

    return cached


async def resolve_link_for_redirect(
    session: AsyncSession,
    redis: Any,
    short_code: str,
) -> CachedLink | None:
    """
    Возвращает данные ссылки для редиректа, используя кэш Redis и PostgreSQL.

    Args:
        session: Асинхронная сессия SQLAlchemy.
        redis: Асинхронный клиент Redis.
        short_code: Короткий код или алиас из пути запроса.

    Returns:
        CachedLink | None: Данные ссылки или ``None``, если ссылка не найдена.

    Notes:
        Сначала выполняется чтение ключа ``link:{code_lower}`` из Redis. При
        промахе ссылка ищется в PostgreSQL без учёта регистра, после чего её
        данные прогреваются в кэше на ``LINK_CACHE_TTL_SECONDS`` секунд.
        Несуществующие коды не кэшируются.

    Examples:
        >>> cached = await resolve_link_for_redirect(session, redis, "Promo")
        >>> cached.original_url if cached is not None else None
        'https://example.com'
    """
    cached: CachedLink | None = await _get_cached_link(redis, short_code)

    if cached is not None:
        record_cache_request(cache=CACHE_NAME_REDIRECT, result=CACHE_RESULT_HIT)

        return cached

    record_cache_request(cache=CACHE_NAME_REDIRECT, result=CACHE_RESULT_MISS)
    statement = select(Link).where(func.lower(Link.short_code) == short_code.lower())
    link: Link | None = await session.scalar(statement)

    if link is None:
        return None

    refreshed: CachedLink = build_cached_link(link)
    key: str = build_link_cache_key(short_code)
    await redis.set(
        key,
        refreshed.model_dump_json(),
        ex=settings.link_cache_ttl_seconds,
    )

    return refreshed


async def find_link_by_code(session: AsyncSession, short_code: str) -> Link | None:
    """
    Находит ссылку в PostgreSQL по короткому коду без учёта регистра.

    Args:
        session: Асинхронная сессия SQLAlchemy.
        short_code: Короткий код или алиас.

    Returns:
        Link | None: Найденная ORM-модель или ``None``.

    Notes:
        Используется проверкой пароля, где нужен актуальный ``password_hash``
        из базы данных.

    Examples:
        >>> link = await find_link_by_code(session, "Promo")
    """
    statement = select(Link).where(func.lower(Link.short_code) == short_code.lower())
    link: Link | None = await session.scalar(statement)

    return link


async def verify_link_password(
    session: AsyncSession,
    *,
    short_code: str,
    password: str,
) -> Link:
    """
    Проверяет доступность ссылки и корректность её пароля.

    Args:
        session: Асинхронная сессия SQLAlchemy.
        short_code: Короткий код или алиас ссылки.
        password: Введённый пользователем пароль.

    Returns:
        Link: Ссылка, разблокированная для перехода.

    Raises:
        NotFoundError: Если ссылка не найдена.
        GoneError: Если ссылка отключена или срок её действия истёк.
        UnauthorizedError: Если пароль неверен или ссылка не защищена
            паролем.

    Notes:
        Статус активности и срок действия проверяются до сверки пароля, чтобы
        не тратить ресурсы Argon2id на заведомо недоступные ссылки.

    Examples:
        >>> link = await verify_link_password(
        ...     session,
        ...     short_code="promo",
        ...     password="secret",
        ... )
        >>> link.original_url
        'https://example.com'
    """
    link: Link | None = await find_link_by_code(session, short_code)

    if link is None:
        raise NotFoundError("Ссылка не найдена")

    cached: CachedLink = build_cached_link(link)

    if not cached.is_active or is_cached_link_expired(cached):
        raise GoneError()

    if link.password_hash is None:
        raise UnauthorizedError("Неверный пароль")

    password_valid: bool = await verify_password_async(password, link.password_hash)

    if not password_valid:
        raise UnauthorizedError("Неверный пароль")

    return link
