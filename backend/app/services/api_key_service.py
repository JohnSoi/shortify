"""
Сервис API-ключей: создание, список, отзыв и проверка подлинности.
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.engine import ScalarResult
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import (
    AUDIT_ACTOR_USER,
    AUDIT_ENTITY_API_KEY,
    AUDIT_EVENT_API_KEY_CREATE,
    AUDIT_EVENT_API_KEY_REVOKE,
    AUDIT_RESULT_SUCCESS,
    NotFoundError,
    UnauthorizedError,
    extract_api_key_prefix,
    generate_api_key,
    hash_api_key,
    log_audit_event,
    settings,
)
from app.models import ApiKey, User


async def create_api_key(
    session: AsyncSession,
    *,
    owner_id: uuid.UUID,
    name: str,
    scopes: Sequence[str],
    expires_at: datetime | None = None,
) -> tuple[ApiKey, str]:
    """
    Создаёт новый API-ключ и возвращает его одноразовый секрет.

    Args:
        session: Асинхронная сессия SQLAlchemy.
        owner_id: Идентификатор владельца ключа.
        name: Человекочитаемое название ключа.
        scopes: Разрешённые области доступа.
        expires_at: Необязательный срок действия ключа (UTC).

    Returns:
        tuple[ApiKey, str]: Созданная ORM-модель и полный секретный ключ
        ``shrt_...``.

    Notes:
        В БД сохраняются только SHA-256 хэш ключа и его отображаемый префикс.
        Полный ключ возвращается вызывающему коду один раз и не хранится.

    Examples:
        >>> api_key, plain_key = await create_api_key(
        ...     session,
        ...     owner_id=user.id,
        ...     name="MCP",
        ...     scopes=["links:read"],
        ... )
        >>> plain_key.startswith("shrt_")
        True
    """
    plain_key: str = generate_api_key()
    api_key: ApiKey = ApiKey(
        owner_id=owner_id,
        name=name,
        prefix=extract_api_key_prefix(plain_key),
        key_hash=hash_api_key(plain_key),
        scopes=list(scopes),
        expires_at=expires_at,
    )
    session.add(api_key)
    await session.commit()
    await session.refresh(api_key)
    log_audit_event(
        AUDIT_EVENT_API_KEY_CREATE,
        actor_type=AUDIT_ACTOR_USER,
        actor_id=owner_id,
        entity_type=AUDIT_ENTITY_API_KEY,
        entity_id=api_key.id,
        result=AUDIT_RESULT_SUCCESS,
        details={
            "scopes": list(api_key.scopes),
            "has_expiration": api_key.expires_at is not None,
        },
    )

    return api_key, plain_key


async def list_api_keys(session: AsyncSession, *, owner_id: uuid.UUID) -> list[ApiKey]:
    """
    Возвращает список API-ключей владельца, включая отозванные.

    Args:
        session: Асинхронная сессия SQLAlchemy.
        owner_id: Идентификатор владельца.

    Returns:
        list[ApiKey]: Ключи владельца, отсортированные по дате создания
        (сначала новые).

    Notes:
        Возвращаются только метаданные; полный ключ и хэш в модели не
        раскрываются схемой ответа.

    Examples:
        >>> keys = await list_api_keys(session, owner_id=user.id)
        >>> isinstance(keys, list)
        True
    """
    statement = select(ApiKey).where(ApiKey.owner_id == owner_id).order_by(ApiKey.created_at.desc())
    result: ScalarResult[ApiKey] = await session.scalars(statement)
    keys: list[ApiKey] = list(result.all())

    return keys


async def get_owned_api_key(
    session: AsyncSession,
    *,
    key_id: uuid.UUID,
    owner_id: uuid.UUID,
) -> ApiKey:
    """
    Возвращает API-ключ владельца по идентификатору.

    Args:
        session: Асинхронная сессия SQLAlchemy.
        key_id: Идентификатор ключа.
        owner_id: Идентификатор владельца.

    Returns:
        ApiKey: Найденная ORM-модель ключа.

    Raises:
        NotFoundError: Если ключ не существует или принадлежит другому
            пользователю.

    Notes:
        Чужой ключ неотличим от несуществующего (``404``).

    Examples:
        >>> api_key = await get_owned_api_key(
        ...     session,
        ...     key_id=key_id,
        ...     owner_id=user.id,
        ... )
    """
    statement = select(ApiKey).where(
        ApiKey.id == key_id,
        ApiKey.owner_id == owner_id,
    )
    api_key: ApiKey | None = await session.scalar(statement)

    if api_key is None:
        raise NotFoundError("API-ключ не найден")

    return api_key


async def revoke_api_key(
    session: AsyncSession,
    *,
    key_id: uuid.UUID,
    owner_id: uuid.UUID,
) -> None:
    """
    Отзывает API-ключ владельца.

    Args:
        session: Асинхронная сессия SQLAlchemy.
        key_id: Идентификатор отзываемого ключа.
        owner_id: Идентификатор владельца.

    Returns:
        None: Функция ничего не возвращает.

    Raises:
        NotFoundError: Если ключ не существует или принадлежит другому
            пользователю.

    Notes:
        Отзыв идемпотентен: повторный вызов для уже отозванного ключа
        завершается успешно и сохраняет ``is_revoked=True``.

    Examples:
        >>> await revoke_api_key(session, key_id=key_id, owner_id=user.id)
    """
    api_key: ApiKey = await get_owned_api_key(
        session,
        key_id=key_id,
        owner_id=owner_id,
    )
    was_revoked: bool = api_key.is_revoked
    api_key.is_revoked = True
    await session.commit()
    log_audit_event(
        AUDIT_EVENT_API_KEY_REVOKE,
        actor_type=AUDIT_ACTOR_USER,
        actor_id=owner_id,
        entity_type=AUDIT_ENTITY_API_KEY,
        entity_id=key_id,
        result=AUDIT_RESULT_SUCCESS,
        details={"already_revoked": was_revoked},
    )


async def authenticate_api_key(session: AsyncSession, plain_key: str) -> ApiKey:
    """
    Проверяет API-ключ и обновляет ``last_used_at`` с троттлингом.

    Args:
        session: Асинхронная сессия SQLAlchemy.
        plain_key: Полный секретный API-ключ из заголовка запроса.

    Returns:
        ApiKey: Валидный активный API-ключ.

    Raises:
        UnauthorizedError: Если ключ имеет неверный формат, не найден,
            отозван, просрочен или владелец ключа неактивен.

    Notes:
        Сравнение выполняется по SHA-256 хэшу ключа. Время ``last_used_at``
        обновляется не чаще, чем раз в
        ``API_KEY_LAST_USED_THROTTLE_SECONDS`` секунд (по умолчанию 60).

    Examples:
        >>> api_key = await authenticate_api_key(session, plain_key)
        >>> api_key.is_revoked
        False
    """

    if not plain_key.startswith(settings.api_key_prefix):
        raise UnauthorizedError("Недействительный API-ключ")

    key_hash: str = hash_api_key(plain_key)
    statement = (
        select(ApiKey)
        .join(User, User.id == ApiKey.owner_id)
        .where(
            ApiKey.key_hash == key_hash,
            User.is_active.is_(True),
        )
    )
    api_key: ApiKey | None = await session.scalar(statement)

    if api_key is None:
        raise UnauthorizedError("Недействительный API-ключ")

    if api_key.is_revoked:
        raise UnauthorizedError("API-ключ отозван")

    now: datetime = datetime.now(UTC)

    if api_key.expires_at is not None and api_key.expires_at <= now:
        raise UnauthorizedError("Срок действия API-ключа истёк")

    throttle: timedelta = timedelta(seconds=settings.api_key_last_used_throttle_seconds)

    if api_key.last_used_at is None or now - api_key.last_used_at >= throttle:
        api_key.last_used_at = now
        await session.commit()

    return api_key
