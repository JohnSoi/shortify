"""
Сервис коротких ссылок: создание, список, обновление и удаление.
"""

import uuid
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.engine import ScalarResult
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import (
    AUDIT_ACTOR_ANONYMOUS,
    AUDIT_ACTOR_USER,
    AUDIT_ENTITY_LINK,
    AUDIT_EVENT_LINK_CREATE,
    AUDIT_EVENT_LINK_DELETE,
    AUDIT_EVENT_LINK_UPDATE,
    AUDIT_RESULT_SUCCESS,
    ConflictError,
    NotFoundError,
    hash_password_async,
    log_audit_event,
    record_link_created,
    settings,
    validate_alias,
    validate_url,
)
from app.models import Link

from .consts import DEFAULT_PAGE_SIZE, MAX_CODE_GENERATION_ATTEMPTS
from .types import CreatedVia, LinkSort, LinkStatus
from .utils import (
    apply_link_changes,
    generate_short_code,
    invalidate_link_cache,
    invalidate_qr_cache,
    validate_link_expires_at,
)


def _audit_link_created(link: Link, created_via: CreatedVia) -> None:
    """
    Записывает событие аудита о создании ссылки без секретов и URL.
    """
    log_audit_event(
        AUDIT_EVENT_LINK_CREATE,
        actor_type=AUDIT_ACTOR_USER if link.owner_id is not None else AUDIT_ACTOR_ANONYMOUS,
        actor_id=link.owner_id,
        entity_type=AUDIT_ENTITY_LINK,
        entity_id=link.id,
        result=AUDIT_RESULT_SUCCESS,
        details={
            "created_via": created_via,
            "is_custom_alias": link.is_custom_alias,
        },
    )


async def create_link(
    session: AsyncSession,
    *,
    owner_id: uuid.UUID | None,
    original_url: str,
    custom_alias: str | None = None,
    title: str | None = None,
    expires_at: datetime | None = None,
    password: str | None = None,
    created_via: CreatedVia = "web",
    creator_ip_hash: str | None = None,
) -> Link:
    """
    Создаёт короткую ссылку для пользователя или гостя.

    Args:
        session: Асинхронная сессия SQLAlchemy.
        owner_id: Идентификатор владельца или ``None`` для гостевой ссылки.
        original_url: Исходный URL (валидируется ``validate_url``).
        custom_alias: Необязательный пользовательский алиас.
        title: Необязательный заголовок или заметка.
        expires_at: Необязательный срок действия (UTC).
        password: Необязательный пароль ссылки (хэшируется Argon2id).
        created_via: Источник создания: ``guest``, ``web``, ``api_key`` или ``mcp``.
        creator_ip_hash: Солёный хэш IP создателя для аудита.

    Returns:
        Link: Созданная ORM-модель ссылки.

    Raises:
        InvalidURLError: Если URL не прошёл валидацию.
        InvalidExpirationError: Если срок действия раньше минимально
            допустимого (``LINK_MIN_TTL_MINUTES`` от текущего момента).
        InvalidAliasError: Если алиас не соответствует формату.
        ReservedAliasError: Если алиас зарезервирован.
        ConflictError: Если алиас уже занят или не удалось подобрать
            уникальный случайный код за отведённое число попыток.

    Notes:
        При отсутствии ``custom_alias`` генерируется случайный код Base62;
        при коллизии уникального индекса выполняется повторная попытка.
        Для пользовательского алиаса уникальность проверяется без учёта
        регистра.

    Examples:
        >>> link = await create_link(
        ...     session,
        ...     owner_id=user.id,
        ...     original_url="https://example.com",
        ...     custom_alias="promo",
        ... )
        >>> link.short_code
        'promo'
    """
    validated_url: str = validate_url(original_url)
    validate_link_expires_at(expires_at)
    password_hash: str | None = await hash_password_async(password) if password is not None else None

    if custom_alias is not None:
        alias: str = validate_alias(custom_alias)
        existing_id: uuid.UUID | None = await session.scalar(
            select(Link.id).where(func.lower(Link.short_code) == alias.lower())
        )

        if existing_id is not None:
            raise ConflictError("Алиас уже занят")

        link: Link = Link(
            owner_id=owner_id,
            short_code=alias,
            original_url=validated_url,
            is_custom_alias=True,
            title=title,
            password_hash=password_hash,
            expires_at=expires_at,
            created_via=created_via,
            creator_ip_hash=creator_ip_hash,
        )
        session.add(link)

        try:
            await session.commit()
        except IntegrityError as exc:
            await session.rollback()
            raise ConflictError("Алиас уже занят") from exc

        await session.refresh(link)
        record_link_created(created_via)
        _audit_link_created(link, created_via)

        return link

    for _ in range(MAX_CODE_GENERATION_ATTEMPTS):
        short_code: str = generate_short_code()
        generated_link: Link = Link(
            owner_id=owner_id,
            short_code=short_code,
            original_url=validated_url,
            is_custom_alias=False,
            title=title,
            password_hash=password_hash,
            expires_at=expires_at,
            created_via=created_via,
            creator_ip_hash=creator_ip_hash,
        )
        session.add(generated_link)

        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            continue

        await session.refresh(generated_link)
        record_link_created(created_via)
        _audit_link_created(generated_link, created_via)

        return generated_link

    raise ConflictError("Не удалось сгенерировать уникальный короткий код")


