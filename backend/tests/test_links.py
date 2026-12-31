"""
Интеграционные тесты управления короткими ссылками авторизованным владельцем.
"""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi import status
from httpx import AsyncClient, Response
from sqlalchemy import select

from app.core import AsyncSessionLocal, redis_client, settings, verify_password
from app.models import Link

TEST_PASSWORD: str = "strong-password-123"


def _unique_email() -> str:
    """
    Генерирует уникальный тестовый email.
    """
    return f"test-{uuid4().hex}@example.com"


async def _register_user(api_client: AsyncClient) -> tuple[str, dict[str, Any]]:
    """
    Регистрирует тестового пользователя и возвращает access-токен и данные.
    """
    response: Response = await api_client.post(
        "/api/v1/auth/register",
        json={"email": _unique_email(), "password": TEST_PASSWORD},
    )
    assert response.status_code == status.HTTP_201_CREATED
    body: dict[str, Any] = response.json()
    token: str = str(body["access_token"])
    user: dict[str, Any] = body["user"]

    return token, user


def _auth_headers(token: str) -> dict[str, str]:
    """
    Формирует заголовок Authorization с Bearer-токеном.
    """
    return {"Authorization": f"Bearer {token}"}


async def test_create_link_with_all_fields_and_storage(api_client: AsyncClient) -> None:
    """
    Создание ссылки с алиасом, TTL и паролем сохраняет корректные поля.
    """
    token: str = (await _register_user(api_client))[0]

    response: Response = await api_client.post(
        "/api/v1/links",
        headers=_auth_headers(token),
        json={
            "original_url": "https://example.com/target",
            "custom_alias": "Promo_2026",
            "title": "Промо-страница",
            "expires_at": "2030-01-01T12:00:00+03:00",
            "password": "link-password",
        },
    )

    assert response.status_code == status.HTTP_201_CREATED
    body: dict[str, Any] = response.json()
    assert body["short_code"] == "Promo_2026"
    assert body["short_url"] == f"{settings.base_url.rstrip('/')}/Promo_2026"
    assert body["original_url"] == "https://example.com/target"
    assert body["is_custom_alias"] is True
    assert body["title"] == "Промо-страница"
    assert body["has_password"] is True
    assert "password_hash" not in body
    assert body["is_active"] is True
    assert body["clicks_count"] == 0
    assert body["created_via"] == "web"
    expires_at: datetime = datetime.fromisoformat(body["expires_at"])
    assert expires_at == datetime(2030, 1, 1, 9, 0, tzinfo=UTC)

    async with AsyncSessionLocal() as session:
        link: Link | None = await session.scalar(select(Link).where(Link.short_code == "Promo_2026"))

    assert link is not None
    assert link.password_hash is not None
    assert link.password_hash.startswith("$argon2id$")
    assert verify_password("link-password", link.password_hash) is True
    assert link.owner_id is not None
    assert link.creator_ip_hash is not None
    assert len(link.creator_ip_hash) == 64


async def test_create_link_generates_base62_code(api_client: AsyncClient) -> None:
    """
    Без алиаса генерируется случайный Base62-код заданной длины.
    """
    token: str = (await _register_user(api_client))[0]

    response: Response = await api_client.post(
        "/api/v1/links",
        headers=_auth_headers(token),
        json={"original_url": "https://example.com/random"},
    )

    assert response.status_code == status.HTTP_201_CREATED
    body: dict[str, Any] = response.json()
    code: str = body["short_code"]
    assert len(code) == settings.default_code_length
    assert all(char.isalnum() for char in code)
    assert body["is_custom_alias"] is False
    assert body["has_password"] is False


