"""
Публичные эндпоинты для гостевого создания коротких ссылок.
"""

from datetime import datetime
from typing import cast

from fastapi import APIRouter, BackgroundTasks, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import guest_create_rate_limit, password_attempt_rate_limit
from app.core import (
    RateLimitResult,
    get_client_ip,
    get_db,
    hash_ip_address,
)
from app.models import Link
from app.schemas import (
    GuestLinkCreateRequest,
    GuestLinkResponse,
    PasswordVerifyRequest,
    PasswordVerifyResponse,
)
from app.services import create_guest_link, record_click, verify_link_password

from .utils import build_short_url

router: APIRouter = APIRouter(prefix="/public", tags=["public"])


@router.post(
    "/links",
    response_model=GuestLinkResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Создание короткой ссылки гостем",
)
async def create_public_link(
    payload: GuestLinkCreateRequest,
    request: Request,
    session: AsyncSession = Depends(get_db),
    rate_limit_result: RateLimitResult = Depends(guest_create_rate_limit),
) -> GuestLinkResponse:
    """
    Создаёт гостевую короткую ссылку с суточным лимитом по IP.

    Args:
        payload: Строгий запрос, содержащий только ``original_url``.
        request: Входящий HTTP-запрос (для IP-хэша создателя).
        session: Асинхронная сессия SQLAlchemy.
        rate_limit_result: Результат проверки гостевой квоты.

    Returns:
        GuestLinkResponse: Код, короткий URL, срок действия и остаток квоты.

    Raises:
        InvalidURLError: Если URL не прошёл валидацию (код ``invalid_url``).
        RateLimitExceededError: Если IP исчерпал лимит ``GUEST_DAILY_LIMIT``
            за сутки UTC (``429``).

    Notes:
        Принимает только поле ``original_url``; лишние поля отклоняются с
        ``422`` благодаря ``extra="forbid"``. Сырой IP не сохраняется — в БД
        записывается только солёный SHA-256 хэш.

    Examples:
        >>> response = await create_public_link(
        ...     GuestLinkCreateRequest(original_url="https://example.com"),
        ...     request,
        ... )
        >>> response.quota_limit
        5
    """
    client_ip: str = get_client_ip(request)
    creator_ip_hash: str = hash_ip_address(client_ip)

    link: Link = await create_guest_link(
        session,
        original_url=payload.original_url,
        creator_ip_hash=creator_ip_hash,
    )
    expires_at: datetime = cast(datetime, link.expires_at)

    response: GuestLinkResponse = GuestLinkResponse(
        short_code=link.short_code,
        short_url=build_short_url(link.short_code),
        expires_at=expires_at,
        quota_remaining=rate_limit_result.remaining,
        quota_limit=rate_limit_result.limit,
    )

    return response


@router.post(
    "/links/{short_code}/verify",
    response_model=PasswordVerifyResponse,
    summary="Проверка пароля короткой ссылки",
)
async def verify_public_link_password(
    short_code: str,
    payload: PasswordVerifyRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_db),
    _rate_limit: RateLimitResult = Depends(password_attempt_rate_limit),
) -> PasswordVerifyResponse:
    """
    Проверяет пароль защищённой ссылки и возвращает целевой URL.

    Args:
        short_code: Короткий код или алиас ссылки.
        payload: Введённый пароль.
        request: Входящий HTTP-запрос (для записи клика).
        background_tasks: Фоновые задачи FastAPI (запись клика).
        session: Асинхронная сессия SQLAlchemy.
        _rate_limit: Зависимость rate limit по коду ссылки и IP.

    Returns:
        PasswordVerifyResponse: Исходный URL для перехода.

    Raises:
        NotFoundError: Если ссылка не найдена (``404``).
        GoneError: Если ссылка отключена или срок её действия истёк
            (``410``).
        UnauthorizedError: Если пароль неверен или ссылка не защищена
            паролем (``401``).
        RateLimitExceededError: Если превышен лимит попыток подбора пароля
            (``429`` с ``Retry-After`` и ``X-RateLimit-*``).

    Notes:
        Лимит считается по ключу ``rl:pwd:{code_lower}:{ip}`` (по умолчанию
        10 попыток за 10 минут). При верном пароле клик записывается фоновой
        задачей через ``BackgroundTasks``.

    Examples:
        >>> response = await verify_public_link_password(
        ...     "promo",
        ...     PasswordVerifyRequest(password="secret"),
        ...     request,
        ...     background_tasks,
        ...     session,
        ... )  # doctest: +SKIP
        >>> response.original_url
        'https://example.com'
    """
    link: Link = await verify_link_password(
        session,
        short_code=short_code,
        password=payload.password,
    )
    background_tasks.add_task(
        record_click,
        link_id=link.id,
        client_ip=get_client_ip(request),
        user_agent=request.headers.get("user-agent", ""),
        referer=request.headers.get("referer"),
    )
    verify_response: PasswordVerifyResponse = PasswordVerifyResponse(
        original_url=link.original_url,
    )

    return verify_response
