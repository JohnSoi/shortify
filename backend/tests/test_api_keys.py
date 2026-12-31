"""
Интеграционные тесты API-ключей, scopes и авторизации по ключу.
"""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi import status
from httpx import AsyncClient, Response

from app.core import AsyncSessionLocal, hash_api_key, settings
from app.models import ApiKey

TEST_PASSWORD: str = "strong-password-123"
ALL_SCOPES: list[str] = [
    "links:read",
    "links:write",
    "links:delete",
    "analytics:read",
    "qr:read",
]


def _unique_email() -> str:
    """
    Генерирует уникальный тестовый email.
    """
    return f"test-{uuid4().hex}@example.com"


def _auth_headers(token: str) -> dict[str, str]:
    """
    Формирует заголовок Authorization с Bearer JWT.
    """
    return {"Authorization": f"Bearer {token}"}


def _key_headers(plain_key: str, *, bearer: bool = False) -> dict[str, str]:
    """
    Формирует заголовок авторизации по API-ключу.
    """
    if bearer:
        return {"Authorization": f"Bearer {plain_key}"}

    return {"X-API-Key": plain_key}


async def _register_user(api_client: AsyncClient) -> tuple[str, UUID]:
    """
    Регистрирует тестового пользователя и возвращает JWT и его идентификатор.
    """
    response: Response = await api_client.post(
        "/api/v1/auth/register",
        json={"email": _unique_email(), "password": TEST_PASSWORD},
    )
    assert response.status_code == status.HTTP_201_CREATED
    body: dict[str, Any] = response.json()

    return str(body["access_token"]), UUID(body["user"]["id"])


async def _create_api_key(
    api_client: AsyncClient,
    *,
    token: str,
    name: str = "Test key",
    scopes: list[str] | None = None,
    expires_at: str | None = None,
) -> dict[str, Any]:
    """
    Создаёт API-ключ через API и возвращает тело ответа.
    """
    payload: dict[str, Any] = {
        "name": name,
        "scopes": scopes if scopes is not None else ALL_SCOPES,
    }

    if expires_at is not None:
        payload["expires_at"] = expires_at

    response: Response = await api_client.post(
        "/api/v1/api-keys",
        headers=_auth_headers(token),
        json=payload,
    )
    assert response.status_code == status.HTTP_201_CREATED
    body: dict[str, Any] = response.json()

    return body


async def _create_link(
    api_client: AsyncClient,
    *,
    token: str,
    alias: str,
) -> dict[str, Any]:
    """
    Создаёт ссылку через JWT и возвращает тело ответа.
    """
    response: Response = await api_client.post(
        "/api/v1/links",
        headers=_auth_headers(token),
        json={
            "original_url": "https://example.com/api-key-target",
            "custom_alias": alias,
        },
    )
    assert response.status_code == status.HTTP_201_CREATED
    body: dict[str, Any] = response.json()

    return body


