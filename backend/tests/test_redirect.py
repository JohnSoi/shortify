"""
Интеграционные тесты редиректов, кэша Redis и проверки пароля ссылок.
"""

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from fastapi import status
from httpx import AsyncClient, Response
from sqlalchemy import select

from app.core import AsyncSessionLocal, redis_client, settings
from app.models import Link

TEST_PASSWORD: str = "strong-password-123"


def _unique_email() -> str:
    """
    Генерирует уникальный тестовый email.
    """
    return f"test-{uuid4().hex}@example.com"


async def _register_user(api_client: AsyncClient) -> str:
    """
    Регистрирует тестового пользователя и возвращает access-токен.
    """
    response: Response = await api_client.post(
        "/api/v1/auth/register",
        json={"email": _unique_email(), "password": TEST_PASSWORD},
    )
    assert response.status_code == status.HTTP_201_CREATED
    body: dict[str, Any] = response.json()

    return str(body["access_token"])


def _auth_headers(token: str) -> dict[str, str]:
    """
    Формирует заголовок Authorization с Bearer-токеном.
    """
    return {"Authorization": f"Bearer {token}"}


async def _create_link(
    api_client: AsyncClient,
    *,
    alias: str,
    original_url: str = "https://example.com/target",
    password: str | None = None,
) -> dict[str, Any]:
    """
    Создаёт пользовательскую ссылку через API и возвращает тело ответа.
    """
    token: str = await _register_user(api_client)
    payload: dict[str, Any] = {
        "original_url": original_url,
        "custom_alias": alias,
    }

    if password is not None:
        payload["password"] = password

    response: Response = await api_client.post(
        "/api/v1/links",
        headers=_auth_headers(token),
        json=payload,
    )
    assert response.status_code == status.HTTP_201_CREATED
    body: dict[str, Any] = response.json()

    return body


async def _force_expire_link(alias: str) -> None:
    """
    Переводит срок действия ссылки в прошлое напрямую в БД для тестов.
    """
    async with AsyncSessionLocal() as session:
        link: Link | None = await session.scalar(select(Link).where(Link.short_code == alias))
        assert link is not None
        link.expires_at = datetime(2020, 1, 1, tzinfo=UTC)
        await session.commit()


async def test_redirect_serves_from_cache_with_case_insensitive_code(api_client: AsyncClient) -> None:
    """
    Первый редирект прогревает Redis-кэш, а повторный обслуживается из кэша.
    """
    await _create_link(
        api_client,
        alias="cache-link",
        original_url="https://example.com/old",
    )

    first_response: Response = await api_client.get("/cache-link", follow_redirects=False)

    assert first_response.status_code == status.HTTP_302_FOUND
    assert first_response.headers["location"] == "https://example.com/old"
    assert first_response.headers["cache-control"] == "no-store"
    assert first_response.headers["x-ratelimit-limit"] == str(settings.redirect_rate_limit)
    assert int(first_response.headers["x-ratelimit-remaining"]) >= 0
    assert first_response.headers["x-ratelimit-reset"]

    cache_key: str = "link:cache-link"
    raw_cached: Any = await redis_client.get(cache_key)
    assert raw_cached is not None
    ttl: int = int(await redis_client.ttl(cache_key))
    assert 0 < ttl <= settings.link_cache_ttl_seconds

    async with AsyncSessionLocal() as session:
        stored: Link | None = await session.scalar(select(Link).where(Link.short_code == "cache-link"))
        assert stored is not None
        stored.original_url = "https://example.com/changed-directly"
        await session.commit()

    cached_response: Response = await api_client.get("/CACHE-LINK", follow_redirects=False)

    assert cached_response.status_code == status.HTTP_302_FOUND
    assert cached_response.headers["location"] == "https://example.com/old"


