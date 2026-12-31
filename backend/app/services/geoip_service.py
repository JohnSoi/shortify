"""
Сервис локального GeoIP на основе базы MaxMind GeoLite2 (``.mmdb``).
"""

import logging
from pathlib import Path
from typing import Any

from geoip2.database import Reader
from geoip2.errors import AddressNotFoundError

from app.core import (
    GEOIP_FALLBACK_LOOKUP_ERROR,
    GEOIP_FALLBACK_MISSING_DB,
    GEOIP_FALLBACK_OPEN_ERROR,
    record_geoip_fallback,
    settings,
)

from .types import GeoLocation

logger: logging.Logger = logging.getLogger(__name__)

geoip_reader: Any = None
geoip_reader_path: str | None = None


def get_geoip_reader() -> Any | None:
    """
    Лениво открывает и возвращает читатель базы GeoLite2.

    Returns:
        Any | None: Экземпляр ``geoip2.database.Reader`` или ``None``, если
        файл базы отсутствует или не может быть открыт.

    Notes:
        Путь берётся из ``GEOIP_DB_PATH``. При отсутствии файла сервис не
        падает и возвращает ``None`` (graceful fallback). При смене пути в
        настройках старый читатель закрывается и открывается новый.

    Examples:
        >>> reader = get_geoip_reader()
        >>> reader is None
        True
    """
    global geoip_reader, geoip_reader_path

    path: str = settings.geoip_db_path

    if not path or not Path(path).is_file():
        close_geoip_reader()
        record_geoip_fallback(GEOIP_FALLBACK_MISSING_DB)

        return None

    if geoip_reader is not None and geoip_reader_path == path:
        return geoip_reader

    close_geoip_reader()

    try:
        reader: Reader = Reader(path)
    except Exception:
        record_geoip_fallback(GEOIP_FALLBACK_OPEN_ERROR)
        logger.warning("Не удалось открыть базу GeoIP по пути %s", path, exc_info=True)

        return None

    geoip_reader = reader
    geoip_reader_path = path

    return geoip_reader


def close_geoip_reader() -> None:
    """
    Закрывает открытый читатель базы GeoLite2.

    Returns:
        None: Функция ничего не возвращает.

    Notes:
        Вызывается при завершении приложения и перед повторным открытием
        базы по другому пути. Ошибки закрытия игнорируются.

    Examples:
        >>> close_geoip_reader()
    """
    global geoip_reader, geoip_reader_path

    if geoip_reader is not None:
        try:
            geoip_reader.close()
        except Exception:
            logger.debug("Ошибка закрытия базы GeoIP", exc_info=True)

    geoip_reader = None
    geoip_reader_path = None


def lookup_ip_location(ip_address: str) -> GeoLocation | None:
    """
    Определяет страну и город IP-адреса по локальной базе GeoLite2.

    Args:
        ip_address: IP-адрес посетителя.

    Returns:
        GeoLocation | None: Страна и город либо ``None``, если база
        отсутствует, адрес не найден или чтение не удалось.

    Notes:
        Сырой IP-адрес не сохраняется — возвращаются только географические
        поля для записи в ``click_events``. Названия обрезаются до длин
        колонок БД (2, 100 и 100 символов).

    Examples:
        >>> lookup_ip_location("203.0.113.10") is None
        True
    """
    reader: Any | None = get_geoip_reader()

    if reader is None:
        return None

    try:
        response: Any = reader.city(ip_address)
    except AddressNotFoundError:
        return None
    except Exception:
        record_geoip_fallback(GEOIP_FALLBACK_LOOKUP_ERROR)
        logger.debug("Ошибка определения местоположения по базе GeoIP", exc_info=True)

        return None

    country_code: str | None = response.country.iso_code or response.registered_country.iso_code
    country_name: str | None = response.country.name or response.registered_country.name
    city_name: str | None = response.city.name if response.city is not None else None

    location: GeoLocation = GeoLocation(
        country_code=country_code[:2] if country_code else None,
        country_name=country_name[:100] if country_name else None,
        city=city_name[:100] if city_name else None,
    )

    return location
