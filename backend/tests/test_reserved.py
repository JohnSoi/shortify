"""
Тесты валидации URL и пользовательских алиасов.
"""

import pytest

from app.core import (
    ALIAS_MAX_LENGTH,
    MAX_URL_LENGTH,
    InvalidAliasError,
    InvalidURLError,
    ReservedAliasError,
    is_reserved_alias,
    validate_alias,
    validate_url,
)


def test_validate_url_accepts_http_and_https() -> None:
    """
    Корректные HTTP/HTTPS URL возвращаются без окружающих пробелов.
    """
    assert validate_url("https://example.com") == "https://example.com"
    assert (
        validate_url("http://example.com/path?x=1#hash")
        == "http://example.com/path?x=1#hash"
    )
    assert validate_url("  https://example.com/page  ") == "https://example.com/page"
    assert validate_url("HTTPS://EXAMPLE.COM/Path") == "HTTPS://EXAMPLE.COM/Path"


def test_validate_url_accepts_max_length() -> None:
    """
    URL длиной ровно MAX_URL_LENGTH символов считается допустимым.
    """
    prefix: str = "https://example.com/"
    url: str = prefix + "a" * (MAX_URL_LENGTH - len(prefix))

    assert len(url) == MAX_URL_LENGTH
    assert validate_url(url) == url

    with pytest.raises(InvalidURLError):
        validate_url(url + "a")


@pytest.mark.parametrize(
    "url",
    [
        "",
        "   ",
        "example.com",
        "javascript:alert(1)",
        "data:text/html,<h1>x</h1>",
        "file:///etc/passwd",
        "ftp://example.com/file",
        "https://",
        "https:///only-path",
        "https://exa mple.com",
        "https://example.com:bad",
    ],
)
def test_validate_url_rejects_invalid_urls(url: str) -> None:
    """
    Недопустимые схемы, пустые и повреждённые URL отклоняются.
    """
    with pytest.raises(InvalidURLError):
        validate_url(url, base_url="https://short.example.com")


def test_validate_url_rejects_self_loop() -> None:
    """
    Ссылка на собственный хост сервиса (в любом регистре) запрещена.
    """
    with pytest.raises(InvalidURLError):
        validate_url("https://short.example.com/abc", base_url="https://short.example.com")

    with pytest.raises(InvalidURLError):
        validate_url("http://SHORT.EXAMPLE.COM/abc", base_url="https://short.example.com")

    allowed: str = validate_url(
        "https://other.example.com/abc",
        base_url="https://short.example.com",
    )
    assert allowed == "https://other.example.com/abc"


@pytest.mark.parametrize(
    "alias",
    ["promo_2026", "abc", "a-b_C9", "A" * ALIAS_MAX_LENGTH],
)
def test_validate_alias_accepts_valid_aliases(alias: str) -> None:
    """
    Валидные алиасы возвращаются без изменения регистра.
    """
    assert validate_alias(alias) == alias


@pytest.mark.parametrize(
    "alias",
    ["ab", "a" * (ALIAS_MAX_LENGTH + 1), "bad alias", "bad.alias", "привет", ""],
)
def test_validate_alias_rejects_invalid_format(alias: str) -> None:
    """
    Алиасы с недопустимой длиной или символами отклоняются.
    """
    with pytest.raises(InvalidAliasError):
        validate_alias(alias)


@pytest.mark.parametrize("alias", ["api", "API", "Admin", "p", "openapi.json"])
def test_validate_alias_rejects_reserved_aliases(alias: str) -> None:
    """
    Зарезервированные системные пути отклоняются без учёта регистра.
    """
    with pytest.raises(ReservedAliasError):
        validate_alias(alias)


def test_is_reserved_alias_case_insensitive() -> None:
    """
    Проверка зарезервированности не зависит от регистра.
    """
    assert is_reserved_alias("API") is True
    assert is_reserved_alias("health") is True
    assert is_reserved_alias("promo") is False