async def test_redirect_cache_invalidated_by_owner_update(api_client: AsyncClient) -> None:
    """
    Обновление и удаление ссылки владельцем мгновенно сбрасывают кэш редиректа.
    """
    token: str = await _register_user(api_client)
    create_response: Response = await api_client.post(
        "/api/v1/links",
        headers=_auth_headers(token),
        json={
            "original_url": "https://example.com/old",
            "custom_alias": "owner-cache",
        },
    )
    assert create_response.status_code == status.HTTP_201_CREATED
    link_id: str = create_response.json()["id"]

    warm_response: Response = await api_client.get("/owner-cache", follow_redirects=False)
    assert warm_response.status_code == status.HTTP_302_FOUND
    assert warm_response.headers["location"] == "https://example.com/old"

    patch_response: Response = await api_client.patch(
        f"/api/v1/links/{link_id}",
        headers=_auth_headers(token),
        json={"original_url": "https://example.com/new"},
    )
    assert patch_response.status_code == status.HTTP_200_OK
    assert await redis_client.get("link:owner-cache") is None

    updated_response: Response = await api_client.get("/owner-cache", follow_redirects=False)
    assert updated_response.status_code == status.HTTP_302_FOUND
    assert updated_response.headers["location"] == "https://example.com/new"

    delete_response: Response = await api_client.delete(
        f"/api/v1/links/{link_id}",
        headers=_auth_headers(token),
    )
    assert delete_response.status_code == status.HTTP_204_NO_CONTENT

    after_delete_response: Response = await api_client.get("/owner-cache", follow_redirects=False)
    assert after_delete_response.status_code == status.HTTP_302_FOUND
    assert after_delete_response.headers["location"] == "/404"


async def test_redirect_handles_invalid_cached_json(api_client: AsyncClient) -> None:
    """
    Повреждённые данные в Redis удаляются, и ссылка читается из PostgreSQL.
    """
    await _create_link(api_client, alias="broken-cache", original_url="https://example.com/ok")
    await redis_client.set("link:broken-cache", "{not-json", ex=60)

    response: Response = await api_client.get("/broken-cache", follow_redirects=False)

    assert response.status_code == status.HTTP_302_FOUND
    assert response.headers["location"] == "https://example.com/ok"
    refreshed: Any = await redis_client.get("link:broken-cache")
    assert refreshed is not None
    assert '"original_url":"https://example.com/ok"' in str(refreshed)


async def test_redirect_not_found_for_browser_and_json(api_client: AsyncClient) -> None:
    """
    Неизвестный код: браузер получает 302 на /404, JSON-клиент — 404.
    """
    browser_response: Response = await api_client.get(
        "/missing-code",
        headers={"Accept": "text/html"},
        follow_redirects=False,
    )
    json_response: Response = await api_client.get(
        "/missing-code",
        headers={"Accept": "application/json"},
        follow_redirects=False,
    )

    assert browser_response.status_code == status.HTTP_302_FOUND
    assert browser_response.headers["location"] == "/404"
    assert browser_response.headers["cache-control"] == "no-store"
    assert browser_response.headers["x-ratelimit-limit"] == str(settings.redirect_rate_limit)

    assert json_response.status_code == status.HTTP_404_NOT_FOUND
    body: dict[str, Any] = json_response.json()
    assert body["error"]["code"] == "not_found"
    assert json_response.headers["x-ratelimit-limit"] == str(settings.redirect_rate_limit)


async def test_redirect_inactive_link_for_browser_and_json(api_client: AsyncClient) -> None:
    """
    Отключённая ссылка ведёт браузер на /expired, а JSON-клиент получает 410.
    """
    token: str = await _register_user(api_client)
    create_response: Response = await api_client.post(
        "/api/v1/links",
        headers=_auth_headers(token),
        json={"original_url": "https://example.com/off", "custom_alias": "inactive-link"},
    )
    assert create_response.status_code == status.HTTP_201_CREATED
    link_id: str = create_response.json()["id"]
    warm_response: Response = await api_client.get("/inactive-link", follow_redirects=False)
    assert warm_response.status_code == status.HTTP_302_FOUND
    assert warm_response.headers["location"] == "https://example.com/off"
    assert await redis_client.get("link:inactive-link") is not None

    patch_response: Response = await api_client.patch(
        f"/api/v1/links/{link_id}",
        headers=_auth_headers(token),
        json={"is_active": False},
    )
    assert patch_response.status_code == status.HTTP_200_OK
    assert await redis_client.get("link:inactive-link") is None

    browser_response: Response = await api_client.get(
        "/inactive-link",
        headers={"Accept": "text/html"},
        follow_redirects=False,
    )
    json_response: Response = await api_client.get(
        "/inactive-link",
        headers={"Accept": "application/json"},
        follow_redirects=False,
    )

    assert browser_response.status_code == status.HTTP_302_FOUND
    assert browser_response.headers["location"] == "/expired?code=inactive-link"
    assert browser_response.headers["cache-control"] == "no-store"
    assert json_response.status_code == status.HTTP_410_GONE
    body: dict[str, Any] = json_response.json()
    assert body["error"]["code"] == "gone"


