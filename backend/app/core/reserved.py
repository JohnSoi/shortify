"""
Правила валидации URL и пользовательских алиасов коротких ссылок.
"""

import re
from urllib.parse import SplitResult, urlsplit

from app.core.config import settings
from app.core.exceptions import InvalidAliasError, InvalidURLError, ReservedAliasError

MAX_URL_LENGTH: int = 2048
ALIAS_MIN_LENGTH: int = 3
ALIAS_MAX_LENGTH: int = 32
ALIAS_PATTERN: re.Pattern[str] = re.compile(r"^[a-zA-Z0-9_-]{3,32}$")

# Зарезервированные пути (в нижнем регистре) — их нельзя занимать под алиасы
RESERVED_ALIASES: frozenset[str] = frozenset(
    {
        "api",
        "mcp",
        "docs",
        "redoc",
        "openapi.json",
        "health",
        "ready",
        "login",
        "register",
        "logout",
        "dashboard",
        "links",
        "keys",
        "settings",
        "analytics",
        "p",
        "expired",
        "404",
        "assets",
        "static",
        "favicon.ico",
        "robots.txt",
        "sitemap.xml",
        "admin",
    }
)


def is_reserved_alias(alias: str) -> bool:
    """
    Проверяет, является ли алиас зарезервированным системным путём.

    Args:
        alias: Проверяемый алиас.

    Returns:
        bool: ``True``, если алиас входит в ``RESERVED_ALIASES`` без учёта
        регистра, иначе ``False``.

    Notes:
        Сравнение выполняется в нижнем регистре, поэтому ``API`` и ``api``
        считаются одинаково зарезервированными.

    Examples:
        >>> is_reserved_alias("API")
        True
        >>> is_reserved_alias("promo")
        False
    """
    return alias.lower() in RESERVED_ALIASES


def validate_alias(alias: str) -> str:
    """
    Проверяет пользовательский алиас на формат и зарезервированность.

    Args:
        alias: Предложенный пользователем алиас.

    Returns:
        str: Исходный алиас без изменения регистра, если проверка пройдена.

    Raises:
        ReservedAliasError: Если алиас зарезервирован (без учёта регистра).
        InvalidAliasError: Если алиас не соответствует шаблону
            ``^[a-zA-Z0-9_-]{3,32}$``.

    Notes:
        Проверка зарезервированных слов выполняется первой, поэтому
        ``openapi.json`` или ``admin`` дают ``ReservedAliasError``, даже если
        строка не подходит под шаблон символов.

    Examples:
        >>> validate_alias("promo_2026")
        'promo_2026'
        >>> validate_alias("api")
        Traceback (most recent call last):
            ...
        app.core.exceptions.ReservedAliasError: ...
    """
    if is_reserved_alias(alias):
        raise ReservedAliasError(f"Алиас «{alias}» зарезервирован")
    if ALIAS_PATTERN.fullmatch(alias) is None:
        raise InvalidAliasError(
            f"Алиас должен содержать от {ALIAS_MIN_LENGTH} до {ALIAS_MAX_LENGTH} "
            "символов: латинские буквы, цифры, дефис или подчёркивание"
        )
    return alias


def validate_url(url: str, *, base_url: str | None = None) -> str:
    """
    Проверяет исходный URL на допустимость и отсутствие самоссылки.

    Args:
        url: Проверяемый URL.
        base_url: Базовый URL сервиса Shortify для проверки самоссылки.
            По умолчанию используется ``BASE_URL`` из настроек.

    Returns:
        str: URL с удалёнными ведущими и хвостовыми пробелами.

    Raises:
        InvalidURLError: Если URL пустой, длиннее 2048 символов, содержит
            пробелы или управляющие символы, имеет схему кроме ``http`` /
            ``https``, не содержит домен, содержит некорректный порт или
            ведёт на собственный хост ``base_url``.

    Notes:
        Схема сравнивается без учёта регистра, хост — без учёта регистра.
        Порт и путь при проверке самоссылки не учитываются: любой URL на тот
        же хост, что и ``base_url``, отклоняется.

    Examples:
        >>> validate_url("https://example.com/page")
        'https://example.com/page'
        >>> validate_url("https://short.example.com/abc", base_url="https://short.example.com")
        Traceback (most recent call last):
            ...
        app.core.exceptions.InvalidURLError: ...
    """
    candidate: str = url.strip()
    if not candidate:
        raise InvalidURLError("URL не может быть пустым")
    if len(candidate) > MAX_URL_LENGTH:
        raise InvalidURLError(
            f"Длина URL не должна превышать {MAX_URL_LENGTH} символов"
        )
    if any(char.isspace() or ord(char) < 32 for char in candidate):
        raise InvalidURLError("URL не должен содержать пробелы и управляющие символы")

    parsed: SplitResult = urlsplit(candidate)
    if parsed.scheme.lower() not in {"http", "https"}:
        raise InvalidURLError("URL должен начинаться с http:// или https://")
    if not parsed.netloc or not parsed.hostname:
        raise InvalidURLError("URL должен содержать домен")
    try:
        _ = parsed.port
    except ValueError as exc:
        raise InvalidURLError("URL содержит некорректный порт") from exc

    own_base: str = base_url if base_url is not None else settings.base_url
    own_host: str | None = urlsplit(own_base).hostname
    if own_host and parsed.hostname.lower() == own_host.lower():
        raise InvalidURLError("Нельзя создавать ссылку на собственный домен сервиса Shortify")

    return candidate
