"""
Служебные утилиты сервисов Shortify: коды, кэш, UA, referer и периоды аналитики.
"""

import secrets
import uuid
from collections.abc import Mapping
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from user_agents import parse

from app.core import (
    InvalidExpirationError,
    InvalidQueryError,
    InvalidURLError,
    hash_password_async,
    settings,
    validate_url,
)
from app.models import ClickEvent, Link
from app.schemas import CityCount, CountryCount, NamedCount, TimeseriesPoint

from .consts import (
    ANALYTICS_DEFAULT_RANGE_DAYS,
    ANALYTICS_MAX_RANGE_DAYS,
    ANALYTICS_MIN_DATE,
    ANALYTICS_TOP_LIMIT,
    BASE62_ALPHABET,
    DEVICE_BOT,
    DEVICE_DESKTOP,
    DEVICE_MOBILE,
    DEVICE_OTHER,
    DEVICE_TABLET,
    DIRECT_REFERER_NAME,
    LINK_CACHE_KEY_PREFIX,
    QR_CACHE_KEY_PREFIX,
    UNKNOWN_GROUP_NAME,
)
from .types import AnalyticsPeriod, UserAgentInfo


def generate_short_code(length: int | None = None) -> str:
    """
    Генерирует случайный короткий код в алфавите Base62.

    Args:
        length: Длина кода. По умолчанию используется
            ``DEFAULT_CODE_LENGTH`` из настроек (7 символов).

    Returns:
        str: Случайная строка из символов ``0-9A-Za-z`` указанной длины.

    Notes:
        Использует криптостойкий генератор ``secrets.choice``. Уникальность
        кода обеспечивается на уровне сервиса повтором при коллизии.

    Examples:
        >>> code = generate_short_code()
        >>> len(code)
        7
    """
    code_length: int = length if length is not None else settings.default_code_length
    code: str = "".join(secrets.choice(BASE62_ALPHABET) for _ in range(code_length))

    return code


def build_link_cache_key(short_code: str) -> str:
    """
    Формирует ключ Redis для кэша редиректа короткой ссылки.

    Args:
        short_code: Короткий код или алиас ссылки (регистр не важен).

    Returns:
        str: Ключ вида ``link:{code_lower}``.

    Notes:
        Ключ используется для кэширования данных редиректа и их немедленной
        инвалидации при обновлении или удалении ссылки.

    Examples:
        >>> build_link_cache_key("Promo")
        'link:promo'
    """
    key: str = f"{LINK_CACHE_KEY_PREFIX}{short_code.lower()}"

    return key


async def invalidate_link_cache(redis: Any, short_code: str) -> None:
    """
    Удаляет закэшированные данные редиректа короткой ссылки из Redis.

    Args:
        redis: Асинхронный клиент Redis.
        short_code: Короткий код или алиас ссылки.

    Returns:
        None: Функция ничего не возвращает.

    Notes:
        Вызывается после обновления или удаления ссылки для мгновенного
        сброса кэша. Отсутствие ключа не является ошибкой.

    Examples:
        >>> await invalidate_link_cache(redis, "Promo")
    """
    key: str = build_link_cache_key(short_code)
    await redis.delete(key)


def build_qr_cache_key(short_code: str, fmt: str, size: int) -> str:
    """
    Формирует ключ Redis для кэша QR-кода ссылки.

    Args:
        short_code: Короткий код или алиас ссылки.
        fmt: Формат изображения (``svg`` или ``png``).
        size: Запрошенный размер стороны изображения в пикселях.

    Returns:
        str: Ключ вида ``qr:{code_lower}:{fmt}:{size}``.

    Notes:
        Сбрасывается при удалении ссылки через ``invalidate_qr_cache``.

    Examples:
        >>> build_qr_cache_key("Promo", "svg", 256)
        'qr:promo:svg:256'
    """
    key: str = f"{QR_CACHE_KEY_PREFIX}{short_code.lower()}:{fmt}:{size}"

    return key