async def test_redirect_expired_link_for_browser_and_json(api_client: AsyncClient) -> None:
    """
    Ссылка с истёкшим сроком действия обрабатывается как недоступная.
    """
    await _create_link(
        api_client,
        alias="expired-link",
    )
    await _force_expire_link("expired-link")

    browser_response: Response = await api_client.get(
        "/expired-link",
        headers={"Accept": "text/html"},
        follow_redirects=False,
    )
    json_response: Response = await api_client.get(
        "/expired-link",
        headers={"Accept": "application/json"},
        follow_redirects=False,
    )

    assert browser_response.status_code == status.HTTP_302_FOUND
    assert browser_response.headers["location"] == "/expired?code=expired-link"
    assert json_response.status_code == status.HTTP_410_GONE
    body: dict[str, Any] = json_response.json()
    assert body["error"]["code"] == "gone"


async def test_redirect_password_protected_link_for_browser_and_json(api_client: AsyncClient) -> None:
    """
    Защищённая паролем ссылка ведёт браузер на /p/{code}, а JSON-клиенту
    возвращает 401 с requires_password.
    """
    await _create_link(
        api_client,
        alias="secret-link",
        original_url="https://example.com/secret",
        password="link-password",
    )

    browser_response: Response = await api_client.get(
        "/secret-link",
        headers={"Accept": "text/html"},
        follow_redirects=False,
    )
    json_response: Response = await api_client.get(
        "/secret-link",
        headers={"Accept": "application/json"},
        follow_redirects=False,
    )

    assert browser_response.status_code == status.HTTP_302_FOUND
    assert browser_response.headers["location"] == "/p/secret-link"
    assert browser_response.headers["cache-control"] == "no-store"
    assert json_response.status_code == status.HTTP_401_UNAUTHORIZED
    assert json_response.json() == {"requires_password": True}
    assert json_response.headers["cache-control"] == "no-store"
    assert json_response.headers["x-ratelimit-limit"] == str(settings.redirect_rate_limit)

    raw_cached: Any = await redis_client.get("link:secret-link")
    assert raw_cached is not None
    cached_text: str = str(raw_cached)
    assert '"has_password":true' in cached_text
    assert "password_hash" not in cached_text
    assert "$argon2id$" not in cached_text


async def test_verify_password_success_and_failure(api_client: AsyncClient) -> None:
    """
    Verify возвращает original_url при верном пароле и 401 при неверном.
    """
    await _create_link(
        api_client,
        alias="verify-link",
        original_url="https://example.com/unlocked",
        password="correct-password",
    )

    wrong_response: Response = await api_client.post(
        "/api/v1/public/links/verify-link/verify",
        json={"password": "wrong-password"},
    )

    assert wrong_response.status_code == status.HTTP_401_UNAUTHORIZED
    wrong_body: dict[str, Any] = wrong_response.json()
    assert wrong_body["error"]["code"] == "unauthorized"
    assert wrong_body["error"]["message"] == "Неверный пароль"
    assert wrong_response.headers["x-ratelimit-limit"] == str(settings.password_attempt_limit)

    success_response: Response = await api_client.post(
        "/api/v1/public/links/VERIFY-LINK/verify",
        json={"password": "correct-password"},
    )

    assert success_response.status_code == status.HTTP_200_OK
    assert success_response.json() == {"original_url": "https://example.com/unlocked"}
    assert success_response.headers["x-ratelimit-limit"] == str(settings.password_attempt_limit)
    assert success_response.headers["x-ratelimit-remaining"]

    not_found_response: Response = await api_client.post(
        "/api/v1/public/links/unknown-code/verify",
        json={"password": "correct-password"},
    )
    assert not_found_response.status_code == status.HTTP_404_NOT_FOUND
    assert not_found_response.json()["error"]["code"] == "not_found"