async def test_create_list_and_revoke_api_key(api_client: AsyncClient) -> None:
    """
    Полный жизненный цикл: создание с одноразовым plain_key, список, использование
    и отзыв ключа.
    """
    token, owner_id = await _register_user(api_client)
    created: dict[str, Any] = await _create_api_key(
        api_client,
        token=token,
        name="MCP key",
        scopes=["links:read", "links:write"],
        expires_at="2030-01-01T12:00:00+03:00",
    )
    plain_key: str = str(created["plain_key"])

    assert plain_key.startswith(settings.api_key_prefix)
    assert len(plain_key) == len(settings.api_key_prefix) + settings.api_key_random_part_length
    assert created["prefix"] == plain_key[: settings.api_key_display_length]
    assert created["name"] == "MCP key"
    assert created["scopes"] == ["links:read", "links:write"]
    assert created["is_revoked"] is False
    assert created["last_used_at"] is None
    assert str(created["expires_at"]).startswith("2030-01-01T09:00:00")

    key_id: UUID = UUID(created["id"])

    async with AsyncSessionLocal() as session:
        stored: ApiKey | None = await session.get(ApiKey, key_id)

    assert stored is not None
    assert stored.owner_id == owner_id
    assert stored.key_hash == hash_api_key(plain_key)
    assert stored.key_hash != plain_key
    assert plain_key not in stored.key_hash
    assert stored.prefix == created["prefix"]
    assert stored.scopes == ["links:read", "links:write"]

    list_response: Response = await api_client.get(
        "/api/v1/api-keys",
        headers=_auth_headers(token),
    )

    assert list_response.status_code == status.HTTP_200_OK
    keys: list[dict[str, Any]] = list_response.json()
    assert len(keys) == 1
    listed: dict[str, Any] = keys[0]
    assert listed["id"] == created["id"]
    assert listed["prefix"] == created["prefix"]
    assert listed["scopes"] == ["links:read", "links:write"]
    assert "plain_key" not in listed
    assert "key_hash" not in listed
    assert plain_key not in list_response.text

    usage_response: Response = await api_client.get(
        "/api/v1/links",
        headers=_key_headers(plain_key),
    )

    assert usage_response.status_code == status.HTTP_200_OK
    assert usage_response.headers["X-RateLimit-Limit"] == str(settings.api_key_rate_limit)
    assert int(usage_response.headers["X-RateLimit-Remaining"]) >= 0

    async with AsyncSessionLocal() as session:
        used: ApiKey | None = await session.get(ApiKey, key_id)

    assert used is not None
    assert used.last_used_at is not None

    revoke_response: Response = await api_client.delete(
        f"/api/v1/api-keys/{key_id}",
        headers=_auth_headers(token),
    )

    assert revoke_response.status_code == status.HTTP_204_NO_CONTENT
    assert revoke_response.content == b""

    after_revoke_list: Response = await api_client.get(
        "/api/v1/api-keys",
        headers=_auth_headers(token),
    )
    assert after_revoke_list.status_code == status.HTTP_200_OK
    assert after_revoke_list.json()[0]["is_revoked"] is True

    rejected_response: Response = await api_client.get(
        "/api/v1/links",
        headers=_key_headers(plain_key),
    )
    assert rejected_response.status_code == status.HTTP_401_UNAUTHORIZED
    assert rejected_response.json()["error"]["code"] == "unauthorized"

    second_revoke: Response = await api_client.delete(
        f"/api/v1/api-keys/{key_id}",
        headers=_auth_headers(token),
    )
    assert second_revoke.status_code == status.HTTP_204_NO_CONTENT

    other_token, _ = await _register_user(api_client)
    foreign_revoke: Response = await api_client.delete(
        f"/api/v1/api-keys/{key_id}",
        headers=_auth_headers(other_token),
    )
    other_list: Response = await api_client.get(
        "/api/v1/api-keys",
        headers=_auth_headers(other_token),
    )

    assert foreign_revoke.status_code == status.HTTP_404_NOT_FOUND
    assert other_list.status_code == status.HTTP_200_OK
    assert other_list.json() == []


async def test_api_key_validation_and_auth_required(api_client: AsyncClient) -> None:
    """
    Некорректные данные ключа отклоняются с 422, без JWT — 401.
    """
    token, _ = await _register_user(api_client)
    headers: dict[str, str] = _auth_headers(token)

    empty_name_response: Response = await api_client.post(
        "/api/v1/api-keys",
        headers=headers,
        json={"name": "   ", "scopes": ["links:read"]},
    )
    long_name_response: Response = await api_client.post(
        "/api/v1/api-keys",
        headers=headers,
        json={"name": "a" * 101, "scopes": ["links:read"]},
    )
    empty_scopes_response: Response = await api_client.post(
        "/api/v1/api-keys",
        headers=headers,
        json={"name": "Empty", "scopes": []},
    )
    invalid_scope_response: Response = await api_client.post(
        "/api/v1/api-keys",
        headers=headers,
        json={"name": "Bad scope", "scopes": ["links:admin"]},
    )
    no_auth_list: Response = await api_client.get("/api/v1/api-keys")
    no_auth_create: Response = await api_client.post(
        "/api/v1/api-keys",
        json={"name": "No auth", "scopes": ["links:read"]},
    )
    no_auth_delete: Response = await api_client.delete(f"/api/v1/api-keys/{uuid4()}")

    assert empty_name_response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert long_name_response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert empty_scopes_response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert invalid_scope_response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert no_auth_list.status_code == status.HTTP_401_UNAUTHORIZED
    assert no_auth_create.status_code == status.HTTP_401_UNAUTHORIZED
    assert no_auth_delete.status_code == status.HTTP_401_UNAUTHORIZED


