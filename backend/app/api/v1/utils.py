"""
Вспомогательные утилиты API v1.
"""

from pathlib import Path

from app.core import settings


def is_geoip_available() -> bool:
    """
    Проверяет наличие файла локальной базы GeoLite2 без его загрузки.

    Returns:
        bool: ``True``, если путь из настроек задан и указывает на
        существующий файл.

    Notes:
        Файл базы не открывается, поэтому проверка не создаёт нагрузку и
        безопасна при отсутствии GeoLite2.

    Examples:
        >>> is_geoip_available()
        False
    """
    path: str = settings.geoip_db_path

    return bool(path) and Path(path).is_file()