async def test_link_expiration_must_be_at_least_one_hour_in_future(api_client: AsyncClient) -> None:
    """
    Создать или обновить ссылку с истёкшим/слишком близким сроком нельзя (422).
    """
    token: str = (await _register_user(api_client))[0]
    headers: dict[str, str] = _auth_headers(token)
    now: datetime = datetime.now(UTC)
    too_soon: str = (now + timedelta(minutes=30)).isoformat()
    valid_future: str = (now + timedelta(hours=2)).isoformat()

    past_response: Response = await api_client.post(
        "/api/v1/links",
        headers=headers,
        json={"original_url": "https://example.com/past", "expires_at": "2020-01-01T00:00:00Z"},
    )
    too_soon_response: Response = await api_client.post(
        "/api/v1/links",
        headers=headers,
        json={"original_url": "https://example.com/soon", "expires_at": too_soon},
    )

    assert past_response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert past_response.json()["error"]["code"] == "invalid_expiration"
    assert too_soon_response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert too_soon_response.json()["error"]["code"] == "invalid_expiration"

    valid_response: Response = await api_client.post(
        "/api/v1/links",
        headers=headers,
        json={"original_url": "https://example.com/valid", "expires_at": valid_future},
    )
    assert valid_response.status_code == status.HTTP_201_CREATED
    link_id: str = valid_response.json()["id"]

    invalid_patch: Response = await api_client.patch(
        f"/api/v1/links/{link_id}",
        headers=headers,
        json={"expires_at": too_soon},
    )
    assert invalid_patch.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert invalid_patch.json()["error"]["code"] == "invalid_expiration"

    valid_patch: Response = await api_client.patch(
        f"/api/v1/links/{link_id}",
        headers=headers,
        json={"expires_at": valid_future},
    )
    assert valid_patch.status_code == status.HTTP_200_OK

    clear_patch: Response = await api_client.patch(
        f"/api/v1/links/{link_id}",
        headers=headers,
        json={"expires_at": None},
    )
    assert clear_patch.status_code == status.HTTP_200_OK
    assert clear_patch.json()["expires_at"] is None


async def test_duplicate_alias_is_case_insensitive(api_client: AsyncClient) -> None:
    """
    Повторный алиас в другом регистре возвращает 409.
    """
    token: str = (await _register_user(api_client))[0]
    headers: dict[str, str] = _auth_headers(token)

    first_response: Response = await api_client.post(
        "/api/v1/links",
        headers=headers,
        json={"original_url": "https://example.com/one", "custom_alias": "PromoAlias"},
    )
    second_response: Response = await api_client.post(
        "/api/v1/links",
        headers=headers,
        json={"original_url": "https://example.com/two", "custom_alias": "promoalias"},
    )

    assert first_response.status_code == status.HTTP_201_CREATED
    assert second_response.status_code == status.HTTP_409_CONFLICT
    body: dict[str, Any] = second_response.json()
    assert body["error"]["code"] == "conflict"


async def test_reserved_and_invalid_alias_are_rejected(api_client: AsyncClient) -> None:
    """
    Зарезервированные и некорректные алиасы отклоняются с 422.
    """
    token: str = (await _register_user(api_client))[0]
    headers: dict[str, str] = _auth_headers(token)

    reserved_response: Response = await api_client.post(
        "/api/v1/links",
        headers=headers,
        json={"original_url": "https://example.com/one", "custom_alias": "api"},
    )
    short_alias_response: Response = await api_client.post(
        "/api/v1/links",
        headers=headers,
        json={"original_url": "https://example.com/two", "custom_alias": "ab"},
    )
    invalid_chars_response: Response = await api_client.post(
        "/api/v1/links",
        headers=headers,
        json={"original_url": "https://example.com/three", "custom_alias": "bad alias!"},
    )

    assert reserved_response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert short_alias_response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert invalid_chars_response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    reserved_body: dict[str, Any] = reserved_response.json()
    short_body: dict[str, Any] = short_alias_response.json()
    assert reserved_body["error"]["code"] == "reserved_alias"
    assert short_body["error"]["code"] == "invalid_alias"


async def test_links_endpoints_require_authentication(api_client: AsyncClient) -> None:
    """
    Без JWT эндпоинты управления ссылками возвращают 401.
    """
    link_id: UUID = uuid4()
    create_response: Response = await api_client.post(
        "/api/v1/links",
        json={"original_url": "https://example.com"},
    )
    list_response: Response = await api_client.get("/api/v1/links")
    get_response: Response = await api_client.get(f"/api/v1/links/{link_id}")
    patch_response: Response = await api_client.patch(f"/api/v1/links/{link_id}", json={"title": "x"})
    delete_response: Response = await api_client.delete(f"/api/v1/links/{link_id}")

    assert create_response.status_code == status.HTTP_401_UNAUTHORIZED
    assert list_response.status_code == status.HTTP_401_UNAUTHORIZED
    assert get_response.status_code == status.HTTP_401_UNAUTHORIZED
    assert patch_response.status_code == status.HTTP_401_UNAUTHORIZED
    assert delete_response.status_code == status.HTTP_401_UNAUTHORIZED


