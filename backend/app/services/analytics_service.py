"""
Сервис аналитики кликов: запись событий и агрегированные срезы.
"""

import logging
import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import (
    BACKGROUND_TASK_ANALYTICS_RECORD_CLICK,
    AsyncSessionLocal,
    compute_visitor_hash,
    record_background_error,
)
from app.models import ClickEvent, Link
from app.schemas import (
    AnalyticsResponse,
    CityCount,
    CountryCount,
    NamedCount,
    TimeseriesPoint,
)

from .geoip_service import lookup_ip_location
from .types import AnalyticsPeriod, GeoLocation
from .utils import (
    build_click_conditions,
    fetch_browser_counts,
    fetch_city_counts,
    fetch_click_timeseries,
    fetch_click_totals,
    fetch_country_counts,
    fetch_device_counts,
    fetch_os_counts,
    fetch_referer_counts,
    normalize_referer_domain,
    parse_user_agent,
    resolve_analytics_period,
)

logger: logging.Logger = logging.getLogger(__name__)


async def record_click(
    *,
    link_id: uuid.UUID,
    client_ip: str,
    user_agent: str,
    referer: str | None,
    clicked_at: datetime | None = None,
) -> None:
    """
    Записывает событие клика и атомарно увеличивает счётчик ссылки.

    Args:
        link_id: Идентификатор ссылки, по которой выполнен переход.
        client_ip: IP-адрес посетителя (не сохраняется в БД напрямую).
        user_agent: Строка ``User-Agent`` запроса.
        referer: Значение заголовка ``Referer`` или ``None``.
        clicked_at: Время клика (UTC). По умолчанию текущее время UTC.

    Returns:
        None: Функция ничего не возвращает.

    Notes:
        Вызывается через ``BackgroundTasks`` после отправки ответа клиенту,
        открывает собственную сессию БД. Сырой IP не сохраняется: в
        ``visitor_hash`` пишется суточный обезличенный хэш. Ошибки записи
        логируются и не ломают обработку запроса. Счётчик
        ``links.clicks_count`` инкрементируется атомарным ``UPDATE``.

    Examples:
        >>> await record_click(
        ...     link_id=link_id,
        ...     client_ip="203.0.113.10",
        ...     user_agent="Mozilla/5.0",
        ...     referer="https://example.com",
        ... )  # doctest: +SKIP
    """
    moment: datetime = clicked_at if clicked_at is not None else datetime.now(UTC)

    moment = moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment.astimezone(UTC)

    visitor_hash: str = compute_visitor_hash(client_ip, user_agent, on_date=moment.date())
    referer_domain: str | None = normalize_referer_domain(referer)
    agent_info = parse_user_agent(user_agent)
    location: GeoLocation | None = lookup_ip_location(client_ip)

    try:
        async with AsyncSessionLocal() as session:
            event: ClickEvent = ClickEvent(
                link_id=link_id,
                clicked_at=moment,
                visitor_hash=visitor_hash,
                referer_domain=referer_domain,
                browser=agent_info.browser,
                os=agent_info.os,
                device_type=agent_info.device_type,
                country_code=location.country_code if location is not None else None,
                country_name=location.country_name if location is not None else None,
                city=location.city if location is not None else None,
            )
            session.add(event)
            await session.execute(update(Link).where(Link.id == link_id).values(clicks_count=Link.clicks_count + 1))
            await session.commit()
    except Exception:
        record_background_error(BACKGROUND_TASK_ANALYTICS_RECORD_CLICK)
        logger.exception("Не удалось записать клик для ссылки %s", link_id)


async def get_link_analytics(
    session: AsyncSession,
    *,
    link_id: uuid.UUID,
    from_date: date | None = None,
    to_date: date | None = None,
    tz_name: str = "UTC",
) -> AnalyticsResponse:
    """
    Возвращает агрегированную аналитику кликов по ссылке за период.

    Args:
        session: Асинхронная сессия SQLAlchemy.
        link_id: Идентификатор ссылки.
        from_date: Начальная дата (включительно) или ``None``.
        to_date: Конечная дата (включительно) или ``None``.
        tz_name: Часовой пояс IANA для группировки по дням (по умолчанию UTC).

    Returns:
        AnalyticsResponse: Итоги, временной ряд и срезы по источникам,
        браузерам, ОС, устройствам, странам и городам.

    Raises:
        InvalidQueryError: Если часовой пояс неизвестен или диапазон дат
            некорректен.

    Notes:
        Временной ряд содержит все дни периода, включая дни без кликов.
        Уникальность считается по ``visitor_hash`` (суточный хэш).
        Срезы по referer и городам ограничены топ-10; ``null`` заменяется на
        ``Direct``/``Unknown`` для читаемости.

    Examples:
        >>> analytics = await get_link_analytics(session, link_id=link_id)
        >>> analytics.total_clicks >= analytics.unique_clicks
        True
    """
    period: AnalyticsPeriod = resolve_analytics_period(from_date, to_date, tz_name)
    conditions: list[Any] = build_click_conditions(link_id, period=period)

    totals: tuple[int, int] = await fetch_click_totals(session, conditions=conditions)
    total_clicks, unique_clicks = totals

    timeseries: list[TimeseriesPoint] = await fetch_click_timeseries(
        session,
        conditions=conditions,
        period=period,
    )
    referers: list[NamedCount] = await fetch_referer_counts(session, conditions=conditions)
    browsers: list[NamedCount] = await fetch_browser_counts(session, conditions=conditions)
    operating_systems: list[NamedCount] = await fetch_os_counts(session, conditions=conditions)
    devices: list[NamedCount] = await fetch_device_counts(session, conditions=conditions)
    countries: list[CountryCount] = await fetch_country_counts(session, conditions=conditions)
    cities: list[CityCount] = await fetch_city_counts(session, conditions=conditions)

    analytics: AnalyticsResponse = AnalyticsResponse(
        total_clicks=total_clicks,
        unique_clicks=unique_clicks,
        timeseries=timeseries,
        referers=referers,
        browsers=browsers,
        operating_systems=operating_systems,
        devices=devices,
        countries=countries,
        cities=cities,
    )

    return analytics
