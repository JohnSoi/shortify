"""
Правила валидации URL и пользовательских алиасов коротких ссылок.
"""

from urllib.parse import SplitResult, urlsplit

from .config import settings
from .consts import (
    ALIAS_MAX_LENGTH,
    ALIAS_MIN_LENGTH,
    ALIAS_PATTERN,
    ALLOWED_URL_SCHEMES,
    MAX_URL_LENGTH,
    RESERVED_ALIASES,
)
from .exceptions import InvalidAliasError, InvalidURLError, ReservedAliasError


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


def normalize_url_candidate(url: str) -> str:
    """
    Очищает URL от пробелов и проверяет базовые ограничения строки.

    Args:
        url: Исходная строка URL.

    Returns:
        str: URL без ведущих и хвостовых пробелов.

    Raises:
        InvalidURLError: Если URL пустой, длиннее 2048 символов или содержит
            пробелы и управляющие символы.

    Notes:
        Проверяет строку до разбора схемой и домена, чтобы отсечь заведомо
        некорректные значения.

    Examples:
        >>> normalize_url_candidate("  https://example.com  ")
        'https://example.com'
    """
    candidate: str = url.strip()

    if not candidate:
        raise InvalidURLError("URL не может быть пустым")

    if len(candidate) > MAX_URL_LENGTH:
        raise InvalidURLError(f"Длина URL не должна превышать {MAX_URL_LENGTH} символов")

    if any(char.isspace() or ord(char) < 32 for char in candidate):
        raise InvalidURLError("URL не должен содержать пробелы и управляющие символы")

    return candidate


def parse_valid_url(url: str) -> SplitResult:
    """
    Разбирает URL и проверяет схему, домен и корректность порта.

    Args:
        url: Очищенный URL без пробелов.

    Returns:
        SplitResult: Результат разбора ``urlsplit``.

    Raises:
        InvalidURLError: Если схема не ``http``/``https``, отсутствует домен
            или порт некорректен.

    Notes:
        Схема сравнивается без учёта регистра. Допустимые схемы задаются
        константой ``ALLOWED_URL_SCHEMES``.

    Examples:
        >>> parsed = parse_valid_url("https://example.com:8443/path")
        >>> parsed.hostname
        'example.com'
    """
    parsed: SplitResult = urlsplit(url)

    if parsed.scheme.lower() not in ALLOWED_URL_SCHEMES:
        raise InvalidURLError("URL должен начинаться с http:// или https://")

    if not parsed.netloc or not parsed.hostname:
        raise InvalidURLError("URL должен содержать домен")

    try:
        _ = parsed.port
    except ValueError as exc:
        raise InvalidURLError("URL содержит некорректный порт") from exc

    return parsed


def is_own_host(parsed: SplitResult, *, base_url: str | None = None) -> bool:
    """
    Проверяет, ведёт ли разобранный URL на собственный хост сервиса.

    Args:
        parsed: Результат разбора проверяемого URL.
        base_url: Базовый URL сервиса или ``None`` для значения из настроек.

    Returns:
        bool: ``True``, если хост URL совпадает с хостом ``base_url`` без
        учёта регистра.

    Notes:
        Пустой ``base_url`` или отсутствие хоста в нём считаются отсутствием
        самоссылки. Порт и путь не учитываются.

    Examples:
        >>> parsed = urlsplit("https://SHORT.EXAMPLE.COM/abc")
        >>> is_own_host(parsed, base_url="https://short.example.com")
        True
    """
    own_base: str = base_url if base_url is not None else settings.base_url
    own_host: str = (urlsplit(own_base).hostname if own_base else "") or ""
    target_host: str = (parsed.hostname or "").lower()

    return bool(own_host) and target_host == own_host.lower()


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
        Состоит из трёх шагов: нормализация строки
        (``normalize_url_candidate``), проверка структуры
        (``parse_valid_url``) и проверка самоссылки (``is_own_host``).

    Examples:
        >>> validate_url("https://example.com/page")
        'https://example.com/page'
        >>> validate_url("https://short.example.com/abc", base_url="https://short.example.com")
        Traceback (most recent call last):
            ...
        app.core.exceptions.InvalidURLError: ...
    """
    candidate: str = normalize_url_candidate(url)
    parsed: SplitResult = parse_valid_url(candidate)

    if is_own_host(parsed, base_url=base_url):
        raise InvalidURLError("Нельзя создавать ссылку на собственный домен сервиса Shortify")

    return candidate