async def invalidate_qr_cache(redis: Any, short_code: str) -> None:
    """
    Удаляет все закэшированные QR-коды короткой ссылки из Redis.

    Args:
        redis: Асинхронный клиент Redis.
        short_code: Короткий код или алиас ссылки.

    Returns:
        None: Функция ничего не возвращает.

    Notes:
        Удаляются все ключи с префиксом ``qr:{code_lower}:`` для любых
        форматов и размеров.

    Examples:
        >>> await invalidate_qr_cache(redis, "Promo")
    """
    pattern: str = f"{QR_CACHE_KEY_PREFIX}{short_code.lower()}:*"
    keys: list[str] = [key async for key in redis.scan_iter(match=pattern)]

    if keys:
        await redis.delete(*keys)


def normalize_referer_domain(referer: str | None) -> str | None:
    """
    Нормализует домен из заголовка ``Referer``.

    Args:
        referer: Значение заголовка ``Referer`` или ``None``.

    Returns:
        str | None: Домен в нижнем регистре без префикса ``www.`` (до 255
        символов) либо ``None`` для прямого перехода или некорректного
        значения.

    Notes:
        Схема и путь отбрасываются; значение без схемы разбирается как
        сетевой адрес.

    Examples:
        >>> normalize_referer_domain("https://www.Example.com/path?x=1")
        'example.com'
        >>> normalize_referer_domain(None) is None
        True
    """
    if not referer:
        return None

    candidate: str = referer.strip()

    if not candidate:
        return None

    source: str = candidate if "://" in candidate else f"//{candidate}"
    parsed = urlsplit(source)
    host: str = (parsed.hostname or "").lower()

    if not host:
        return None

    if host.startswith("www."):
        host = host[4:]

    if not host:
        return None

    return host[:255]


def normalize_ua_family(value: str) -> str | None:
    """
    Нормализует название семейства браузера или ОС из парсера User-Agent.

    Args:
        value: Сырое название семейства.

    Returns:
        str | None: Очищенное название до 64 символов либо ``None`` для
        пустого значения или ``Other``.

    Notes:
        Обрезка до 64 символов соответствует размеру колонок ``click_events``.

    Examples:
        >>> normalize_ua_family("  Chrome ")
        'Chrome'
        >>> normalize_ua_family("Other") is None
        True
    """
    family: str = str(value or "").strip()

    if not family or family == "Other":
        return None

    return family[:64]


def detect_device_type(parsed: Any) -> str:
    """
    Определяет тип устройства по разобранному User-Agent.

    Args:
        parsed: Результат ``user_agents.parse``.

    Returns:
        str: Тип устройства: ``desktop``, ``mobile``, ``tablet``, ``bot``
        или ``other``.

    Notes:
        Проверки выполняются в порядке приоритета: бот → планшет → мобильное
        → ПК → прочее.

    Examples:
        >>> info = parse("Mozilla/5.0 (Windows NT 10.0) Chrome/120.0")
        >>> detect_device_type(info)
        'desktop'
    """
    if parsed.is_bot:
        return DEVICE_BOT

    if parsed.is_tablet:
        return DEVICE_TABLET

    if parsed.is_mobile:
        return DEVICE_MOBILE

    if parsed.is_pc:
        return DEVICE_DESKTOP

    return DEVICE_OTHER


