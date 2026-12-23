"""
Роут аналитики кликов по короткой ссылке.
"""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_auth
from app.core import get_db
from app.models import User
from app.schemas import AnalyticsResponse
from app.services import get_link_analytics as collect_link_analytics
from app.services import get_owned_link

router: APIRouter = APIRouter(prefix="/links", tags=["analytics"])


@router.get(
    "/{link_id}/analytics",
    response_model=AnalyticsResponse,
    summary="Аналитика кликов по ссылке",
)
async def get_link_analytics(
    link_id: uuid.UUID,
    from_date: date | None = Query(default=None, alias="from", description="Начальная дата (включительно)"),
    to_date: date | None = Query(default=None, alias="to", description="Конечная дата (включительно)"),
    tz: str = Query(default="UTC", max_length=64, description="Часовой пояс IANA"),
    current_user: User = Depends(require_auth("analytics:read")),
    session: AsyncSession = Depends(get_db),
) -> AnalyticsResponse:
    """
    Возвращает агрегированную аналитику кликов по ссылке владельца.

    Args:
        link_id: Идентификатор ссылки.
        from_date: Начальная дата (включительно) или ``None`` (по умолчанию
            последние 7 дней).
        to_date: Конечная дата (включительно) или ``None`` (сегодня в
            часовом поясе ``tz``).
        tz: Часовой пояс IANA для границ периода и группировки по дням.
        current_user: Авторизованный пользователь из JWT.
        session: Асинхронная сессия SQLAlchemy.

    Returns:
        AnalyticsResponse: Итоги, временной ряд и срезы по источникам,
        браузерам, ОС, устройствам, странам и городам.

    Raises:
        NotFoundError: Если ссылка не найдена или принадлежит другому
            пользователю.
        InvalidQueryError: Если часовой пояс некорректен или дата начала
            позже даты окончания (``422``).

    Notes:
        Доступна только владельцу ссылки; чужие ссылки возвращают ``404``.
        Сырые IP-адреса посетителей не возвращаются и не хранятся.

    Examples:
        >>> analytics = await get_link_analytics(
        ...     link_id,
        ...     tz="UTC",
        ...     current_user=user,
        ...     session=session,
        ... )
        >>> analytics.total_clicks >= 0
        True
    """
    await get_owned_link(
        session,
        link_id=link_id,
        owner_id=current_user.id,
    )
    analytics: AnalyticsResponse = await collect_link_analytics(
        session,
        link_id=link_id,
        from_date=from_date,
        to_date=to_date,
        tz_name=tz,
    )

    return analytics