async def test_list_links_filters_search_pagination_and_sort(api_client: AsyncClient) -> None:
    """
    Список поддерживает фильтр статуса, поиск, пагинацию и сортировку.
    """
    token: str = (await _register_user(api_client))[0]
    headers: dict[str, str] = _auth_headers(token)
    created_codes: list[str] = []

    payloads: list[dict[str, Any]] = [
        {
            "original_url": "https://alpha.example.com/page",
            "custom_alias": "alpha-link",
            "title": "Alpha title",
        },
        {
            "original_url": "https://beta.example.com/page",
            "custom_alias": "beta-link",
            "title": "Beta title",
        },
        {
            "original_url": "https://gamma.example.com/page",
            "custom_alias": "gamma-link",
            "title": "Gamma title",
        },
    ]

    for payload in payloads:
        response: Response = await api_client.post("/api/v1/links", headers=headers, json=payload)
        assert response.status_code == status.HTTP_201_CREATED
        body: dict[str, Any] = response.json()
        created_codes.append(body["short_code"])

        if body["short_code"] == "beta-link":
            patch_response: Response = await api_client.patch(
                f"/api/v1/links/{body['id']}",
                headers=headers,
                json={"is_active": False},
            )
            assert patch_response.status_code == status.HTTP_200_OK

    async with AsyncSessionLocal() as session:
        gamma_link: Link | None = await session.scalar(select(Link).where(Link.short_code == "gamma-link"))
        assert gamma_link is not None
        gamma_link.expires_at = datetime(2020, 1, 1, tzinfo=UTC)
        await session.commit()

    all_response: Response = await api_client.get("/api/v1/links", headers=headers)
    assert all_response.status_code == status.HTTP_200_OK
    all_body: dict[str, Any] = all_response.json()
    assert all_body["total"] == 3
    assert all_body["page"] == 1
    assert all_body["page_size"] == 20
    assert all_body["pages"] == 1
    assert {item["short_code"] for item in all_body["items"]} == set(created_codes)

    active_response: Response = await api_client.get("/api/v1/links", headers=headers, params={"status": "active"})
    inactive_response: Response = await api_client.get("/api/v1/links", headers=headers, params={"status": "inactive"})
    expired_response: Response = await api_client.get("/api/v1/links", headers=headers, params={"status": "expired"})

    assert [item["short_code"] for item in active_response.json()["items"]] == ["alpha-link"]
    assert [item["short_code"] for item in inactive_response.json()["items"]] == ["beta-link"]
    assert [item["short_code"] for item in expired_response.json()["items"]] == ["gamma-link"]

    search_response: Response = await api_client.get("/api/v1/links", headers=headers, params={"search": "ALPHA"})
    assert search_response.status_code == status.HTTP_200_OK
    assert [item["short_code"] for item in search_response.json()["items"]] == ["alpha-link"]

    page_one_response: Response = await api_client.get(
        "/api/v1/links",
        headers=headers,
        params={"page": 1, "page_size": 2},
    )
    page_two_response: Response = await api_client.get(
        "/api/v1/links",
        headers=headers,
        params={"page": 2, "page_size": 2},
    )

    assert page_one_response.json()["total"] == 3
    assert page_one_response.json()["pages"] == 2
    assert len(page_one_response.json()["items"]) == 2
    assert len(page_two_response.json()["items"]) == 1

    async with AsyncSessionLocal() as session:
        for code, clicks in (("alpha-link", 5), ("beta-link", 1), ("gamma-link", 3)):
            link: Link | None = await session.scalar(select(Link).where(Link.short_code == code))
            assert link is not None
            link.clicks_count = clicks

        await session.commit()

    sorted_response: Response = await api_client.get(
        "/api/v1/links",
        headers=headers,
        params={"sort": "clicks_count"},
    )
    assert [item["short_code"] for item in sorted_response.json()["items"]] == [
        "alpha-link",
        "gamma-link",
        "beta-link",
    ]


