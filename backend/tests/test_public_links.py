"""
Интеграционные тесты строгого гостевого эндпоинта создания ссылок.
"""

from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import status
from httpx import AsyncClient, Response
from sqlalchemy import select

from app.core import AsyncSessionLocal, hash_ip_address, settings
from app.models import Link

TEST_CLIENT_IP: str = "203.0.113.10"


async def test_guest_can_create_five_links_per_day(api_client: AsyncClient) -> None:
    """
    Гость создаёт 5 ссылок за сутки UTC, а 6-я возвращает 429.
    """
    short_codes: list[str] = []

    for index in range(settings.guest_daily_limit):
        response: Response = await api_client.post(
            "/api/v1/public/links",
            json={"original_url": f"https://example.com/page-{index}"},
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.headers["X-RateLimit-Limit"] == str(settings.guest_daily_limit)
        assert response.headers["X-RateLimit-Remaining"] == str(settings.guest_daily_limit - index - 1)
        body: dict[str, Any] = response.json()
        assert set(body) == {"short_code", "short_url", "expires_at", "quota_remaining", "quota_limit"}
        assert len(body["short_code"]) == settings.default_code_length
        assert body["short_url"] == f"{settings.base_url.rstrip('/')}/{body['short_code']}"
        assert body["quota_remaining"] == settings.guest_daily_limit - index - 1
        assert body["quota_limit"] == settings.guest_daily_limit
        expires_at: datetime = datetime.fromisoformat(body["expires_at"])
        expected_expiry: datetime = datetime.now(UTC) + timedelta(days=settings.guest_link_ttl_days)
        assert abs((expires_at - expected_expiry).total_seconds()) < 60
        short_codes.append(body["short_code"])

    assert len(set(short_codes)) == settings.guest_daily_limit

    limited_response: Response = await api_client.post(
        "/api/v1/public/links",
        json={"original_url": "https://example.com/too-many"},
    )

    assert limited_response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
    assert limited_response.headers["X-RateLimit-Limit"] == str(settings.guest_daily_limit)
    assert limited_response.headers["X-RateLimit-Remaining"] == "0"
    assert int(limited_response.headers["Retry-After"]) >= 1
    error_body: dict[str, Any] = limited_response.json()
    assert error_body["error"]["code"] == "rate_limit_exceeded"

    async with AsyncSessionLocal() as session:
        result = await session.scalars(select(Link).where(Link.short_code.in_(short_codes)))
        links: list[Link] = list(result.all())

    assert len(links) == settings.guest_daily_limit

    for link in links:
        assert link.owner_id is None
        assert link.created_via == "guest"
        assert link.is_custom_alias is False
        assert link.password_hash is None
        assert link.title is None
        assert link.expires_at is not None
        assert link.creator_ip_hash is not None
        assert len(link.creator_ip_hash) == 64
        assert "203.0.113.10" not in link.creator_ip_hash


async def test_guest_request_rejects_extra_fields(api_client: AsyncClient) -> None:
    """
    Гостевой запрос принимает только original_url; лишние поля дают 422.
    """
    extra_payloads: list[dict[str, Any]] = [
        {"original_url": "https://example.com", "custom_alias": "promo"},
        {"original_url": "https://example.com", "password": "secret"},
        {"original_url": "https://example.com", "expires_at": "2030-01-01T00:00:00Z"},
        {"original_url": "https://example.com", "title": "Заголовок"},
    ]

    for payload in extra_payloads:
        response: Response = await api_client.post("/api/v1/public/links", json=payload)

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        body: dict[str, Any] = response.json()
        assert body["error"]["code"] == "validation_error"

    test_ip_hash: str = hash_ip_address(TEST_CLIENT_IP)

    async with AsyncSessionLocal() as session:
        guest_links: list[Link] = list(
            (
                await session.scalars(
                    select(Link).where(
                        Link.owner_id.is_(None),
                        Link.creator_ip_hash == test_ip_hash,
                    )
                )
            ).all()
        )

    assert guest_links == []


async def test_guest_invalid_url_returns_invalid_url_error(api_client: AsyncClient) -> None:
    """
    Некорректный URL гостевого запроса отклоняется с кодом invalid_url.
    """
    response: Response = await api_client.post(
        "/api/v1/public/links",
        json={"original_url": "javascript:alert(1)"},
    )

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    body: dict[str, Any] = response.json()
    assert body["error"]["code"] == "invalid_url"
