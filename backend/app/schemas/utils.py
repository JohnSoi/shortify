"""
Служебные функции валидации схем данных.
"""

from datetime import UTC, datetime

from .consts import EMAIL_MAX_LENGTH, EMAIL_PATTERN


def normalize_email(value: str) -> str:
    """
    Нормализует и валидирует email-адрес.

    Args:
        value: Исходная строка email из запроса.

    Returns:
        str: Email в нижнем регистре без окружающих пробелов.

    Raises:
        ValueError: Если длина превышает лимит или формат не соответствует
            шаблону ``local@domain.tld``.

    Notes:
        Используется в Pydantic-валидаторах схем регистрации и входа, чтобы
        хранить и сравнивать email в едином регистре.

    Examples:
        >>> normalize_email("  User@Example.COM ")
        'user@example.com'
    """
    normalized: str = value.strip().lower()

    if len(normalized) > EMAIL_MAX_LENGTH or EMAIL_PATTERN.fullmatch(normalized) is None:
        raise ValueError("Некорректный email")

    return normalized


def normalize_datetime(value: datetime) -> datetime:
    """
    Приводит дату и время к UTC с таймзоной.

    Args:
        value: Дата и время с таймзоной или без неё.

    Returns:
        datetime: Дата и время в UTC с таймзоной.

    Notes:
        Наивные значения трактуются как UTC согласно спецификации.

    Examples:
        >>> from datetime import datetime
        >>> normalize_datetime(datetime(2026, 1, 1, 12, 0))
        datetime.datetime(2026, 1, 1, 12, 0, tzinfo=datetime.timezone.utc)
    """
    if value.tzinfo is None:

        return value.replace(tzinfo=UTC)

    return value.astimezone(UTC)