async def test_api_key_headers_and_created_via(api_client: AsyncClient) -> None:
    """
    Ключ принимается в X-API-Key и Authorization Bearer shrt_..., ссылки
    получают created_via='api_key', а JWT-ссылки — 'web'.
    """
    token, _ = await _register_user(api_client)
    created_key: dict[str, Any] = await _create_api_key(api_client, token=token)
    plain_key: str = str(created_key["plain_key"])

    create_response: Response = await api_client.post(
        "/api/v1/links",
        headers=_key_headers(plain_key),
        json={
            "original_url": "https://example.com/from-api-key",
            "custom_alias": "api-key-link",
        },
    )

    assert create_response.status_code == status.HTTP_201_CREATED
    link: dict[str, Any] = create_response.json()
    assert link["created_via"] == "api_key"
    link_id: str = link["id"]

    list_response: Response = await api_client.get(
        "/api/v1/links",
        headers=_key_headers(plain_key, bearer=True),
    )
    assert list_response.status_code == status.HTTP_200_OK
    assert list_response.json()["total"] == 1

    patch_response: Response = await api_client.patch(
        f"/api/v1/links/{link_id}",
        headers=_key_headers(plain_key),
        json={"title": "Обновлено по ключу"},
    )
    assert patch_response.status_code == status.HTTP_200_OK
    assert patch_response.json()["title"] == "Обновлено по ключу"

    analytics_response: Response = await api_client.get(
        f"/api/v1/links/{link_id}/analytics",
        headers=_key_headers(plain_key, bearer=True),
    )
    assert analytics_response.status_code == status.HTTP_200_OK
    assert analytics_response.json()["total_clicks"] == 0

    qr_response: Response = await api_client.get(
        f"/api/v1/links/{link_id}/qr",
        headers=_key_headers(plain_key),
    )
    assert qr_response.status_code == status.HTTP_200_OK
    assert qr_response.headers["content-type"].startswith("image/svg+xml")
    assert b"<svg" in qr_response.content

    delete_response: Response = await api_client.delete(
        f"/api/v1/links/{link_id}",
        headers=_key_headers(plain_key, bearer=True),
    )
    assert delete_response.status_code == status.HTTP_204_NO_CONTENT

    web_create_response: Response = await api_client.post(
        "/api/v1/links",
        headers=_auth_headers(token),
        json={
            "original_url": "https://example.com/from-web",
            "custom_alias": "web-created-link",
        },
    )
    assert web_create_response.status_code == status.HTTP_201_CREATED
    assert web_create_response.json()["created_via"] == "web"