async def test_verify_password_rejects_inactive_expired_and_unprotected_links(
    api_client: AsyncClient,
) -> None:
    """
    Verify возвращает 410 для недоступных ссылок и 401 для ссылок без пароля.
    """
    token: str = await _register_user(api_client)
    headers: dict[str, str] = _auth_headers(token)
    inactive_response: Response = await api_client.post(
        "/api/v1/links",
        headers=headers,
        json={"original_url": "https://example.com/one", "custom_alias": "verify-inactive"},
    )
    expired_response: Response = await api_client.post(
        "/api/v1/links",
        headers=headers,
        json={"original_url": "https://example.com/two", "custom_alias": "verify-expired"},
    )
    open_response: Response = await api_client.post(
        "/api/v1/links",
        headers=headers,
        json={"original_url": "https://example.com/three", "custom_alias": "verify-open"},
    )
    assert inactive_response.status_code == status.HTTP_201_CREATED
    assert expired_response.status_code == status.HTTP_201_CREATED
    assert open_response.status_code == status.HTTP_201_CREATED

    patch_inactive: Response = await api_client.patch(
        f"/api/v1/links/{inactive_response.json()['id']}",
        headers=headers,
        json={"is_active": False, "password": "inactive-password"},
    )
    patch_expired: Response = await api_client.patch(
        f"/api/v1/links/{expired_response.json()['id']}",
        headers=headers,
        json={"password": "expired-password"},
    )
    assert patch_inactive.status_code == status.HTTP_200_OK
    assert patch_expired.status_code == status.HTTP_200_OK
    await _force_expire_link("verify-expired")

    inactive_verify: Response = await api_client.post(
        "/api/v1/public/links/verify-inactive/verify",
        json={"password": "inactive-password"},
    )
    expired_verify: Response = await api_client.post(
        "/api/v1/public/links/verify-expired/verify",
        json={"password": "expired-password"},
    )
    open_verify: Response = await api_client.post(
        "/api/v1/public/links/verify-open/verify",
        json={"password": "anything"},
    )

    assert inactive_verify.status_code == status.HTTP_410_GONE
    assert inactive_verify.json()["error"]["code"] == "gone"
    assert expired_verify.status_code == status.HTTP_410_GONE
    assert expired_verify.json()["error"]["code"] == "gone"
    assert open_verify.status_code == status.HTTP_401_UNAUTHORIZED
    assert open_verify.json()["error"]["code"] == "unauthorized"


async def test_verify_password_rate_limit_by_code_and_ip(
    api_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    После исчерпания лимита попыток verify возвращает 429 с заголовками.
    """
    monkeypatch.setattr(settings, "password_attempt_limit", 2)
    monkeypatch.setattr(settings, "password_attempt_window_seconds", 60)
    await _create_link(
        api_client,
        alias="bruteforce-link",
        password="correct-password",
    )

    for _ in range(2):
        attempt_response: Response = await api_client.post(
            "/api/v1/public/links/bruteforce-link/verify",
            json={"password": "wrong"},
        )

        assert attempt_response.status_code == status.HTTP_401_UNAUTHORIZED
        assert attempt_response.headers["x-ratelimit-limit"] == "2"

    limited_response: Response = await api_client.post(
        "/api/v1/public/links/bruteforce-link/verify",
        json={"password": "correct-password"},
    )

    assert limited_response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
    assert limited_response.headers["x-ratelimit-limit"] == "2"
    assert limited_response.headers["x-ratelimit-remaining"] == "0"
    assert limited_response.headers["x-ratelimit-reset"]
    assert int(limited_response.headers["retry-after"]) >= 1
    limited_body: dict[str, Any] = limited_response.json()
    assert limited_body["error"]["code"] == "rate_limit_exceeded"

    other_code_response: Response = await api_client.post(
        "/api/v1/public/links/other-code/verify",
        json={"password": "wrong"},
    )
    assert other_code_response.status_code == status.HTTP_404_NOT_FOUND


async def test_redirect_rate_limit_returns_429_with_headers(
    api_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    После исчерпания лимита переходов GET /{code} возвращает 429.
    """
    monkeypatch.setattr(settings, "redirect_rate_limit", 2)
    monkeypatch.setattr(settings, "redirect_rate_window_seconds", 60)
    await _create_link(api_client, alias="limited-link", original_url="https://example.com/limited")

    for attempt in range(2):
        response: Response = await api_client.get("/limited-link", follow_redirects=False)

        assert response.status_code == status.HTTP_302_FOUND
        assert response.headers["x-ratelimit-limit"] == "2"
        assert response.headers["x-ratelimit-remaining"] == str(2 - attempt - 1)

    limited_response: Response = await api_client.get("/limited-link", follow_redirects=False)

    assert limited_response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
    assert limited_response.headers["x-ratelimit-limit"] == "2"
    assert limited_response.headers["x-ratelimit-remaining"] == "0"
    assert limited_response.headers["x-ratelimit-reset"]
    assert int(limited_response.headers["retry-after"]) >= 1
    limited_body: dict[str, Any] = limited_response.json()
    assert limited_body["error"]["code"] == "rate_limit_exceeded"