def parse_user_agent(user_agent: str) -> UserAgentInfo:
    """
    Разбирает строку User-Agent на браузер, ОС и тип устройства.

    Args:
        user_agent: Значение заголовка ``User-Agent`` (может быть пустым).

    Returns:
        UserAgentInfo: Названия браузера и ОС (``None`` для ``Other``) и тип
        устройства из ``desktop``, ``mobile``, ``tablet``, ``bot``, ``other``.

    Notes:
        Использует библиотеку ``user-agents``. Названия нормализуются через
        ``normalize_ua_family``, тип устройства — через ``detect_device_type``.

    Examples:
        >>> info = parse_user_agent("Mozilla/5.0 (Windows NT 10.0) Chrome/120.0")
        >>> info.device_type
        'desktop'
    """
    parsed: Any = parse(user_agent or "")
    info: UserAgentInfo = UserAgentInfo(
        browser=normalize_ua_family(str(parsed.browser.family or "")),
        os=normalize_ua_family(str(parsed.os.family or "")),
        device_type=detect_device_type(parsed),
    )

    return info


def validate_link_expires_at(expires_at: datetime | None) -> None:
    """
    Проверяет, что срок действия ссылки не раньше минимально допустимого.

    Args:
        expires_at: Срок действия ссылки в UTC или с часовым поясом, либо
            ``None`` для бессрочной ссылки.

    Returns:
        None: Функция ничего не возвращает.

    Raises:
        InvalidExpirationError: Если срок действия раньше текущего момента
            плюс ``settings.link_min_ttl_minutes`` минут.

    Notes:
        Наивные даты трактуются как UTC. Проверка используется при создании
        и обновлении ссылки, чтобы нельзя было создать уже истёкшую ссылку.

    Examples:
        >>> from datetime import UTC, datetime, timedelta
        >>> validate_link_expires_at(datetime.now(UTC) + timedelta(hours=2))
    """
    if expires_at is None:
        return

    normalized: datetime = expires_at if expires_at.tzinfo is not None else expires_at.replace(tzinfo=UTC)
    expires_at_utc: datetime = normalized.astimezone(UTC)
    minimum: datetime = datetime.now(UTC) + timedelta(minutes=settings.link_min_ttl_minutes)

    if expires_at_utc < minimum:
        raise InvalidExpirationError(
            f"Срок действия ссылки должен быть не ранее чем через {settings.link_min_ttl_minutes} мин."
        )


def apply_link_expiration_change(link: Link, raw_expires_at: Any) -> None:
    """
    Проверяет и применяет новый срок действия ссылки.

    Args:
        link: Обновляемая ORM-модель ссылки.
        raw_expires_at: Новое значение ``expires_at`` (``datetime`` или ``None``).

    Returns:
        None: Функция ничего не возвращает.

    Raises:
        InvalidExpirationError: Если значение не является датой или раньше
            минимально допустимого срока.

    Notes:
        Вынесена из ``apply_link_changes`` для удержания низкой
        цикломатической сложности. ``None`` снимает ограничение по сроку.

    Examples:
        >>> apply_link_expiration_change(link, datetime.now(UTC) + timedelta(hours=2))
    """
    if raw_expires_at is not None and not isinstance(raw_expires_at, datetime):
        raise InvalidExpirationError("Некорректный срок действия ссылки")

    validate_link_expires_at(raw_expires_at)
    link.expires_at = raw_expires_at


async def apply_link_changes(link: Link, changes: Mapping[str, Any]) -> None:
    """
    Применяет изменения полей ссылки к ORM-модели без коммита.

    Args:
        link: Обновляемая ORM-модель ссылки.
        changes: Словарь изменяемых полей (``original_url``, ``title``,
            ``is_active``, ``expires_at``, ``password``).

    Returns:
        None: Функция ничего не возвращает.

    Raises:
        InvalidURLError: Если новый ``original_url`` пустой или некорректен.
        InvalidExpirationError: Если новый ``expires_at`` раньше
            минимально допустимого срока.

    Notes:
        Вынесена из ``update_link`` для снижения цикломатической сложности.
        ``password=None`` снимает пароль, строка пароля хэшируется Argon2id.
        Отсутствие ключа в ``changes`` означает «не менять поле».

    Examples:
        >>> await apply_link_changes(link, {"title": "Новый заголовок"})
    """

    if "original_url" in changes:
        raw_url: Any = changes["original_url"]

        if raw_url is None:
            raise InvalidURLError("URL не может быть пустым")

        link.original_url = validate_url(str(raw_url))

    if "title" in changes:
        raw_title: Any = changes["title"]
        link.title = None if raw_title is None else str(raw_title)

    if "is_active" in changes:
        raw_active: Any = changes["is_active"]

        if raw_active is not None:
            link.is_active = bool(raw_active)

    if "expires_at" in changes:
        apply_link_expiration_change(link, changes["expires_at"])

    if "password" in changes:
        raw_password: Any = changes["password"]
        link.password_hash = None if raw_password is None else await hash_password_async(str(raw_password))


