"""
Интеграционные и юнит-тесты аналитики кликов и локального GeoIP.
"""

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi import status
from httpx import AsyncClient, Response
from sqlalchemy import select

from app.core import AsyncSessionLocal, settings
from app.models import ClickEvent, Link
from app.services import ANALYTICS_MAX_RANGE_DAYS, ANALYTICS_MIN_DATE, GeoLocation, lookup_ip_location
from app.services import geoip_service as geoip_service_module

TEST_PASSWORD: str = "strong-password-123"
CHROME_UA: str = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)
IPHONE_UA: str = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
)


def _unique_email() -> str:
    """
    Генерирует уникальный тестовый email.
    """
    return f"test-{uuid4().hex}@example.com"


def _auth_headers(token: str) -> dict[str, str]:
    """
    Формирует заголовок Authorization с Bearer-токеном.
    """
    return {"Authorization": f"Bearer {token}"}


async def _register_user(api_client: AsyncClient) -> str:
    """
    Регистрирует тестового пользователя и возвращает access-токен.
    """
    register_response: Response = await api_client.post(
        "/api/v1/auth/register",
        json={"email": _unique_email(), "password": TEST_PASSWORD},
    )
    assert register_response.status_code == status.HTTP_201_CREATED

    return str(register_response.json()["access_token"])


async def _register_and_create_link(
    api_client: AsyncClient,
    *,
    alias: str,
    original_url: str = "https://example.com/target",
    password: str | None = None,
) -> tuple[str, dict[str, Any]]:
    """
    Регистрирует пользователя и создаёт ему ссылку, возвращая токен и ссылку.
    """
    token: str = await _register_user(api_client)
    payload: dict[str, Any] = {
        "original_url": original_url,
        "custom_alias": alias,
    }

    if password is not None:
        payload["password"] = password

    create_response: Response = await api_client.post(
        "/api/v1/links",
        headers=_auth_headers(token),
        json=payload,
    )
    assert create_response.status_code == status.HTTP_201_CREATED
    body: dict[str, Any] = create_response.json()

    return token, body


async def test_redirect_records_click_with_parsed_metadata(api_client: AsyncClient) -> None:
    """
    Редирект фоновой задачей записывает клик с разобранным UA, referer и
    инкрементирует clicks_count.
    """
    _, link = await _register_and_create_link(api_client, alias="click-meta")

    first_response: Response = await api_client.get(
        "/click-meta",
        headers={
            "Accept": "text/html",
            "User-Agent": CHROME_UA,
            "Referer": "https://www.Example.com/article?x=1",
        },
        follow_redirects=False,
    )
    assert first_response.status_code == status.HTTP_302_FOUND

    second_response: Response = await api_client.get(
        "/click-meta",
        headers={
            "Accept": "text/html",
            "User-Agent": IPHONE_UA,
        },
        follow_redirects=False,
    )
    assert second_response.status_code == status.HTTP_302_FOUND

    async with AsyncSessionLocal() as session:
        events: list[ClickEvent] = list(
            (
                await session.scalars(
                    select(ClickEvent).where(ClickEvent.link_id == UUID(link["id"])).order_by(ClickEvent.id)
                )
            ).all()
        )
        stored_link: Link | None = await session.scalar(select(Link).where(Link.id == UUID(link["id"])))

    assert len(events) == 2
    assert stored_link is not None
    assert stored_link.clicks_count == 2

    desktop_event: ClickEvent = events[0]
    assert desktop_event.referer_domain == "example.com"
    assert desktop_event.browser == "Chrome"
    assert desktop_event.os == "Windows"
    assert desktop_event.device_type == "desktop"
    assert len(desktop_event.visitor_hash) == 64
    assert desktop_event.country_code is None
    assert desktop_event.country_name is None
    assert desktop_event.city is None
    assert desktop_event.clicked_at is not None

    mobile_event: ClickEvent = events[1]
    assert mobile_event.referer_domain is None
    assert mobile_event.browser == "Mobile Safari"
    assert mobile_event.os == "iOS"
    assert mobile_event.device_type == "mobile"
    assert mobile_event.visitor_hash != desktop_event.visitor_hash


