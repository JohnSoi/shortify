"""
Роуты управления короткими ссылками авторизованного пользователя.
"""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.consts import CACHE_CONTROL_HEADER
from app.api.deps import authorize_link_creation, require_auth
from app.api.utils import get_request_created_via
from app.core import (
    get_client_ip,
    get_db,
    get_redis,
    hash_ip_address,
    settings,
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
    QR_DEFAULT_SIZE,
    QR_MAX_SIZE,
    QR_MIN_SIZE,
    CreatedVia,
    LinkSort,
    LinkStatus,
    QrFormat,
    create_link,
    delete_link,
    get_owned_link,
    get_qr_image,
    list_links,
    update_link,
)

from .utils import build_link_response, build_short_url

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
    current_user: User = Depends(authorize_link_creation),
    session: AsyncSession = Depends(get_db),
) -> LinkResponse:
    """
    Создаёт короткую ссылку, привязанную к текущему пользователю.

    Args:
        payload: URL, необязательные алиас, заголовок, TTL и пароль.
        request: Входящий HTTP-запрос (для IP-хэша создателя).
        current_user: Владелец из JWT или API-ключа.
        session: Асинхронная сессия SQLAlchemy.

    Returns:
        LinkResponse: Созданная ссылка с флагом ``has_password``.

    Raises:
        InvalidURLError: Если URL некорректен.
        InvalidAliasError: Если алиас не соответствует формату.
        ReservedAliasError: Если алиас зарезервирован.
        ConflictError: Если алиас уже занят (без учёта регистра).
        ForbiddenError: Если у API-ключа нет scope ``links:write``.
        RateLimitExceededError: Если JWT-пользователь превысил лимит создания
            ссылок ``USER_CREATE_RATE_LIMIT``.

    Notes:
        Ссылки, созданные через аккаунт (JWT), получают
        ``created_via="web"`` и ограничиваются лимитом по ``user_id``; через
        API-ключ — ``created_via="api_key"`` и ограничиваются лимитом по ключу.
        Требуется scope ``links:write`` для API-ключей. Пароль хранится
        только как Argon2id-хэш.

    Examples:
        >>> response = await create_user_link(payload, request, current_user, session)
        >>> response.short_code
        'promo'
    """
    client_ip: str = get_client_ip(request)
    creator_ip_hash: str = hash_ip_address(client_ip)
    created_via: CreatedVia = get_request_created_via(request)

    link: Link = await create_link(
        session,
        owner_id=current_user.id,
        original_url=payload.original_url,
        custom_alias=payload.custom_alias,
        title=payload.title,
        expires_at=payload.expires_at,
        password=payload.password,
        created_via=created_via,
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
    current_user: User = Depends(require_auth("links:read")),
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
    current_user: User = Depends(require_auth("links:read")),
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


@router.get(
    "/{link_id}/qr",
    summary="QR-код ссылки",
    responses={200: {"content": {"image/svg+xml": {}, "image/png": {}}}},
)
async def get_link_qr_code(
    link_id: uuid.UUID,
    qr_format: QrFormat = Query(default="svg", alias="format", description="Формат: svg или png"),
    size: int = Query(default=QR_DEFAULT_SIZE, ge=QR_MIN_SIZE, le=QR_MAX_SIZE, description="Размер в пикселях"),
    current_user: User = Depends(require_auth("qr:read")),
    session: AsyncSession = Depends(get_db),
    redis: Any = Depends(get_redis),
) -> Response:
    """
    Возвращает QR-код короткой ссылки в формате SVG или PNG.

    Args:
        link_id: Идентификатор ссылки.
        qr_format: Формат изображения (``svg`` или ``png``).
        size: Размер стороны изображения в пикселях (128–1024).
        current_user: Авторизованный пользователь из JWT.
        session: Асинхронная сессия SQLAlchemy.
        redis: Асинхронный клиент Redis.

    Returns:
        Response: Байты изображения с соответствующим ``Content-Type`` и
        заголовком ``Cache-Control``.

    Raises:
        NotFoundError: Если ссылка не найдена или принадлежит другому
            пользователю.
        RequestValidationError: Если формат или размер вне допустимых
            значений (``422``).

    Notes:
        QR-код кодирует полный короткий URL ``BASE_URL/{short_code}`` и
        кэшируется в Redis по ключу ``qr:{code_lower}:{fmt}:{size}`` на
        ``QR_CACHE_TTL_SECONDS``. При удалении ссылки кэш QR очищается.

    Examples:
        >>> response = await get_link_qr_code(
        ...     link_id,
        ...     qr_format="png",
        ...     size=256,
        ...     current_user=user,
        ...     session=session,
        ...     redis=redis,
        ... )
        >>> response.media_type
        'image/png'
    """
    link: Link = await get_owned_link(
        session,
        link_id=link_id,
        owner_id=current_user.id,
    )
    image = await get_qr_image(
        redis,
        short_code=link.short_code,
        url=build_short_url(link.short_code),
        fmt=qr_format,
        size=size,
    )
    headers: dict[str, str] = {
        CACHE_CONTROL_HEADER: f"public, max-age={settings.qr_cache_ttl_seconds}",
    }

    return Response(
        content=image.content,
        media_type=image.media_type,
        headers=headers,
    )


@router.patch(
    "/{link_id}",
    response_model=LinkResponse,
    summary="Обновление ссылки",
)
async def update_user_link(
    link_id: uuid.UUID,
    payload: UpdateLinkRequest,
    current_user: User = Depends(require_auth("links:write")),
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
    current_user: User = Depends(require_auth("links:delete")),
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