def resolve_analytics_period(
    from_date: date | None,
    to_date: date | None,
    tz_name: str,
) -> AnalyticsPeriod:
    """
    Проверяет и разрешает период аналитики в заданном часовом поясе.

    Args:
        from_date: Начальная дата (включительно) или ``None``.
        to_date: Конечная дата (включительно) или ``None``.
        tz_name: Имя часового пояса IANA (по умолчанию ``UTC``).

    Returns:
        AnalyticsPeriod: Даты периода, имя таймзоны и границы в UTC.

    Raises:
        InvalidQueryError: Если часовой пояс неизвестен, дата начала позже
            даты окончания, дата окончания в будущем, дата начала раньше
            ``ANALYTICS_MIN_DATE`` или диапазон длиннее
            ``ANALYTICS_MAX_RANGE_DAYS`` дней.

    Notes:
        Если даты не переданы, период по умолчанию — последние
        ``ANALYTICS_DEFAULT_RANGE_DAYS`` дней (включая сегодняшний день в
        часовом поясе ``tz_name``). Конец периода в UTC эксклюзивный (начало
        следующего дня). Максимальный диапазон — 366 дней, даты в будущем и
        раньше 1970-01-01 отклоняются с ``InvalidQueryError`` (``422``).

    Examples:
        >>> from datetime import date
        >>> period = resolve_analytics_period(date(2026, 1, 1), date(2026, 1, 2), "UTC")
        >>> period.start_date, period.end_date
        (datetime.date(2026, 1, 1), datetime.date(2026, 1, 2))
    """

    try:
        tz: ZoneInfo = ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise InvalidQueryError(f"Некорректная таймзона: {tz_name}") from exc

    today: date = datetime.now(tz).date()
    end_date: date = to_date if to_date is not None else today
    start_date: date = (
        from_date if from_date is not None else end_date - timedelta(days=ANALYTICS_DEFAULT_RANGE_DAYS - 1)
    )

    if start_date > end_date:
        raise InvalidQueryError("Дата начала не может быть позже даты окончания")

    if end_date > today:
        raise InvalidQueryError("Дата окончания не может быть в будущем")

    if start_date < ANALYTICS_MIN_DATE:
        raise InvalidQueryError(f"Дата начала не может быть раньше {ANALYTICS_MIN_DATE.isoformat()}")

    period_days: int = (end_date - start_date).days + 1

    if period_days > ANALYTICS_MAX_RANGE_DAYS:
        raise InvalidQueryError(f"Диапазон аналитики не может превышать {ANALYTICS_MAX_RANGE_DAYS} дней")

    start_utc: datetime = datetime.combine(start_date, time.min, tzinfo=tz).astimezone(UTC)
    end_utc: datetime = datetime.combine(
        end_date + timedelta(days=1),
        time.min,
        tzinfo=tz,
    ).astimezone(UTC)

    period: AnalyticsPeriod = AnalyticsPeriod(
        start_date=start_date,
        end_date=end_date,
        tz_name=tz_name,
        start_utc=start_utc,
        end_utc=end_utc,
    )

    return period