async def test_api_key_scopes_are_enforced(api_client: AsyncClient) -> None:
    """
    Каждый эндпоинт требует соответствующий scope API-ключа.
    """
    token, _ = await _register_user(api_client)
    link: dict[str, Any] = await _create_link(api_client, token=token, alias="scope-link")
    link_id: str = link["id"]

    read_only: dict[str, Any] = await _create_api_key(
        api_client,
        token=token,
        name="Read only",
        scopes=["links:read"],
    )
    read_key: str = str(read_only["plain_key"])

    assert (await api_client.get("/api/v1/links", headers=_key_headers(read_key))).status_code == status.HTTP_200_OK
    assert (
        await api_client.get(f"/api/v1/links/{link_id}", headers=_key_headers(read_key))
    ).status_code == status.HTTP_200_OK

    denied_requests: list[Response] = [
        await api_client.post(
            "/api/v1/links",
            headers=_key_headers(read_key),
            json={"original_url": "https://example.com/denied"},
        ),
        await api_client.patch(
            f"/api/v1/links/{link_id}",
            headers=_key_headers(read_key),
            json={"title": "Denied"},
        ),
        await api_client.delete(f"/api/v1/links/{link_id}", headers=_key_headers(read_key)),
        await api_client.get(f"/api/v1/links/{link_id}/analytics", headers=_key_headers(read_key)),
        await api_client.get(f"/api/v1/links/{link_id}/qr", headers=_key_headers(read_key)),
    ]

    for denied_response in denied_requests:
        assert denied_response.status_code == status.HTTP_403_FORBIDDEN
        assert denied_response.json()["error"]["code"] == "forbidden"

    analytics_key: str = str(
        (
            await _create_api_key(
                api_client,
                token=token,
                name="Analytics only",
                scopes=["analytics:read"],
            )
        )["plain_key"]
    )
    qr_key: str = str(
        (
            await _create_api_key(
                api_client,
                token=token,
                name="QR only",
                scopes=["qr:read"],
            )
        )["plain_key"]
    )
    write_delete_key: str = str(
        (
            await _create_api_key(
                api_client,
                token=token,
                name="Write and delete",
                scopes=["links:write", "links:delete"],
            )
        )["plain_key"]
    )

    assert (
        await api_client.get(f"/api/v1/links/{link_id}/analytics", headers=_key_headers(analytics_key))
    ).status_code == status.HTTP_200_OK
    assert (
        await api_client.get("/api/v1/links", headers=_key_headers(analytics_key))
    ).status_code == status.HTTP_403_FORBIDDEN
    assert (
        await api_client.get(f"/api/v1/links/{link_id}/qr", headers=_key_headers(qr_key))
    ).status_code == status.HTTP_200_OK
    assert (
        await api_client.get("/api/v1/links", headers=_key_headers(qr_key))
    ).status_code == status.HTTP_403_FORBIDDEN

    write_create: Response = await api_client.post(
        "/api/v1/links",
        headers=_key_headers(write_delete_key),
        json={"original_url": "https://example.com/write-delete", "custom_alias": "wd-link"},
    )
    assert write_create.status_code == status.HTTP_201_CREATED
    wd_link_id: str = write_create.json()["id"]
    assert (
        await api_client.patch(
            f"/api/v1/links/{wd_link_id}",
            headers=_key_headers(write_delete_key),
            json={"is_active": False},
        )
    ).status_code == status.HTTP_200_OK
    assert (
        await api_client.delete(f"/api/v1/links/{wd_link_id}", headers=_key_headers(write_delete_key))
    ).status_code == status.HTTP_204_NO_CONTENT


async def test_api_key_foreign_links_are_hidden(api_client: AsyncClient) -> None:
    """
    API-ключ одного пользователя не получает доступ к чужим ссылкам.
    """
    owner_token, _ = await _register_user(api_client)
    link: dict[str, Any] = await _create_link(api_client, token=owner_token, alias="foreign-link")
    link_id: str = link["id"]

    stranger_token, _ = await _register_user(api_client)
    stranger_key: str = str((await _create_api_key(api_client, token=stranger_token, name="Stranger"))["plain_key"])

    get_response: Response = await api_client.get(
        f"/api/v1/links/{link_id}",
        headers=_key_headers(stranger_key),
    )
    patch_response: Response = await api_client.patch(
        f"/api/v1/links/{link_id}",
        headers=_key_headers(stranger_key),
        json={"title": "Hack"},
    )
    delete_response: Response = await api_client.delete(
        f"/api/v1/links/{link_id}",
        headers=_key_headers(stranger_key),
    )
    analytics_response: Response = await api_client.get(
        f"/api/v1/links/{link_id}/analytics",
        headers=_key_headers(stranger_key),
    )
    qr_response: Response = await api_client.get(
        f"/api/v1/links/{link_id}/qr",
        headers=_key_headers(stranger_key),
    )

    assert get_response.status_code == status.HTTP_404_NOT_FOUND
    assert patch_response.status_code == status.HTTP_404_NOT_FOUND
    assert delete_response.status_code == status.HTTP_404_NOT_FOUND
    assert analytics_response.status_code == status.HTTP_404_NOT_FOUND
    assert qr_response.status_code == status.HTTP_404_NOT_FOUND


