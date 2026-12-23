"""
Пользовательские типы пакета сервисов Shortify.
"""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

CreatedVia = Literal["guest", "web", "api_key", "mcp"]
LinkStatus = Literal["all", "active", "inactive", "expired"]
LinkSort = Literal["created_at", "clicks_count"]
QrFormat = Literal["svg", "png"]


@dataclass(frozen=True, slots=True)
class GeoLocation:
    """
    Географические данные IP-адреса из локальной базы GeoLite2.

    Attributes:
        country_code: Код страны ISO 3166-1 alpha-2 или ``None``.
        country_name: Название страны или ``None``.
        city: Название города или ``None``.

    Notes:
        Возвращается сервисом ``geoip_service``; при отсутствии базы или
        отсутствии данных все поля могут быть ``None``.
    """

    country_code: str | None
    country_name: str | None
    city: str | None


@dataclass(frozen=True, slots=True)
class UserAgentInfo:
    """
    Разобранные данные User-Agent посетителя.

    Attributes:
        browser: Название браузера или ``None``.
        os: Название операционной системы или ``None``.
        device_type: Тип устройства: ``desktop``, ``mobile``, ``tablet``,
            ``bot`` или ``other``.

    Notes:
        Используется при записи события клика в ``click_events``.
    """

    browser: str | None
    os: str | None
    device_type: str


@dataclass(frozen=True, slots=True)
class QrImage:
    """
    Сгенерированное изображение QR-кода.

    Attributes:
        content: Бинарное содержимое изображения.
        media_type: MIME-тип изображения (``image/svg+xml`` или ``image/png``).

    Notes:
        Возвращается сервисом ``qr_service`` и отдаётся эндпоинтом QR-кода.
    """

    content: bytes
    media_type: str


@dataclass(frozen=True, slots=True)
class AnalyticsPeriod:
    """
    Разрешённый период аналитики с границами в UTC.

    Attributes:
        start_date: Начальная дата периода в часовом поясе запроса.
        end_date: Конечная дата периода включительно в часовом поясе запроса.
        tz_name: Имя часового пояса IANA (например, ``UTC``).
        start_utc: Начало периода в UTC (включительно).
        end_utc: Конец периода в UTC (исключительно).

    Notes:
        Создаётся функцией ``resolve_analytics_period``; используется для
        фильтрации ``clicked_at`` и группировки временного ряда по дням.
    """

    start_date: date
    end_date: date
    tz_name: str
    start_utc: datetime
    end_utc: datetime