def build_click_conditions(link_id: uuid.UUID, *, period: AnalyticsPeriod) -> list[Any]:
    """
    Формирует условия SQL-фильтрации кликов по ссылке и периоду.

    Args:
        link_id: Идентификатор ссылки.
        period: Разрешённый период с границами в UTC.

    Returns:
        list[Any]: Список условий ``WHERE`` для запросов по ``ClickEvent``.

    Notes:
        Граница начала периода включается, граница конца — исключается.

    Examples:
        >>> conditions = build_click_conditions(link_id, period=period)  # doctest: +SKIP
    """
    conditions: list[Any] = [
        ClickEvent.link_id == link_id,
        ClickEvent.clicked_at >= period.start_utc,
        ClickEvent.clicked_at < period.end_utc,
    ]

    return conditions


async def fetch_click_totals(
    session: AsyncSession,
    *,
    conditions: list[Any],
) -> tuple[int, int]:
    """
    Возвращает общее и уникальное число кликов по условиям фильтра.

    Args:
        session: Асинхронная сессия SQLAlchemy.
        conditions: Условия ``WHERE`` для ``ClickEvent``.

    Returns:
        tuple[int, int]: Пара ``(total_clicks, unique_clicks)``.

    Notes:
        Уникальные клики считаются по ``COUNT(DISTINCT visitor_hash)``.

    Examples:
        >>> total, unique = await fetch_click_totals(session, conditions=conditions)  # doctest: +SKIP
    """
    totals_statement = select(
        func.count(ClickEvent.id),
        func.count(func.distinct(ClickEvent.visitor_hash)),
    ).where(*conditions)
    totals_row = (await session.execute(totals_statement)).one()
    total_clicks: int = int(totals_row[0] or 0)
    unique_clicks: int = int(totals_row[1] or 0)

    return total_clicks, unique_clicks


async def fetch_click_timeseries(
    session: AsyncSession,
    *,
    conditions: list[Any],
    period: AnalyticsPeriod,
) -> list[TimeseriesPoint]:
    """
    Строит временной ряд кликов по дням в часовом поясе периода.

    Args:
        session: Асинхронная сессия SQLAlchemy.
        conditions: Условия ``WHERE`` для ``ClickEvent``.
        period: Разрешённый период с датами и именем таймзоны.

    Returns:
        list[TimeseriesPoint]: Точки по каждому дню периода, включая дни с
        нулевым числом кликов.

    Notes:
        Группировка по дням выполняется в SQL через
        ``timezone(tz_name, clicked_at)``; пропущенные дни заполняются нулями.

    Examples:
        >>> points = await fetch_click_timeseries(
        ...     session,
        ...     conditions=conditions,
        ...     period=period,
        ... )  # doctest: +SKIP
    """
    local_day: Any = func.date(func.timezone(period.tz_name, ClickEvent.clicked_at))
    timeseries_statement = (
        select(
            local_day.label("day"),
            func.count(ClickEvent.id),
            func.count(func.distinct(ClickEvent.visitor_hash)),
        )
        .where(*conditions)
        .group_by(local_day)
        .order_by(local_day)
    )
    timeseries_rows = (await session.execute(timeseries_statement)).all()
    day_counts: dict[date, tuple[int, int]] = {}

    for row in timeseries_rows:
        raw_day: Any = row[0]
        day_value: date = date.fromisoformat(str(raw_day)) if not isinstance(raw_day, date) else raw_day
        day_counts[day_value] = (int(row[1]), int(row[2]))

    timeseries: list[TimeseriesPoint] = []
    current_day: date = period.start_date

    while current_day <= period.end_date:
        day_total, day_unique = day_counts.get(current_day, (0, 0))
        timeseries.append(
            TimeseriesPoint(
                date=current_day,
                clicks=day_total,
                unique_clicks=day_unique,
            )
        )
        current_day = current_day + timedelta(days=1)

    return timeseries


