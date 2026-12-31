"""
Интеграционные тесты аутентификации: регистрация, вход, refresh и logout.
"""

from typing import Any
from uuid import uuid4

import pytest
from fastapi import status
from httpx import AsyncClient, Response
from sqlalchemy import select

from app.core import REFRESH_COOKIE_NAME, AsyncSessionLocal
from app.models import User
from app.services import auth_service as auth_service_module

TEST_PASSWORD: str = "strong-password-123"


def _unique_email() -> str:
    """
    Генерирует уникальный тестовый email.
    """
    return f"test-{uuid4().hex}@example.com"


def _assert_refresh_cookie_attributes(response: Response) -> None:
    """
    Проверяет атрибуты установленной refresh cookie.
    """
    set_cookie: str = response.headers.get("set-cookie", "").lower()

    assert f"{REFRESH_COOKIE_NAME}=" in set_cookie
    assert "httponly" in set_cookie
    assert "samesite=lax" in set_cookie
    assert "path=/api/v1/auth" in set_cookie


async def test_register_login_me_refresh_logout_flow(api_client: AsyncClient) -> None:
    """
    Полная цепочка: регистрация -> me -> логин -> refresh -> logout.
    """
    email: str = _unique_email()

    register_response: Response = await api_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": TEST_PASSWORD},
    )

    assert register_response.status_code == status.HTTP_201_CREATED
    register_body: dict[str, Any] = register_response.json()
    assert register_body["token_type"] == "bearer"
    assert register_body["user"]["email"] == email
    assert register_body["user"]["is_active"] is True
    _assert_refresh_cookie_attributes(register_response)

    access_token: str = register_body["access_token"]
    register_refresh: str | None = register_response.cookies.get(REFRESH_COOKIE_NAME)
    assert register_refresh

    me_response: Response = await api_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert me_response.status_code == status.HTTP_200_OK
    me_body: dict[str, Any] = me_response.json()
    assert me_body["id"] == register_body["user"]["id"]
    assert me_body["email"] == email

    login_response: Response = await api_client.post(
        "/api/v1/auth/login",
        json={"email": email.upper(), "password": TEST_PASSWORD},
    )

    assert login_response.status_code == status.HTTP_200_OK
    login_body: dict[str, Any] = login_response.json()
    assert login_body["user"]["id"] == register_body["user"]["id"]
    _assert_refresh_cookie_attributes(login_response)
    login_refresh: str | None = login_response.cookies.get(REFRESH_COOKIE_NAME)
    assert login_refresh

    refresh_response: Response = await api_client.post(
        "/api/v1/auth/refresh",
        cookies={REFRESH_COOKIE_NAME: login_refresh},
    )

    assert refresh_response.status_code == status.HTTP_200_OK
    refresh_body: dict[str, Any] = refresh_response.json()
    assert refresh_body["token_type"] == "bearer"
    assert refresh_body["access_token"]
    _assert_refresh_cookie_attributes(refresh_response)
    rotated_refresh: str | None = refresh_response.cookies.get(REFRESH_COOKIE_NAME)
    assert rotated_refresh
    assert rotated_refresh != login_refresh

    old_refresh_response: Response = await api_client.post(
        "/api/v1/auth/refresh",
        cookies={REFRESH_COOKIE_NAME: login_refresh},
    )

    assert old_refresh_response.status_code == status.HTTP_401_UNAUTHORIZED
    old_refresh_body: dict[str, Any] = old_refresh_response.json()
    assert old_refresh_body["error"]["code"] == "invalid_token"

    logout_response: Response = await api_client.post(
        "/api/v1/auth/logout",
        cookies={REFRESH_COOKIE_NAME: rotated_refresh},
    )

    assert logout_response.status_code == status.HTTP_204_NO_CONTENT
    assert logout_response.content == b""
    logout_cookie_header: str = logout_response.headers.get("set-cookie", "").lower()
    assert f"{REFRESH_COOKIE_NAME}=" in logout_cookie_header

    revoked_refresh_response: Response = await api_client.post(
        "/api/v1/auth/refresh",
        cookies={REFRESH_COOKIE_NAME: rotated_refresh},
    )

    assert revoked_refresh_response.status_code == status.HTTP_401_UNAUTHORIZED
    revoked_refresh_body: dict[str, Any] = revoked_refresh_response.json()
    assert revoked_refresh_body["error"]["code"] == "invalid_token"


