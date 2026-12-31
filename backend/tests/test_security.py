"""
Тесты криптографических примитивов безопасности.
"""

from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

import jwt
import pytest

from app.core import (
    ExpiredTokenError,
    TokenError,
    TokenPayload,
    compute_visitor_hash,
    create_access_token,
    create_refresh_token,
    decode_token,
    extract_api_key_prefix,
    generate_api_key,
    hash_api_key,
    hash_ip_address,
    hash_password,
    hash_password_async,
    settings,
    verify_password,
    verify_password_async,
)


def test_hash_password_uses_argon2id() -> None:
    """
    Хэш пароля имеет формат Argon2id и успешно проверяется.
    """
    hashed: str = hash_password("strong-password-123")

    assert hashed.startswith("$argon2id$")
    assert verify_password("strong-password-123", hashed) is True
    assert verify_password("wrong-password", hashed) is False
    assert verify_password("strong-password-123", "not-a-valid-hash") is False


def test_password_hashes_are_salted_and_unique() -> None:
    """
    Одинаковые пароли дают разные хэши благодаря случайной соли.
    """
    first: str = hash_password("same-password")
    second: str = hash_password("same-password")

    assert first != second
    assert verify_password("same-password", first)
    assert verify_password("same-password", second)


async def test_async_password_helpers_run_roundtrip() -> None:
    """
    Асинхронные обёртки хэшируют и проверяют пароль вне event loop.
    """
    hashed: str = await hash_password_async("async-strong-password")
    wrong: bool = await verify_password_async("wrong-password", hashed)
    correct: bool = await verify_password_async("async-strong-password", hashed)

    assert hashed.startswith("$argon2id$")
    assert wrong is False
    assert correct is True


def test_access_token_roundtrip() -> None:
    """
    Access-токен кодируется и декодируется с корректными claims.
    """
    user_id: UUID = uuid4()
    token: str = create_access_token(user_id)

    payload: TokenPayload = decode_token(token, expected_type="access")

    assert payload.user_id == user_id
    assert payload.token_type == "access"
    assert payload.jti
    assert payload.expires_at > payload.issued_at
    assert payload.expires_at - payload.issued_at == timedelta(minutes=settings.access_token_expire_minutes)


def test_refresh_token_roundtrip_and_type_mismatch() -> None:
    """
    Refresh-токен декодируется только как refresh, но не как access.
    """
    user_id: UUID = uuid4()
    token: str = create_refresh_token(user_id)

    payload: TokenPayload = decode_token(token, expected_type="refresh")

    assert payload.user_id == user_id
    assert payload.token_type == "refresh"
    assert payload.family_id
    assert payload.expires_at - payload.issued_at == timedelta(days=settings.refresh_token_expire_days)

    with pytest.raises(TokenError):
        decode_token(token, expected_type="access")


def test_refresh_token_preserves_explicit_family_id() -> None:
    """
    Ротированный refresh-токен сохраняет идентификатор семейства.
    """
    token: str = create_refresh_token(uuid4(), family_id="refresh-family-1")
    payload: TokenPayload = decode_token(token, expected_type="refresh")

    assert payload.family_id == "refresh-family-1"


def test_expired_token_raises_expired_error() -> None:
    """
    Просроченный токен поднимает ExpiredTokenError.
    """
    token: str = create_access_token(
        uuid4(),
        expires_delta=timedelta(seconds=-5),
    )

    with pytest.raises(ExpiredTokenError):
        decode_token(token, expected_type="access")


def test_invalid_token_raises_token_error() -> None:
    """
    Мусорная строка и токен с чужим ключом отклоняются с TokenError.
    """
    with pytest.raises(TokenError):
        decode_token("not-a-jwt")

    foreign_token: str = jwt.encode(
        {
            "sub": str(uuid4()),
            "type": "access",
            "jti": uuid4().hex,
            "iat": datetime.now(UTC),
            "exp": datetime.now(UTC) + timedelta(minutes=5),
        },
        "another-secret-key-min-32-characters",
        algorithm=settings.jwt_algorithm,
    )
    with pytest.raises(TokenError):
        decode_token(foreign_token)


def test_token_refresh_has_unique_jti() -> None:
    """
    Каждый refresh-токен получает уникальный jti.
    """
    user_id: UUID = uuid4()

    first: TokenPayload = decode_token(create_refresh_token(user_id))
    second: TokenPayload = decode_token(create_refresh_token(user_id))

    assert first.jti != second.jti


def test_generate_api_key_format() -> None:
    """
    API-ключ имеет префикс shrt_, длину 37 и уникален при повторной генерации.
    """
    key: str = generate_api_key()

    assert key.startswith(settings.api_key_prefix)
    expected_length: int = len(settings.api_key_prefix) + settings.api_key_random_part_length
    assert len(key) == expected_length
    assert generate_api_key() != key
    assert all(char.isalnum() or char in "_-" for char in key[len(settings.api_key_prefix) :])


def test_api_key_prefix_and_hash() -> None:
    """
    Префикс ключа содержит 12 символов, а SHA-256 хэш детерминирован.
    """
    key: str = generate_api_key()
    prefix: str = extract_api_key_prefix(key)
    digest: str = hash_api_key(key)

    assert prefix == key[: settings.api_key_display_length]
    assert len(prefix) == settings.api_key_display_length
    assert len(digest) == 64
    assert digest == hash_api_key(key)
    assert digest != key
    int(digest, 16)


def test_hash_ip_address_hides_raw_ip() -> None:
    """
    Хэш IP детерминирован, не содержит сырой IP и зависит от соли.
    """
    ip: str = "203.0.113.10"

    first: str = hash_ip_address(ip)
    second: str = hash_ip_address(ip)
    with_other_salt: str = hash_ip_address(ip, salt="other-salt")

    assert first == second
    assert len(first) == 64
    assert ip not in first
    assert first != with_other_salt


def test_visitor_hash_is_daily_and_stable() -> None:
    """
    Хэш посетителя стабилен в пределах дня и меняется на следующий день.
    """
    ip: str = "203.0.113.10"
    user_agent: str = "Mozilla/5.0 (X11; Linux x86_64)"
    day_one: date = date(2026, 1, 1)
    day_two: date = date(2026, 1, 2)

    first: str = compute_visitor_hash(ip, user_agent, on_date=day_one)
    second: str = compute_visitor_hash(ip, user_agent, on_date=day_one)
    next_day: str = compute_visitor_hash(ip, user_agent, on_date=day_two)
    other_ip: str = compute_visitor_hash(
        "198.51.100.7",
        user_agent,
        on_date=day_one,
    )

    assert first == second
    assert first != next_day
    assert first != other_ip
    assert len(first) == 64
    assert ip not in first