async def fetch_named_counts(
    session: AsyncSession,
    *,
    conditions: list[Any],
    group_expression: Any,
    limit: int | None = None,
) -> list[NamedCount]:
    """
    Считает количество кликов в группах по заданному выражению.

    Args:
        session: Асинхронная сессия SQLAlchemy.
        conditions: Условия ``WHERE`` для ``ClickEvent``.
        group_expression: SQL-выражение группировки (например, ``coalesce``).
        limit: Необязательное максимальное число групп (топ-N).

    Returns:
        list[NamedCount]: Срезы ``[{name, count}]``, отсортированные по
        убыванию количества кликов, затем по имени.

    Notes:
        Используется для срезов по referer, браузерам, ОС и устройствам.
        Имя группы приводится к строке.

    Examples:
        >>> slices = await fetch_named_counts(
        ...     session,
        ...     conditions=conditions,
        ...     group_expression=func.coalesce(ClickEvent.browser, "Unknown"),
        ... )  # doctest: +SKIP
    """
    count_expression: Any = func.count(ClickEvent.id)
    statement = (
        select(group_expression, count_expression)
        .where(*conditions)
        .group_by(group_expression)
        .order_by(count_expression.desc(), group_expression.asc())
    )

    if limit is not None:
        statement = statement.limit(limit)

    rows = (await session.execute(statement)).all()
    items: list[NamedCount] = [NamedCount(name=str(row[0]), count=int(row[1])) for row in rows]

    return items


async def fetch_referer_counts(
    session: AsyncSession,
    *,
    conditions: list[Any],
) -> list[NamedCount]:
    """
    Возвращает топ-10 доменов-источников переходов.

    Args:
        session: Асинхронная сессия SQLAlchemy.
        conditions: Условия ``WHERE`` для ``ClickEvent``.

    Returns:
        list[NamedCount]: Срезы по referer; прямые переходы имеют имя
        ``Direct``.

    Notes:
        Ограничение — ``ANALYTICS_TOP_LIMIT`` (10).

    Examples:
        >>> referers = await fetch_referer_counts(session, conditions=conditions)  # doctest: +SKIP
    """
    referer_name: Any = func.coalesce(ClickEvent.referer_domain, DIRECT_REFERER_NAME)
    referers: list[NamedCount] = await fetch_named_counts(
        session,
        conditions=conditions,
        group_expression=referer_name,
        limit=ANALYTICS_TOP_LIMIT,
    )

    return referers


async def fetch_browser_counts(
    session: AsyncSession,
    *,
    conditions: list[Any],
) -> list[NamedCount]:
    """
    Возвращает срез кликов по браузерам.

    Args:
        session: Асинхронная сессия SQLAlchemy.
        conditions: Условия ``WHERE`` для ``ClickEvent``.

    Returns:
        list[NamedCount]: Срезы по браузерам; пустые значения заменены на
        ``Unknown``.

    Notes:
        Использует ``fetch_named_counts`` без ограничения числа групп.

    Examples:
        >>> browsers = await fetch_browser_counts(session, conditions=conditions)  # doctest: +SKIP
    """
    browser_name: Any = func.coalesce(ClickEvent.browser, UNKNOWN_GROUP_NAME)
    browsers: list[NamedCount] = await fetch_named_counts(
        session,
        conditions=conditions,
        group_expression=browser_name,
    )

    return browsers


async def fetch_os_counts(
    session: AsyncSession,
    *,
    conditions: list[Any],
) -> list[NamedCount]:
    """
    Возвращает срез кликов по операционным системам.

    Args:
        session: Асинхронная сессия SQLAlchemy.
        conditions: Условия ``WHERE`` для ``ClickEvent``.

    Returns:
        list[NamedCount]: Срезы по ОС; пустые значения заменены на
        ``Unknown``.

    Notes:
        Использует ``fetch_named_counts`` без ограничения числа групп.

    Examples:
        >>> systems = await fetch_os_counts(session, conditions=conditions)  # doctest: +SKIP
    """
    os_name: Any = func.coalesce(ClickEvent.os, UNKNOWN_GROUP_NAME)
    operating_systems: list[NamedCount] = await fetch_named_counts(
        session,
        conditions=conditions,
        group_expression=os_name,
    )

    return operating_systems