async def test_duplicate_email_returns_conflict(api_client: AsyncClient) -> None:
    """
    Повторная регистрация с тем же email (в другом регистре) возвращает 409.
    """
    email: str = _unique_email()
    payload: dict[str, str] = {"email": email, "password": TEST_PASSWORD}

    first_response: Response = await api_client.post("/api/v1/auth/register", json=payload)
    second_response: Response = await api_client.post(
        "/api/v1/auth/register",
        json={"email": email.upper(), "password": TEST_PASSWORD},
    )

    assert first_response.status_code == status.HTTP_201_CREATED
    assert second_response.status_code == status.HTTP_409_CONFLICT
    body: dict[str, Any] = second_response.json()
    assert body["error"]["code"] == "conflict"


async def test_login_rejects_wrong_credentials(api_client: AsyncClient) -> None:
    """
    Неверный пароль и несуществующий email возвращают 401 с общим сообщением.
    """
    email: str = _unique_email()
    await api_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": TEST_PASSWORD},
    )

    wrong_password_response: Response = await api_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "another-password"},
    )
    unknown_email_response: Response = await api_client.post(
        "/api/v1/auth/login",
        json={"email": _unique_email(), "password": TEST_PASSWORD},
    )

    assert wrong_password_response.status_code == status.HTTP_401_UNAUTHORIZED
    assert unknown_email_response.status_code == status.HTTP_401_UNAUTHORIZED
    wrong_body: dict[str, Any] = wrong_password_response.json()
    unknown_body: dict[str, Any] = unknown_email_response.json()
    assert wrong_body["error"]["code"] == "unauthorized"
    assert unknown_body["error"]["code"] == "unauthorized"
    assert wrong_body["error"]["message"] == unknown_body["error"]["message"]