async def test_user_cannot_access_foreign_links(api_client: AsyncClient) -> None:
    """
    Пользователь не может читать, изменять или удалять чужие ссылки.
    """
    owner_token: str = (await _register_user(api_client))[0]
    stranger_token: str = (await _register_user(api_client))[0]

    create_response: Response = await api_client.post(
        "/api/v1/links",
        headers=_auth_headers(owner_token),
        json={"original_url": "https://example.com/private", "custom_alias": "private-link"},
    )
    assert create_response.status_code == status.HTTP_201_CREATED
    link_id: str = create_response.json()["id"]

    stranger_headers: dict[str, str] = _auth_headers(stranger_token)
    stranger_list: Response = await api_client.get("/api/v1/links", headers=stranger_headers)
    get_response: Response = await api_client.get(f"/api/v1/links/{link_id}", headers=stranger_headers)
    patch_response: Response = await api_client.patch(
        f"/api/v1/links/{link_id}",
        headers=stranger_headers,
        json={"title": "Взлом"},
    )
    delete_response: Response = await api_client.delete(f"/api/v1/links/{link_id}", headers=stranger_headers)

    assert stranger_list.status_code == status.HTTP_200_OK
    assert stranger_list.json()["total"] == 0
    assert get_response.status_code == status.HTTP_404_NOT_FOUND
    assert patch_response.status_code == status.HTTP_404_NOT_FOUND
    assert delete_response.status_code == status.HTTP_404_NOT_FOUND

    owner_get: Response = await api_client.get(f"/api/v1/links/{link_id}", headers=_auth_headers(owner_token))
    assert owner_get.status_code == status.HTTP_200_OK
    assert owner_get.json()["title"] is None


async def test_patch_link_updates_fields_and_invalidates_cache(api_client: AsyncClient) -> None:
    """
    PATCH обновляет поля, меняет/снимает пароль и сбрасывает кэш Redis.
    """
    token: str = (await _register_user(api_client))[0]
    headers: dict[str, str] = _auth_headers(token)

    create_response: Response = await api_client.post(
        "/api/v1/links",
        headers=headers,
        json={
            "original_url": "https://example.com/old",
            "custom_alias": "edit-link",
            "password": "first-password",
        },
    )
    assert create_response.status_code == status.HTTP_201_CREATED
    link_id: str = create_response.json()["id"]
    cache_key: str = "link:edit-link"

    await redis_client.set(cache_key, '{"cached": true}')
    update_response: Response = await api_client.patch(
        f"/api/v1/links/{link_id}",
        headers=headers,
        json={
            "original_url": "https://example.com/new",
            "title": "Обновлённый заголовок",
            "is_active": False,
            "expires_at": "2031-01-01T00:00:00Z",
            "password": "second-password",
        },
    )

    assert update_response.status_code == status.HTTP_200_OK
    update_body: dict[str, Any] = update_response.json()
    assert update_body["original_url"] == "https://example.com/new"
    assert update_body["title"] == "Обновлённый заголовок"
    assert update_body["is_active"] is False
    assert update_body["expires_at"] == "2031-01-01T00:00:00Z"
    assert update_body["has_password"] is True
    assert await redis_client.get(cache_key) is None

    async with AsyncSessionLocal() as session:
        stored: Link | None = await session.scalar(select(Link).where(Link.short_code == "edit-link"))

    assert stored is not None
    assert stored.password_hash is not None
    assert verify_password("second-password", stored.password_hash) is True
    assert verify_password("first-password", stored.password_hash) is False

    conflict_response: Response = await api_client.patch(
        f"/api/v1/links/{link_id}",
        headers=headers,
        json={"password": "third-password", "remove_password": True},
    )
    assert conflict_response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    remove_response: Response = await api_client.patch(
        f"/api/v1/links/{link_id}",
        headers=headers,
        json={"remove_password": True},
    )
    assert remove_response.status_code == status.HTTP_200_OK
    assert remove_response.json()["has_password"] is False

    clear_response: Response = await api_client.patch(
        f"/api/v1/links/{link_id}",
        headers=headers,
        json={"title": None, "expires_at": None},
    )
    assert clear_response.status_code == status.HTTP_200_OK
    assert clear_response.json()["title"] is None
    assert clear_response.json()["expires_at"] is None

    invalid_url_response: Response = await api_client.patch(
        f"/api/v1/links/{link_id}",
        headers=headers,
        json={"original_url": "ftp://example.com/file"},
    )
    assert invalid_url_response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert invalid_url_response.json()["error"]["code"] == "invalid_url"