async def fetch_device_counts(
    session: AsyncSession,
    *,
    conditions: list[Any],
) -> list[NamedCount]:
    """
    Возвращает срез кликов по типам устройств.

    Args:
        session: Асинхронная сессия SQLAlchemy.
        conditions: Условия ``WHERE`` для ``ClickEvent``.

    Returns:
        list[NamedCount]: Срезы по типам устройств; пустые значения заменены
        на ``Unknown``.

    Notes:
        Использует ``fetch_named_counts`` без ограничения числа групп.

    Examples:
        >>> devices = await fetch_device_counts(session, conditions=conditions)  # doctest: +SKIP
    """
    device_name: Any = func.coalesce(ClickEvent.device_type, UNKNOWN_GROUP_NAME)
    devices: list[NamedCount] = await fetch_named_counts(
        session,
        conditions=conditions,
        group_expression=device_name,
    )

    return devices


async def fetch_country_counts(
    session: AsyncSession,
    *,
    conditions: list[Any],
) -> list[CountryCount]:
    """
    Возвращает срез кликов по странам.

    Args:
        session: Асинхронная сессия SQLAlchemy.
        conditions: Условия ``WHERE`` для ``ClickEvent``.

    Returns:
        list[CountryCount]: Срезы ``[{code, name, count}]`` без записей с
        неизвестной страной.

    Notes:
        Группировка выполняется по паре ``country_code`` и ``country_name``;
        при отсутствии названия используется код страны.

    Examples:
        >>> countries = await fetch_country_counts(session, conditions=conditions)  # doctest: +SKIP
    """
    country_rows = (
        await session.execute(
            select(
                ClickEvent.country_code,
                ClickEvent.country_name,
                func.count(ClickEvent.id).label("country_count"),
            )
            .where(*conditions, ClickEvent.country_code.is_not(None))
            .group_by(ClickEvent.country_code, ClickEvent.country_name)
            .order_by(func.count(ClickEvent.id).desc(), ClickEvent.country_code.asc())
        )
    ).all()
    countries: list[CountryCount] = [
        CountryCount(
            code=str(row[0]).strip(),
            name=str(row[1] or row[0]).strip(),
            count=int(row[2]),
        )
        for row in country_rows
    ]

    return countries


async def fetch_city_counts(
    session: AsyncSession,
    *,
    conditions: list[Any],
) -> list[CityCount]:
    """
    Возвращает топ-10 городов по числу кликов.

    Args:
        session: Асинхронная сессия SQLAlchemy.
        conditions: Условия ``WHERE`` для ``ClickEvent``.

    Returns:
        list[CityCount]: Срезы ``[{country_code, name, count}]`` без записей
        с неизвестным городом.

    Notes:
        Ограничение — ``ANALYTICS_TOP_LIMIT`` (10); сортировка по убыванию
        количества кликов, затем по названию города.

    Examples:
        >>> cities = await fetch_city_counts(session, conditions=conditions)  # doctest: +SKIP
    """
    city_rows = (
        await session.execute(
            select(
                ClickEvent.country_code,
                ClickEvent.city,
                func.count(ClickEvent.id).label("city_count"),
            )
            .where(*conditions, ClickEvent.city.is_not(None))
            .group_by(ClickEvent.country_code, ClickEvent.city)
            .order_by(func.count(ClickEvent.id).desc(), ClickEvent.city.asc())
            .limit(ANALYTICS_TOP_LIMIT)
        )
    ).all()
    cities: list[CityCount] = [
        CityCount(
            country_code=str(row[0]).strip() if row[0] is not None else None,
            name=str(row[1]).strip(),
            count=int(row[2]),
        )
        for row in city_rows
    ]

    return cities