async def test_api_key_rejects_invalid_expired_and_manage_endpoints(api_client: AsyncClient) -> None:
    """
    Неверный/просроченный ключ даёт 401, а управление ключами недоступно по
    API-ключу.
    """
    token, _ = await _register_user(api_client)
    created: dict[str, Any] = await _create_api_key(api_client, token=token)
    plain_key: str = str(created["plain_key"])
    key_id: UUID = UUID(created["id"])

    wrong_key_response: Response = await api_client.get(
        "/api/v1/links",
        headers=_key_headers("shrt_" + "x" * settings.api_key_random_part_length),
    )
    bad_prefix_response: Response = await api_client.get(
        "/api/v1/links",
        headers=_key_headers("not-a-key"),
    )
    bearer_wrong_response: Response = await api_client.get(
        "/api/v1/links",
        headers=_key_headers("shrt_" + "y" * settings.api_key_random_part_length, bearer=True),
    )

    assert wrong_key_response.status_code == status.HTTP_401_UNAUTHORIZED
    assert bad_prefix_response.status_code == status.HTTP_401_UNAUTHORIZED
    assert bearer_wrong_response.status_code == status.HTTP_401_UNAUTHORIZED

    manage_list_x_header: Response = await api_client.get(
        "/api/v1/api-keys",
        headers=_key_headers(plain_key),
    )
    manage_list_bearer: Response = await api_client.get(
        "/api/v1/api-keys",
        headers=_key_headers(plain_key, bearer=True),
    )
    manage_create_x_header: Response = await api_client.post(
        "/api/v1/api-keys",
        headers=_key_headers(plain_key),
        json={"name": "Forbidden", "scopes": ["links:read"]},
    )
    manage_delete_x_header: Response = await api_client.delete(
        f"/api/v1/api-keys/{key_id}",
        headers=_key_headers(plain_key),
    )

    assert manage_list_x_header.status_code == status.HTTP_401_UNAUTHORIZED
    assert manage_list_bearer.status_code == status.HTTP_401_UNAUTHORIZED
    assert manage_create_x_header.status_code == status.HTTP_401_UNAUTHORIZED
    assert manage_delete_x_header.status_code == status.HTTP_401_UNAUTHORIZED

    async with AsyncSessionLocal() as session:
        stored: ApiKey | None = await session.get(ApiKey, key_id)
        assert stored is not None
        stored.expires_at = datetime.now(UTC) - timedelta(minutes=1)
        await session.commit()

    expired_response: Response = await api_client.get(
        "/api/v1/links",
        headers=_key_headers(plain_key),
    )
    assert expired_response.status_code == status.HTTP_401_UNAUTHORIZED
    expired_body: dict[str, Any] = expired_response.json()
    assert expired_body["error"]["code"] == "unauthorized"
    assert expired_body["error"]["message"] == "Срок действия API-ключа истёк"