async def test_delete_link_removes_record_and_invalidates_cache(api_client: AsyncClient) -> None:
    """
    DELETE удаляет ссылку, сбрасывает кэш и повторный запрос возвращает 404.
    """
    token: str = (await _register_user(api_client))[0]
    headers: dict[str, str] = _auth_headers(token)

    create_response: Response = await api_client.post(
        "/api/v1/links",
        headers=headers,
        json={"original_url": "https://example.com/delete", "custom_alias": "delete-me"},
    )
    assert create_response.status_code == status.HTTP_201_CREATED
    link_id: str = create_response.json()["id"]
    cache_key: str = "link:delete-me"
    await redis_client.set(cache_key, '{"cached": true}')

    delete_response: Response = await api_client.delete(f"/api/v1/links/{link_id}", headers=headers)

    assert delete_response.status_code == status.HTTP_204_NO_CONTENT
    assert delete_response.content == b""
    assert await redis_client.get(cache_key) is None

    second_delete_response: Response = await api_client.delete(f"/api/v1/links/{link_id}", headers=headers)
    get_response: Response = await api_client.get(f"/api/v1/links/{link_id}", headers=headers)

    assert second_delete_response.status_code == status.HTTP_404_NOT_FOUND
    assert get_response.status_code == status.HTTP_404_NOT_FOUND

    async with AsyncSessionLocal() as session:
        stored: Link | None = await session.scalar(select(Link).where(Link.short_code == "delete-me"))

    assert stored is None


async def test_jwt_create_link_rate_limit_is_per_user(
    api_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    JWT-пользователь ограничен USER_CREATE_RATE_LIMIT на создание ссылок.
    """
    monkeypatch.setattr(settings, "user_create_rate_limit", 1)
    monkeypatch.setattr(settings, "user_create_rate_window_seconds", 60)
    token: str = (await _register_user(api_client))[0]
    headers: dict[str, str] = _auth_headers(token)

    first_response: Response = await api_client.post(
        "/api/v1/links",
        headers=headers,
        json={"original_url": "https://example.com/limit-one", "custom_alias": f"limit-{uuid4().hex[:8]}"},
    )
    second_response: Response = await api_client.post(
        "/api/v1/links",
        headers=headers,
        json={"original_url": "https://example.com/limit-two", "custom_alias": f"limit-{uuid4().hex[:8]}"},
    )

    assert first_response.status_code == status.HTTP_201_CREATED
    assert first_response.headers["X-RateLimit-Limit"] == "1"
    assert first_response.headers["X-RateLimit-Remaining"] == "0"
    assert second_response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
    assert second_response.headers["X-RateLimit-Limit"] == "1"
    assert second_response.headers["X-RateLimit-Remaining"] == "0"
    assert int(second_response.headers["Retry-After"]) >= 1
    assert second_response.json()["error"]["code"] == "rate_limit_exceeded"


async def test_link_password_minimum_length(api_client: AsyncClient) -> None:
    """
    Пароль ссылки короче 12 символов отклоняется, а ровно 12 символов принимается.
    """
    token: str = (await _register_user(api_client))[0]
    headers: dict[str, str] = _auth_headers(token)

    short_response: Response = await api_client.post(
        "/api/v1/links",
        headers=headers,
        json={
            "original_url": "https://example.com/short-password",
            "password": "short-pass1",
        },
    )
    valid_response: Response = await api_client.post(
        "/api/v1/links",
        headers=headers,
        json={
            "original_url": "https://example.com/valid-password",
            "custom_alias": f"valid-{uuid4().hex[:8]}",
            "password": "valid-pass12",
        },
    )

    assert short_response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert short_response.json()["error"]["code"] == "validation_error"
    assert valid_response.status_code == status.HTTP_201_CREATED
    assert valid_response.json()["has_password"] is True