async def test_verify_records_click_only_on_success(api_client: AsyncClient) -> None:
    """
    Защищённая ссылка записывает клик только после успешной проверки пароля.
    """
    _, link = await _register_and_create_link(
        api_client,
        alias="click-password",
        password="secret-password",
    )
    link_id: UUID = UUID(link["id"])

    redirect_response: Response = await api_client.get(
        "/click-password",
        headers={"Accept": "text/html", "User-Agent": CHROME_UA},
        follow_redirects=False,
    )
    wrong_response: Response = await api_client.post(
        "/api/v1/public/links/click-password/verify",
        json={"password": "wrong"},
    )

    assert redirect_response.status_code == status.HTTP_302_FOUND
    assert redirect_response.headers["location"] == "/p/click-password"
    assert wrong_response.status_code == status.HTTP_401_UNAUTHORIZED

    async with AsyncSessionLocal() as session:
        events_before: list[ClickEvent] = list(
            (await session.scalars(select(ClickEvent).where(ClickEvent.link_id == link_id))).all()
        )

    assert events_before == []

    success_response: Response = await api_client.post(
        "/api/v1/public/links/click-password/verify",
        headers={"User-Agent": CHROME_UA, "Referer": "https://ref.example.com/page"},
        json={"password": "secret-password"},
    )
    assert success_response.status_code == status.HTTP_200_OK

    async with AsyncSessionLocal() as session:
        events_after: list[ClickEvent] = list(
            (await session.scalars(select(ClickEvent).where(ClickEvent.link_id == link_id))).all()
        )
        stored_link: Link | None = await session.scalar(select(Link).where(Link.id == link_id))

    assert len(events_after) == 1
    assert events_after[0].referer_domain == "ref.example.com"
    assert events_after[0].browser == "Chrome"
    assert stored_link is not None
    assert stored_link.clicks_count == 1