async def create_guest_link(
    session: AsyncSession,
    *,
    original_url: str,
    creator_ip_hash: str | None = None,
) -> Link:
    """
    Создаёт гостевую короткую ссылку со стандартным сроком жизни.

    Args:
        session: Асинхронная сессия SQLAlchemy.
        original_url: Исходный URL для сокращения.
        creator_ip_hash: Солёный хэш IP создателя для аудита.

    Returns:
        Link: Созданная гостевая ссылка с ``owner_id=None`` и
        ``created_via="guest"``.

    Raises:
        InvalidURLError: Если URL не прошёл валидацию.

    Notes:
        Срок действия вычисляется как ``now(UTC) + GUEST_LINK_TTL_DAYS``.
        Пользовательский алиас, пароль и заголовок для гостя недоступны.

    Examples:
        >>> link = await create_guest_link(session, original_url="https://example.com")
        >>> link.created_via
        'guest'
    """
    expires_at: datetime = datetime.now(UTC) + timedelta(days=settings.guest_link_ttl_days)
    link: Link = await create_link(
        session,
        owner_id=None,
        original_url=original_url,
        expires_at=expires_at,
        created_via="guest",
        creator_ip_hash=creator_ip_hash,
    )

    return link


async def get_owned_link(
    session: AsyncSession,
    *,
    link_id: uuid.UUID,
    owner_id: uuid.UUID,
) -> Link:
    """
    Возвращает ссылку владельца по идентификатору.

    Args:
        session: Асинхронная сессия SQLAlchemy.
        link_id: Идентификатор ссылки.
        owner_id: Идентификатор пользователя-владельца.

    Returns:
        Link: Найденная ссылка.

    Raises:
        NotFoundError: Если ссылка не существует или принадлежит другому
            пользователю.

    Notes:
        Чужие ссылки неотличимы от несуществующих (``404``), чтобы не
        раскрывать их наличие.

    Examples:
        >>> link = await get_owned_link(session, link_id=link_id, owner_id=user.id)
        >>> link.owner_id == user.id
        True
    """
    statement = select(Link).where(Link.id == link_id, Link.owner_id == owner_id)
    link: Link | None = await session.scalar(statement)

    if link is None:
        raise NotFoundError("Ссылка не найдена")

    return link


async def get_owned_link_by_code(
    session: AsyncSession,
    *,
    owner_id: uuid.UUID,
    short_code: str,
) -> Link:
    """
    Возвращает ссылку владельца по короткому коду без учёта регистра.

    Args:
        session: Асинхронная сессия SQLAlchemy.
        owner_id: Идентификатор владельца.
        short_code: Короткий код или алиас ссылки.

    Returns:
        Link: Найденная ссылка владельца.

    Raises:
        NotFoundError: Если ссылка не найдена или принадлежит другому
            пользователю.

    Notes:
        Используется MCP-инструментом ``get_link``, который принимает
        ``link_id`` или ``short_code``; чужие ссылки возвращают ``404``.

    Examples:
        >>> link = await get_owned_link_by_code(
        ...     session,
        ...     owner_id=user.id,
        ...     short_code="Promo",
        ... )
        >>> link.short_code
        'Promo'
    """
    statement = select(Link).where(
        func.lower(Link.short_code) == short_code.lower(),
        Link.owner_id == owner_id,
    )
    link: Link | None = await session.scalar(statement)

    if link is None:
        raise NotFoundError("Ссылка не найдена")

    return link