async def test_unknown_email_verifies_dummy_password_hash(
    api_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    Для несуществующего email выполняется проверка dummy Argon2id-хэша.
    """
    verified_hashes: list[str] = []

    async def fake_verify_password(_password: str, password_hash: str) -> bool:
        verified_hashes.append(password_hash)

        return False

    monkeypatch.setattr(auth_service_module, "verify_password_async", fake_verify_password)
    response: Response = await api_client.post(
        "/api/v1/auth/login",
        json={"email": _unique_email(), "password": TEST_PASSWORD},
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert verified_hashes == [auth_service_module.DUMMY_PASSWORD_HASH]


async def test_register_validation_errors(api_client: AsyncClient) -> None:
    """
    Некорректный email и слишком короткий пароль отклоняются с 422.
    """
    invalid_email_response: Response = await api_client.post(
        "/api/v1/auth/register",
        json={"email": "not-an-email", "password": TEST_PASSWORD},
    )
    short_password_response: Response = await api_client.post(
        "/api/v1/auth/register",
        json={"email": _unique_email(), "password": "short"},
    )

    assert invalid_email_response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert short_password_response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


async def test_me_requires_valid_access_token(api_client: AsyncClient) -> None:
    """
    /me отклоняет отсутствующий, мусорный и refresh-токены.
    """
    email: str = _unique_email()
    register_response: Response = await api_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": TEST_PASSWORD},
    )
    assert register_response.status_code == status.HTTP_201_CREATED
    register_refresh: str | None = register_response.cookies.get(REFRESH_COOKIE_NAME)
    assert register_refresh

    missing_response: Response = await api_client.get("/api/v1/auth/me")
    invalid_response: Response = await api_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer not-a-jwt"},
    )
    refresh_as_access_response: Response = await api_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {register_refresh}"},
    )

    assert missing_response.status_code == status.HTTP_401_UNAUTHORIZED
    assert invalid_response.status_code == status.HTTP_401_UNAUTHORIZED
    assert refresh_as_access_response.status_code == status.HTTP_401_UNAUTHORIZED
    missing_body: dict[str, Any] = missing_response.json()
    assert missing_body["error"]["code"] == "unauthorized"


async def test_refresh_without_cookie_returns_unauthorized(api_client: AsyncClient) -> None:
    """
    Refresh без cookie возвращает 401.
    """
    response: Response = await api_client.post("/api/v1/auth/refresh")

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    body: dict[str, Any] = response.json()
    assert body["error"]["code"] == "unauthorized"


async def test_inactive_user_cannot_login_or_call_me(api_client: AsyncClient) -> None:
    """
    Деактивированный пользователь получает 401 при входе и обращении к /me.
    """
    email: str = _unique_email()
    register_response: Response = await api_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": TEST_PASSWORD},
    )
    assert register_response.status_code == status.HTTP_201_CREATED
    register_body: dict[str, Any] = register_response.json()
    access_token: str = register_body["access_token"]

    async with AsyncSessionLocal() as session:
        user: User | None = await session.scalar(select(User).where(User.email == email))
        assert user is not None
        user.is_active = False
        await session.commit()

    me_response: Response = await api_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    login_response: Response = await api_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": TEST_PASSWORD},
    )

    assert me_response.status_code == status.HTTP_401_UNAUTHORIZED
    assert login_response.status_code == status.HTTP_401_UNAUTHORIZED
    login_body: dict[str, Any] = login_response.json()
    assert login_body["error"]["message"] == "Неверный email или пароль"


async def test_refresh_token_reuse_revokes_family_and_keeps_other_session(api_client: AsyncClient) -> None:
    """
    Повторное использование старого refresh-токена отзывает его семейство,
    не затрагивая другой независимый вход того же пользователя.
    """
    email: str = _unique_email()
    register_response: Response = await api_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": TEST_PASSWORD},
    )
    assert register_response.status_code == status.HTTP_201_CREATED
    first_refresh: str | None = register_response.cookies.get(REFRESH_COOKIE_NAME)
    assert first_refresh

    rotate_response: Response = await api_client.post(
        "/api/v1/auth/refresh",
        cookies={REFRESH_COOKIE_NAME: first_refresh},
    )
    assert rotate_response.status_code == status.HTTP_200_OK
    rotated_refresh: str | None = rotate_response.cookies.get(REFRESH_COOKIE_NAME)
    assert rotated_refresh
    assert rotated_refresh != first_refresh

    second_login: Response = await api_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": TEST_PASSWORD},
    )
    assert second_login.status_code == status.HTTP_200_OK
    other_session_refresh: str | None = second_login.cookies.get(REFRESH_COOKIE_NAME)
    assert other_session_refresh

    replay_response: Response = await api_client.post(
        "/api/v1/auth/refresh",
        cookies={REFRESH_COOKIE_NAME: first_refresh},
    )
    revoked_response: Response = await api_client.post(
        "/api/v1/auth/refresh",
        cookies={REFRESH_COOKIE_NAME: rotated_refresh},
    )
    other_session_response: Response = await api_client.post(
        "/api/v1/auth/refresh",
        cookies={REFRESH_COOKIE_NAME: other_session_refresh},
    )

    assert replay_response.status_code == status.HTTP_401_UNAUTHORIZED
    assert replay_response.json()["error"]["code"] == "invalid_token"
    assert revoked_response.status_code == status.HTTP_401_UNAUTHORIZED
    assert revoked_response.json()["error"]["code"] == "invalid_token"
    assert other_session_response.status_code == status.HTTP_200_OK
