"""
Роут редиректа по короткому коду ``GET /{short_code}``.
"""

from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse, RedirectResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import redirect_rate_limit
from app.api.utils import build_no_store_headers, wants_json_response
from app.core import (
    GoneError,
    NotFoundError,
    RateLimitResult,
    get_db,
    get_redis,
)
from app.schemas import CachedLink
from app.services import is_cached_link_expired, resolve_link_for_redirect

from .consts import EXPIRED_PAGE_PATH, NOT_FOUND_PAGE_PATH, PASSWORD_PAGE_PATH_PREFIX

router: APIRouter = APIRouter(tags=["redirect"])


@router.get(
    "/{short_code}",
    summary="Переход по короткой ссылке",
    response_class=RedirectResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": "Ссылка защищена паролем (JSON)"},
        status.HTTP_404_NOT_FOUND: {"description": "Ссылка не найдена (JSON)"},
        status.HTTP_410_GONE: {"description": "Ссылка неактивна или истекла (JSON)"},
    },
)
async def redirect_short_code(
    short_code: str,
    request: Request,
    session: AsyncSession = Depends(get_db),
    redis: Any = Depends(get_redis),
    rate_limit_result: RateLimitResult = Depends(redirect_rate_limit),
) -> Response:
    """
    Перенаправляет клиента по короткому коду с учётом статуса и пароля.

    Args:
        short_code: Короткий код или пользовательский алиас из пути.
        request: Входящий HTTP-запрос (заголовок ``Accept``).
        session: Асинхронная сессия SQLAlchemy.
        redis: Асинхронный клиент Redis.
        rate_limit_result: Результат проверки лимита переходов по IP.

    Returns:
        Response: Для браузера — ``302 Found`` на целевой URL, ``/p/{code}``,
        ``/expired?code={code}`` или ``/404``. Для JSON-клиентов
        (``Accept: application/json``) — ``401`` с
        ``{"requires_password": true}``, ``404`` или ``410`` в едином формате
        ошибок.

    Raises:
        NotFoundError: Для JSON-клиентов, если ссылка не найдена.
        GoneError: Для JSON-клиентов, если ссылка отключена или истекла.
        RateLimitExceededError: Если превышен лимит переходов с IP.

    Notes:
        Данные ссылки читаются из Redis с прогревом кэша при промахе. Все
        редиректы помечаются ``Cache-Control: no-store``; ответы содержат
        заголовки ``X-RateLimit-*``. Фоновая запись клика подключается в
        этапе 5 вместе с сервисом аналитики.

    Examples:
        >>> response = await redirect_short_code(
        ...     "abc1234",
        ...     request,
        ...     session,
        ...     redis,
        ... )  # doctest: +SKIP
        >>> response.status_code
        302
    """
    cached: CachedLink | None = await resolve_link_for_redirect(session, redis, short_code)
    json_requested: bool = wants_json_response(request)

    if cached is None:
        if json_requested:
            raise NotFoundError("Ссылка не найдена")

        return RedirectResponse(
            url=NOT_FOUND_PAGE_PATH,
            status_code=status.HTTP_302_FOUND,
            headers=build_no_store_headers(rate_limit_result),
        )

    expired: bool = is_cached_link_expired(cached)

    if not cached.is_active or expired:
        if json_requested:
            raise GoneError()

        encoded_code: str = quote(short_code, safe="")
        expired_url: str = f"{EXPIRED_PAGE_PATH}?code={encoded_code}"

        return RedirectResponse(
            url=expired_url,
            status_code=status.HTTP_302_FOUND,
            headers=build_no_store_headers(rate_limit_result),
        )

    if cached.has_password:
        if json_requested:
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"requires_password": True},
                headers=build_no_store_headers(rate_limit_result),
            )

        encoded_code = quote(short_code, safe="")
        password_url: str = f"{PASSWORD_PAGE_PATH_PREFIX}{encoded_code}"

        return RedirectResponse(
            url=password_url,
            status_code=status.HTTP_302_FOUND,
            headers=build_no_store_headers(rate_limit_result),
        )

    return RedirectResponse(
        url=cached.original_url,
        status_code=status.HTTP_302_FOUND,
        headers=build_no_store_headers(rate_limit_result),
    )
