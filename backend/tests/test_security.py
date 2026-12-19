from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import jwt
import pytest

from app.core import security
from app.core.config import settings
from app.core.exceptions import ExpiredTokenError, TokenError


def test_hash_password_uses_argon2id() -> None:
    """
    Хэш пароля имеет формат Argon2id и успешно проверяется.
    """
    hashed = security.hash_password("strong-password-123")

    assert hashed.startswith("$argon2id$")
    assert security.verify_password("strong-password-123", hashed) is True
    assert security.verify_password("wrong-password", hashed) is False
    assert security.verify_password("strong-password-123", "not-a-valid-hash") is False


def test_password_hashes_are_salted_and_unique() -> None:
    """
    Одинаковые пароли дают разные хэши благодаря случайной соли.
    """
    first = security.hash_password("same-password")
    second = security.hash_password("same-password")

    assert first != second
    assert security.verify_password("same-password", first)
    assert security.verify_password("same-password", second)


def test_access_token_roundtrip() -> None:
    """
    Access-токен кодируется и декодируется с корректными claims.
    """
    user_id = uuid4()
    token = security.create_access_token(user_id)

    payload = security.decode_token(token, expected_type="access")

    assert payload.user_id == user_id
    assert payload.token_type == "access"
    assert payload.jti
    assert payload.expires_at > payload.issued_at
    assert payload.expires_at - payload.issued_at == timedelta(
        minutes=settings.access_token_expire_minutes
    )


def test_refresh_token_roundtrip_and_type_mismatch() -> None:
    """
    Refresh-токен декодируется только как refresh, но не как access.
    """
    user_id = uuid4()
    token = security.create_refresh_token(user_id)

    payload = security.decode_token(token, expected_type="refresh")

    assert payload.user_id == user_id
    assert payload.token_type == "refresh"
    assert payload.expires_at - payload.issued_at == timedelta(
        days=settings.refresh_token_expire_days
    )

    with pytest.raises(TokenError):
        security.decode_token(token, expected_type="access")


def test_expired_token_raises_expired_error() -> None:
    """
    Просроченный токен поднимает ExpiredTokenError.
    """
    token = security.create_access_token(
        uuid4(),
        expires_delta=timedelta(seconds=-5),
    )

    with pytest.raises(ExpiredTokenError):
        security.decode_token(token, expected_type="access")


def test_invalid_token_raises_token_error() -> None:
    """
    Мусорная строка и токен с чужим ключом отклоняются с TokenError.
    """
    with pytest.raises(TokenError):
        security.decode_token("not-a-jwt")

    foreign_token = jwt.encode(
        {
            "sub": str(uuid4()),
            "type": "access",
            "jti": uuid4().hex,
            "iat": datetime.now(UTC),
            "exp": datetime.now(UTC) + timedelta(minutes=5),
        },
        "another-secret-key-min-32-characters",
        algorithm=security.JWT_ALGORITHM,
    )
    with pytest.raises(TokenError):
        security.decode_token(foreign_token)


def test_token_refresh_has_unique_jti() -> None:
    """
    Каждый refresh-токен получает уникальный jti.
    """
    user_id = uuid4()

    first = security.decode_token(security.create_refresh_token(user_id))
    second = security.decode_token(security.create_refresh_token(user_id))

    assert first.jti != second.jti


def test_generate_api_key_format() -> None:
    """
    API-ключ имеет префикс shrt_, длину 37 и уникален при повторной генерации.
    """
    key = security.generate_api_key()

    assert key.startswith(security.API_KEY_PREFIX)
    assert len(key) == len(security.API_KEY_PREFIX) + security.API_KEY_RANDOM_PART_LENGTH
    assert security.generate_api_key() != key
    assert all(char.isalnum() or char in "_-" for char in key[len(security.API_KEY_PREFIX) :])


def test_api_key_prefix_and_hash() -> None:
    """
    Префикс ключа содержит 12 символов, а SHA-256 хэш детерминирован.
    """
    key = security.generate_api_key()
    prefix = security.extract_api_key_prefix(key)
    digest = security.hash_api_key(key)

    assert prefix == key[:12]
    assert len(prefix) == security.API_KEY_DISPLAY_LENGTH
    assert len(digest) == 64
    assert digest == security.hash_api_key(key)
    assert digest != key
    int(digest, 16)


def test_hash_ip_address_hides_raw_ip() -> None:
    """
    Хэш IP детерминирован, не содержит сырой IP и зависит от соли.
    """
    ip = "203.0.113.10"

    first = security.hash_ip_address(ip)
    second = security.hash_ip_address(ip)
    with_other_salt = security.hash_ip_address(ip, salt="other-salt")

    assert first == second
    assert len(first) == 64
    assert ip not in first
    assert first != with_other_salt


def test_visitor_hash_is_daily_and_stable() -> None:
    """
    Хэш посетителя стабилен в пределах дня и меняется на следующий день.
    """
    ip = "203.0.113.10"
    user_agent = "Mozilla/5.0 (X11; Linux x86_64)"
    day_one = date(2026, 1, 1)
    day_two = date(2026, 1, 2)

    first = security.compute_visitor_hash(ip, user_agent, on_date=day_one)
    second = security.compute_visitor_hash(ip, user_agent, on_date=day_one)
    next_day = security.compute_visitor_hash(ip, user_agent, on_date=day_two)
    other_ip = security.compute_visitor_hash("198.51.100.7", user_agent, on_date=day_one)

    assert first == second
    assert first != next_day
    assert first != other_ip
    assert len(first) == 64
    assert ip not in first
