"""
Роуты управления короткими ссылками авторизованного пользователя.
"""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core import (
    get_client_ip,
    get_db,
    get_redis,
    hash_ip_address,
)
from app.models import Link, User
from app.schemas import (
    CreateLinkRequest,
    LinkListResponse,
    LinkResponse,
    UpdateLinkRequest,
)
from app.services import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    LinkSort,
    LinkStatus,
    create_link,
    delete_link,
    get_owned_link,
    list_links,
    update_link,
)

from .utils import build_link_response

router: APIRouter = APIRouter(prefix="/links", tags=["links"])


@router.post(
    "",
    response_model=LinkResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Создание короткой ссылки",
)
async def create_user_link(
    payload: CreateLinkRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> LinkResponse:
    """
    Создаёт короткую ссылку, привязанную к текущему пользователю.

    Args:
        payload: URL, необязательные алиас, заголовок, TTL и пароль.
        request: Входящий HTTP-запрос (для IP-хэша создателя).
        current_user: Авторизованный пользователь из JWT.
        session: Асинхронная сессия SQLAlchemy.

    Returns:
        LinkResponse: Созданная ссылка с флагом ``has_password``.

    Raises:
        InvalidURLError: Если URL некорректен.
        InvalidAliasError: Если алиас не соответствует формату.
        ReservedAliasError: Если алиас зарезервирован.
        ConflictError: Если алиас уже занят (без учёта регистра).

    Notes:
        Ссылки, созданные через веб-аккаунт, получают
        ``created_via="web"``. Пароль хранится только как Argon2id-хэш.

    Examples:
        >>> response = await create_user_link(payload, request, current_user, session)
        >>> response.short_code
        'promo'
    """
    client_ip: str = get_client_ip(request)
    creator_ip_hash: str = hash_ip_address(client_ip)

    link: Link = await create_link(
        session,
        owner_id=current_user.id,
        original_url=payload.original_url,
        custom_alias=payload.custom_alias,
        title=payload.title,
        expires_at=payload.expires_at,
        password=payload.password,
        created_via="web",
        creator_ip_hash=creator_ip_hash,
    )

    return build_link_response(link)


@router.get(
    "",
    response_model=LinkListResponse,
    summary="Список ссылок пользователя",
)
async def list_user_links(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
    search: str | None = Query(default=None, max_length=255),
    status_filter: LinkStatus = Query(default="all", alias="status"),
    sort: LinkSort = Query(default="created_at"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> LinkListResponse:
    """
    Возвращает постраничный список ссылок текущего пользователя.

    Args:
        page: Номер страницы (с 1).
        page_size: Размер страницы (1–100).
        search: Необязательная строка поиска по коду, URL или заголовку.
        status_filter: Фильтр статуса (``all``, ``active``, ``inactive``,
            ``expired``).
        sort: Поле сортировки (``created_at`` или ``clicks_count``).
        current_user: Авторизованный пользователь из JWT.
        session: Асинхронная сессия SQLAlchemy.

    Returns:
        LinkListResponse: Ссылки страницы и метаданные пагинации.

    Raises:
        UnauthorizedError: Если JWT отсутствует или недействителен.

    Notes:
        Возвращаются только ссылки текущего владельца; сортировка выполняется
        по убыванию выбранного поля.

    Examples:
        >>> response = await list_user_links(current_user=user, session=session)
        >>> response.page
        1
    """
    list_result: tuple[list[Link], int] = await list_links(
        session,
        owner_id=current_user.id,
        page=page,
        page_size=page_size,
        search=search,
        status=status_filter,
        sort=sort,
    )
    links, total = list_result
    pages: int = (total + page_size - 1) // page_size if total > 0 else 0
    items: list[LinkResponse] = [build_link_response(link) for link in links]

    response: LinkListResponse = LinkListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )

    return response


@router.get(
    "/{link_id}",
    response_model=LinkResponse,
    summary="Метаданные ссылки",
)
async def get_user_link(
    link_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> LinkResponse:
    """
    Возвращает метаданные одной ссылки текущего пользователя.

    Args:
        link_id: Идентификатор ссылки.
        current_user: Авторизованный пользователь из JWT.
        session: Асинхронная сессия SQLAlchemy.

    Returns:
        LinkResponse: Метаданные ссылки без хэша пароля.

    Raises:
        NotFoundError: Если ссылка не существует или принадлежит другому
            пользователю.

    Notes:
        Чужая ссылка возвращает ``404``, чтобы не раскрывать её наличие.

    Examples:
        >>> response = await get_user_link(link_id, current_user, session)
        >>> response.id == link_id
        True
    """
    link: Link = await get_owned_link(
        session,
        link_id=link_id,
        owner_id=current_user.id,
    )

    return build_link_response(link)


@router.patch(
    "/{link_id}",
    response_model=LinkResponse,
    summary="Обновление ссылки",
)
async def update_user_link(
    link_id: uuid.UUID,
    payload: UpdateLinkRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    redis: Any = Depends(get_redis),
) -> LinkResponse:
    """
    Частично обновляет ссылку текущего пользователя.

    Args:
        link_id: Идентификатор ссылки.
        payload: Поля для изменения.
        current_user: Авторизованный пользователь из JWT.
        session: Асинхронная сессия SQLAlchemy.
        redis: Асинхронный клиент Redis.

    Returns:
        LinkResponse: Обновлённая ссылка.

    Raises:
        NotFoundError: Если ссылка не найдена или принадлежит другому
            пользователю.
        InvalidURLError: Если новый URL некорректен.

    Notes:
        Переданные поля обновляются выборочно (``exclude_unset``). После
        обновления кэш редиректа ``link:{code_lower}`` инвалидируется.

    Examples:
        >>> response = await update_user_link(
        ...     link_id,
        ...     UpdateLinkRequest(title="Новый"),
        ...     current_user,
        ...     session,
        ...     redis,
        ... )
        >>> response.title
        'Новый'
    """
    changes: dict[str, Any] = payload.model_dump(exclude_unset=True)
    remove_password: bool = bool(changes.pop("remove_password", False))

    if remove_password:
        changes["password"] = None

    link: Link = await update_link(
        session,
        redis,
        link_id=link_id,
        owner_id=current_user.id,
        changes=changes,
    )

    return build_link_response(link)


@router.delete(
    "/{link_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Удаление ссылки",
)
async def delete_user_link(
    link_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    redis: Any = Depends(get_redis),
) -> None:
    """
    Удаляет ссылку текущего пользователя и сбрасывает кэш редиректа.

    Args:
        link_id: Идентификатор ссылки.
        current_user: Авторизованный пользователь из JWT.
        session: Асинхронная сессия SQLAlchemy.
        redis: Асинхронный клиент Redis.

    Returns:
        None: Ответ ``204 No Content`` без тела.

    Raises:
        NotFoundError: Если ссылка не найдена или принадлежит другому
            пользователю.

    Notes:
        Связанные события кликов удаляются каскадно средствами PostgreSQL.

    Examples:
        >>> await delete_user_link(link_id, current_user, session, redis)
    """
    await delete_link(
        session,
        redis,
        link_id=link_id,
        owner_id=current_user.id,
    )