async def test_api_key_rate_limit_returns_429(api_client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """
    После исчерпания лимита запросов по API-ключу возвращается 429 с заголовками.
    """
    monkeypatch.setattr(settings, "api_key_rate_limit", 2)
    monkeypatch.setattr(settings, "api_key_rate_window_seconds", 60)
    token, _ = await _register_user(api_client)
    limited_key: str = str(
        (
            await _create_api_key(
                api_client,
                token=token,
                name="Limited",
                scopes=["links:read"],
            )
        )["plain_key"]
    )

    for attempt in range(2):
        response: Response = await api_client.get(
            "/api/v1/links",
            headers=_key_headers(limited_key),
        )
        assert response.status_code == status.HTTP_200_OK
        assert response.headers["X-RateLimit-Limit"] == "2"
        assert response.headers["X-RateLimit-Remaining"] == str(2 - attempt - 1)

    limited_response: Response = await api_client.get(
        "/api/v1/links",
        headers=_key_headers(limited_key),
    )

    assert limited_response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
    assert limited_response.headers["X-RateLimit-Limit"] == "2"
    assert limited_response.headers["X-RateLimit-Remaining"] == "0"
    assert int(limited_response.headers["Retry-After"]) >= 1
    assert limited_response.json()["error"]["code"] == "rate_limit_exceeded"


async def test_api_key_link_creation_uses_key_limit_not_user_limit(
    api_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    Создание ссылок по API-ключу не расходует JWT-лимит пользователя.
    """
    monkeypatch.setattr(settings, "user_create_rate_limit", 1)
    monkeypatch.setattr(settings, "user_create_rate_window_seconds", 60)
    token, _ = await _register_user(api_client)
    created: dict[str, Any] = await _create_api_key(
        api_client,
        token=token,
        name="Link writer",
        scopes=["links:write"],
    )
    plain_key: str = str(created["plain_key"])

    for index in range(2):
        response: Response = await api_client.post(
            "/api/v1/links",
            headers=_key_headers(plain_key),
            json={
                "original_url": f"https://example.com/api-key-limit-{index}",
                "custom_alias": f"key-limit-{uuid4().hex[:8]}",
            },
        )
        assert response.status_code == status.HTTP_201_CREATED


async def test_api_key_create_rate_limit_returns_429(
    api_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    Создание API-ключей по JWT ограничивается API_KEY_CREATE_RATE_LIMIT.
    """
    monkeypatch.setattr(settings, "api_key_create_rate_limit", 1)
    monkeypatch.setattr(settings, "api_key_create_rate_window_seconds", 60)
    token, _ = await _register_user(api_client)
    headers: dict[str, str] = _auth_headers(token)
    payload: dict[str, Any] = {"name": "Limited creation", "scopes": ["links:read"]}

    first_response: Response = await api_client.post("/api/v1/api-keys", headers=headers, json=payload)
    second_response: Response = await api_client.post("/api/v1/api-keys", headers=headers, json=payload)

    assert first_response.status_code == status.HTTP_201_CREATED
    assert first_response.headers["X-RateLimit-Limit"] == "1"
    assert first_response.headers["X-RateLimit-Remaining"] == "0"
    assert second_response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
    assert second_response.headers["X-RateLimit-Limit"] == "1"
    assert second_response.headers["X-RateLimit-Remaining"] == "0"
    assert int(second_response.headers["Retry-After"]) >= 1
    assert second_response.json()["error"]["code"] == "rate_limit_exceeded"


async def test_api_key_last_used_at_is_throttled(api_client: AsyncClient) -> None:
    """
    last_used_at обновляется не чаще раза в минуту и обновляется после
    истечения окна троттлинга.
    """
    token, _ = await _register_user(api_client)
    created: dict[str, Any] = await _create_api_key(
        api_client,
        token=token,
        name="Throttle",
        scopes=["links:read"],
    )
    plain_key: str = str(created["plain_key"])
    key_id: UUID = UUID(created["id"])

    first_response: Response = await api_client.get(
        "/api/v1/links",
        headers=_key_headers(plain_key),
    )
    assert first_response.status_code == status.HTTP_200_OK

    async with AsyncSessionLocal() as session:
        stored: ApiKey | None = await session.get(ApiKey, key_id)
        assert stored is not None
        first_used_at: datetime | None = stored.last_used_at
        assert first_used_at is not None

    second_response: Response = await api_client.get(
        "/api/v1/links",
        headers=_key_headers(plain_key),
    )
    assert second_response.status_code == status.HTTP_200_OK

    async with AsyncSessionLocal() as session:
        stored = await session.get(ApiKey, key_id)
        assert stored is not None
        assert stored.last_used_at == first_used_at
        old_time: datetime = first_used_at - timedelta(seconds=settings.api_key_last_used_throttle_seconds + 5)
        stored.last_used_at = old_time
        await session.commit()

    third_response: Response = await api_client.get(
        "/api/v1/links",
        headers=_key_headers(plain_key),
    )
    assert third_response.status_code == status.HTTP_200_OK

    async with AsyncSessionLocal() as session:
        stored = await session.get(ApiKey, key_id)
        assert stored is not None
        assert stored.last_used_at is not None
        assert stored.last_used_at > old_time