async def list_links(
    session: AsyncSession,
    *,
    owner_id: uuid.UUID,
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
    search: str | None = None,
    status: LinkStatus = "all",
    sort: LinkSort = "created_at",
) -> tuple[list[Link], int]:
    """
    Возвращает постраничный список ссылок владельца с фильтрами.

    Args:
        session: Асинхронная сессия SQLAlchemy.
        owner_id: Идентификатор пользователя-владельца.
        page: Номер страницы (с 1).
        page_size: Размер страницы.
        search: Необязательная строка поиска по коду, URL или заголовку.
        status: Фильтр статуса: ``all``, ``active``, ``inactive``, ``expired``.
        sort: Поле сортировки: ``created_at`` или ``clicks_count`` (по убыванию).

    Returns:
        tuple[list[Link], int]: Список ссылок текущей страницы и общее
        количество записей по фильтру.

    Notes:
        Активной считается включённая ссылка без истёкшего срока действия.
        Истёкшей — ссылка с ``expires_at <= now(UTC)``. Поиск выполняется
        без учёта регистра по подстроке.

    Examples:
        >>> links, total = await list_links(session, owner_id=user.id, page=1, page_size=20)
        >>> len(links) <= total
        True
    """
    conditions: list[Any] = [Link.owner_id == owner_id]
    now: datetime = datetime.now(UTC)

    if status == "active":
        conditions.append(Link.is_active.is_(True))
        conditions.append(or_(Link.expires_at.is_(None), Link.expires_at > now))
    elif status == "inactive":
        conditions.append(Link.is_active.is_(False))
    elif status == "expired":
        conditions.append(Link.expires_at.is_not(None))
        conditions.append(Link.expires_at <= now)

    search_term: str = search.strip() if search is not None else ""

    if search_term:
        pattern: str = f"%{search_term}%"
        conditions.append(
            or_(
                Link.short_code.ilike(pattern),
                Link.original_url.ilike(pattern),
                Link.title.ilike(pattern),
            )
        )

    order_by: list[Any]

    if sort == "clicks_count":
        order_by = [Link.clicks_count.desc(), Link.created_at.desc()]
    else:
        order_by = [Link.created_at.desc()]

    count_statement = select(func.count()).select_from(Link).where(*conditions)
    total_value: int | None = await session.scalar(count_statement)
    total: int = int(total_value or 0)

    offset: int = (page - 1) * page_size
    items_statement = select(Link).where(*conditions).order_by(*order_by).offset(offset).limit(page_size)
    result: ScalarResult[Link] = await session.scalars(items_statement)
    links: list[Link] = list(result.all())

    return links, total


async def update_link(
    session: AsyncSession,
    redis: Any,
    *,
    link_id: uuid.UUID,
    owner_id: uuid.UUID,
    changes: Mapping[str, Any],
) -> Link:
    """
    Частично обновляет ссылку владельца и инвалидирует кэш Redis.

    Args:
        session: Асинхронная сессия SQLAlchemy.
        redis: Асинхронный клиент Redis.
        link_id: Идентификатор обновляемой ссылки.
        owner_id: Идентификатор владельца.
        changes: Словарь изменяемых полей (ключи из
            ``original_url``, ``title``, ``is_active``, ``expires_at``,
            ``password``). Отсутствие ключа означает «не менять поле».

    Returns:
        Link: Обновлённая ORM-модель ссылки.

    Raises:
        NotFoundError: Если ссылка не найдена или принадлежит другому
            пользователю.
        InvalidURLError: Если новый ``original_url`` некорректен.
        InvalidExpirationError: Если новый ``expires_at`` раньше
            минимально допустимого срока.

    Notes:
        ``password=None`` снимает пароль, строка пароля хэшируется Argon2id.
        После успешного коммита ключ ``link:{code_lower}`` удаляется из Redis.

    Examples:
        >>> link = await update_link(
        ...     session,
        ...     redis,
        ...     link_id=link_id,
        ...     owner_id=user.id,
        ...     changes={"title": "Новый заголовок"},
        ... )
        >>> link.title
        'Новый заголовок'
    """
    link: Link = await get_owned_link(session, link_id=link_id, owner_id=owner_id)
    await apply_link_changes(link, changes)
    await session.commit()
    await session.refresh(link)
    await invalidate_link_cache(redis, link.short_code)
    log_audit_event(
        AUDIT_EVENT_LINK_UPDATE,
        actor_type=AUDIT_ACTOR_USER,
        actor_id=owner_id,
        entity_type=AUDIT_ENTITY_LINK,
        entity_id=link_id,
        result=AUDIT_RESULT_SUCCESS,
        details={
            "changed_fields": sorted(key for key in changes if key != "password"),
            "password_changed": "password" in changes,
        },
    )

    return link


async def delete_link(
    session: AsyncSession,
    redis: Any,
    *,
    link_id: uuid.UUID,
    owner_id: uuid.UUID,
) -> None:
    """
    Удаляет ссылку владельца и инвалидирует кэш Redis.

    Args:
        session: Асинхронная сессия SQLAlchemy.
        redis: Асинхронный клиент Redis.
        link_id: Идентификатор удаляемой ссылки.
        owner_id: Идентификатор владельца.

    Returns:
        None: Функция ничего не возвращает.

    Raises:
        NotFoundError: Если ссылка не найдена или принадлежит другому
            пользователю.

    Notes:
        События кликов удаляются каскадно на уровне внешнего ключа
        PostgreSQL. После коммита ключ ``link:{code_lower}`` удаляется из
        Redis.

    Examples:
        >>> await delete_link(session, redis, link_id=link_id, owner_id=user.id)
    """
    link: Link = await get_owned_link(session, link_id=link_id, owner_id=owner_id)
    short_code: str = link.short_code
    is_custom_alias: bool = link.is_custom_alias
    await session.delete(link)
    await session.commit()
    await invalidate_link_cache(redis, short_code)
    await invalidate_qr_cache(redis, short_code)
    log_audit_event(
        AUDIT_EVENT_LINK_DELETE,
        actor_type=AUDIT_ACTOR_USER,
        actor_id=owner_id,
        entity_type=AUDIT_ENTITY_LINK,
        entity_id=link_id,
        result=AUDIT_RESULT_SUCCESS,
        details={"is_custom_alias": is_custom_alias},
    )