def test_geoip_lookup_graceful_fallback_and_reader(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    GeoIP возвращает None без файла базы и разбирает ответ читателя при наличии.
    """
    missing_path: str = "C:/definitely/missing/GeoLite2-City.mmdb"
    monkeypatch.setattr(settings, "geoip_db_path", missing_path)
    geoip_service_module.close_geoip_reader()

    assert lookup_ip_location("203.0.113.10") is None

    fake_response = SimpleNamespace(
        country=SimpleNamespace(iso_code="US", name="United States"),
        registered_country=SimpleNamespace(iso_code="US", name="United States"),
        city=SimpleNamespace(name="New York"),
    )

    class FakeReader:
        """
        Заглушка читателя GeoIP2.
        """

        def city(self, ip_address: str) -> Any:
            """
            Возвращает заранее заданный ответ.
            """
            assert ip_address == "8.8.8.8"

            return fake_response

    monkeypatch.setattr(geoip_service_module, "get_geoip_reader", lambda: FakeReader())

    location: GeoLocation | None = lookup_ip_location("8.8.8.8")

    assert location == GeoLocation(
        country_code="US",
        country_name="United States",
        city="New York",
    )

    class BrokenReader:
        """
        Заглушка читателя, выбрасывающая ошибку.
        """

        def city(self, ip_address: str) -> Any:
            """
            Имитирует ошибку чтения базы.
            """
            raise RuntimeError(ip_address)

    monkeypatch.setattr(geoip_service_module, "get_geoip_reader", lambda: BrokenReader())

    assert lookup_ip_location("8.8.8.8") is None


async def test_record_click_stores_geoip_data(
    api_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    Записанный клик сохраняет географические данные из GeoIP.
    """
    _, link = await _register_and_create_link(api_client, alias="click-geo")
    link_id: UUID = UUID(link["id"])
    monkeypatch.setattr(
        "app.services.analytics_service.lookup_ip_location",
        lambda _ip: GeoLocation(country_code="DE", country_name="Germany", city="Berlin"),
    )

    redirect_response: Response = await api_client.get(
        "/click-geo",
        headers={"Accept": "text/html", "User-Agent": CHROME_UA},
        follow_redirects=False,
    )
    assert redirect_response.status_code == status.HTTP_302_FOUND

    async with AsyncSessionLocal() as session:
        event: ClickEvent | None = await session.scalar(select(ClickEvent).where(ClickEvent.link_id == link_id))

    assert event is not None
    assert event.country_code == "DE"
    assert event.country_name == "Germany"
    assert event.city == "Berlin"


async def test_analytics_aggregates_slices_and_timeseries(api_client: AsyncClient) -> None:
    """
    Эндпоинт аналитики возвращает итоги, полный ряд по дням и все срезы.
    """
    token, link = await _register_and_create_link(api_client, alias="analytics-link")
    link_id: UUID = UUID(link["id"])
    events: list[ClickEvent] = [
        ClickEvent(
            link_id=link_id,
            clicked_at=datetime(2026, 1, 1, 10, 0, tzinfo=UTC),
            visitor_hash="a" * 64,
            referer_domain="google.com",
            browser="Chrome",
            os="Windows",
            device_type="desktop",
            country_code="US",
            country_name="United States",
            city="New York",
        ),
        ClickEvent(
            link_id=link_id,
            clicked_at=datetime(2026, 1, 1, 11, 0, tzinfo=UTC),
            visitor_hash="a" * 64,
            referer_domain="google.com",
            browser="Chrome",
            os="Windows",
            device_type="desktop",
            country_code="US",
            country_name="United States",
            city="New York",
        ),
        ClickEvent(
            link_id=link_id,
            clicked_at=datetime(2026, 1, 1, 12, 0, tzinfo=UTC),
            visitor_hash="b" * 64,
            referer_domain=None,
            browser="Firefox",
            os="Linux",
            device_type="desktop",
            country_code="DE",
            country_name="Germany",
            city="Berlin",
        ),
        ClickEvent(
            link_id=link_id,
            clicked_at=datetime(2026, 1, 3, 9, 0, tzinfo=UTC),
            visitor_hash="c" * 64,
            referer_domain="news.example.org",
            browser="Safari",
            os="iOS",
            device_type="mobile",
            country_code="US",
            country_name="United States",
            city="Austin",
        ),
    ]

    async with AsyncSessionLocal() as session:
        session.add_all(events)
        await session.commit()

    response: Response = await api_client.get(
        f"/api/v1/links/{link_id}/analytics",
        headers=_auth_headers(token),
        params={"from": "2026-01-01", "to": "2026-01-03", "tz": "UTC"},
    )

    assert response.status_code == status.HTTP_200_OK
    body: dict[str, Any] = response.json()
    assert body["total_clicks"] == 4
    assert body["unique_clicks"] == 3
    assert body["timeseries"] == [
        {"date": "2026-01-01", "clicks": 3, "unique_clicks": 2},
        {"date": "2026-01-02", "clicks": 0, "unique_clicks": 0},
        {"date": "2026-01-03", "clicks": 1, "unique_clicks": 1},
    ]
    assert {item["name"]: item["count"] for item in body["referers"]} == {
        "google.com": 2,
        "Direct": 1,
        "news.example.org": 1,
    }
    assert {item["name"]: item["count"] for item in body["browsers"]} == {
        "Chrome": 2,
        "Firefox": 1,
        "Safari": 1,
    }
    assert {item["name"]: item["count"] for item in body["operating_systems"]} == {
        "Windows": 2,
        "Linux": 1,
        "iOS": 1,
    }
    assert {item["name"]: item["count"] for item in body["devices"]} == {
        "desktop": 3,
        "mobile": 1,
    }
    assert {item["code"]: item for item in body["countries"]} == {
        "US": {"code": "US", "name": "United States", "count": 3},
        "DE": {"code": "DE", "name": "Germany", "count": 1},
    }
    assert {item["name"]: item["count"] for item in body["cities"]} == {
        "New York": 2,
        "Berlin": 1,
        "Austin": 1,
    }
    assert body["referers"][0]["name"] == "google.com"
    assert body["cities"][0]["name"] == "New York"


async def test_analytics_period_respects_timezone(api_client: AsyncClient) -> None:
    """
    Границы периода и группировка по дням учитывают переданный часовой пояс.
    """
    token, link = await _register_and_create_link(api_client, alias="analytics-tz")
    link_id: UUID = UUID(link["id"])

    async with AsyncSessionLocal() as session:
        session.add(
            ClickEvent(
                link_id=link_id,
                clicked_at=datetime(2026, 1, 1, 23, 30, tzinfo=UTC),
                visitor_hash="d" * 64,
                browser="Chrome",
                os="Windows",
                device_type="desktop",
            )
        )
        await session.commit()

    utc_response: Response = await api_client.get(
        f"/api/v1/links/{link_id}/analytics",
        headers=_auth_headers(token),
        params={"from": "2026-01-01", "to": "2026-01-01", "tz": "UTC"},
    )
    moscow_day_two_response: Response = await api_client.get(
        f"/api/v1/links/{link_id}/analytics",
        headers=_auth_headers(token),
        params={"from": "2026-01-02", "to": "2026-01-02", "tz": "Europe/Moscow"},
    )
    moscow_day_one_response: Response = await api_client.get(
        f"/api/v1/links/{link_id}/analytics",
        headers=_auth_headers(token),
        params={"from": "2026-01-01", "to": "2026-01-01", "tz": "Europe/Moscow"},
    )

    assert utc_response.status_code == status.HTTP_200_OK
    assert utc_response.json()["total_clicks"] == 1
    assert utc_response.json()["timeseries"] == [{"date": "2026-01-01", "clicks": 1, "unique_clicks": 1}]

    assert moscow_day_two_response.status_code == status.HTTP_200_OK
    assert moscow_day_two_response.json()["total_clicks"] == 1
    assert moscow_day_two_response.json()["timeseries"] == [{"date": "2026-01-02", "clicks": 1, "unique_clicks": 1}]

    assert moscow_day_one_response.status_code == status.HTTP_200_OK
    assert moscow_day_one_response.json()["total_clicks"] == 0
    assert moscow_day_one_response.json()["timeseries"] == [{"date": "2026-01-01", "clicks": 0, "unique_clicks": 0}]


async def test_analytics_default_range_and_validation_and_ownership(api_client: AsyncClient) -> None:
    """
    Проверяет период по умолчанию, валидацию параметров, 401 и 404 для чужих.
    """
    token, link = await _register_and_create_link(api_client, alias="analytics-default")
    link_id: UUID = UUID(link["id"])
    today_utc = datetime.now(UTC).date()

    async with AsyncSessionLocal() as session:
        session.add(
            ClickEvent(
                link_id=link_id,
                clicked_at=datetime.now(UTC),
                visitor_hash="e" * 64,
                browser="Chrome",
                os="Windows",
                device_type="desktop",
            )
        )
        await session.commit()

    default_response: Response = await api_client.get(
        f"/api/v1/links/{link_id}/analytics",
        headers=_auth_headers(token),
    )
    assert default_response.status_code == status.HTTP_200_OK
    default_body: dict[str, Any] = default_response.json()
    assert default_body["total_clicks"] == 1
    assert len(default_body["timeseries"]) == 7
    assert default_body["timeseries"][-1]["date"] == today_utc.isoformat()

    bad_tz_response: Response = await api_client.get(
        f"/api/v1/links/{link_id}/analytics",
        headers=_auth_headers(token),
        params={"tz": "Invalid/Zone"},
    )
    bad_range_response: Response = await api_client.get(
        f"/api/v1/links/{link_id}/analytics",
        headers=_auth_headers(token),
        params={"from": "2026-01-05", "to": "2026-01-01"},
    )
    no_auth_response: Response = await api_client.get(f"/api/v1/links/{link_id}/analytics")
    other_token: str = await _register_user(api_client)
    foreign_response: Response = await api_client.get(
        f"/api/v1/links/{link_id}/analytics",
        headers=_auth_headers(other_token),
    )
    missing_response: Response = await api_client.get(
        f"/api/v1/links/{uuid4()}/analytics",
        headers=_auth_headers(token),
    )

    assert bad_tz_response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert bad_tz_response.json()["error"]["code"] == "invalid_query"
    assert bad_range_response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert bad_range_response.json()["error"]["code"] == "invalid_query"
    assert no_auth_response.status_code == status.HTTP_401_UNAUTHORIZED
    assert foreign_response.status_code == status.HTTP_404_NOT_FOUND
    assert missing_response.status_code == status.HTTP_404_NOT_FOUND


async def test_analytics_period_range_and_date_boundaries(api_client: AsyncClient) -> None:
    """
    Аналитика принимает максимум 366 дней, крайнюю дату 1970-01-01 и
    отклоняет превышение диапазона, будущие и слишком старые даты.
    """
    token, link = await _register_and_create_link(api_client, alias="analytics-limits")
    link_id: UUID = UUID(link["id"])
    headers: dict[str, str] = _auth_headers(token)
    today_utc: date = datetime.now(UTC).date()
    max_start: date = today_utc - timedelta(days=ANALYTICS_MAX_RANGE_DAYS - 1)
    over_start: date = max_start - timedelta(days=1)
    url: str = f"/api/v1/links/{link_id}/analytics"

    max_response: Response = await api_client.get(
        url,
        headers=headers,
        params={"from": max_start.isoformat(), "to": today_utc.isoformat(), "tz": "UTC"},
    )
    over_response: Response = await api_client.get(
        url,
        headers=headers,
        params={"from": over_start.isoformat(), "to": today_utc.isoformat(), "tz": "UTC"},
    )
    future_response: Response = await api_client.get(
        url,
        headers=headers,
        params={"from": today_utc.isoformat(), "to": (today_utc + timedelta(days=1)).isoformat(), "tz": "UTC"},
    )
    min_response: Response = await api_client.get(
        url,
        headers=headers,
        params={"from": ANALYTICS_MIN_DATE.isoformat(), "to": ANALYTICS_MIN_DATE.isoformat(), "tz": "UTC"},
    )
    before_min_response: Response = await api_client.get(
        url,
        headers=headers,
        params={
            "from": (ANALYTICS_MIN_DATE - timedelta(days=1)).isoformat(),
            "to": ANALYTICS_MIN_DATE.isoformat(),
            "tz": "UTC",
        },
    )

    assert max_response.status_code == status.HTTP_200_OK
    assert len(max_response.json()["timeseries"]) == ANALYTICS_MAX_RANGE_DAYS
    assert over_response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert over_response.json()["error"]["code"] == "invalid_query"
    assert future_response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert future_response.json()["error"]["code"] == "invalid_query"
    assert min_response.status_code == status.HTTP_200_OK
    assert min_response.json()["timeseries"] == [
        {"date": ANALYTICS_MIN_DATE.isoformat(), "clicks": 0, "unique_clicks": 0}
    ]
    assert before_min_response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert before_min_response.json()["error"]["code"] == "invalid_query"
