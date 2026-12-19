"""
Тесты эндпоинта проверки состояния /health.
"""

from pathlib import Path
from typing import Any

import pytest
from fastapi import status
from fastapi.testclient import TestClient

import app.core as core
from app.core import settings


@pytest.fixture
def healthy_dependencies(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Подменяет проверки БД и Redis, чтобы тесты не зависели от Docker-сервисов.
    """

    async def fake_check_database() -> bool:
        return True

    async def fake_check_redis() -> bool:
        return True

    monkeypatch.setattr(core, "check_database", fake_check_database)
    monkeypatch.setattr(core, "check_redis", fake_check_redis)


def test_health_ok(
    client: TestClient,
    healthy_dependencies: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """
    При доступных зависимостях /health возвращает 200 и статус ok.
    """
    missing_geoip: Path = tmp_path / "missing.mmdb"
    monkeypatch.setattr(settings, "geoip_db_path", str(missing_geoip))

    response: Any = client.get("/health")

    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {
        "status": "ok",
        "db": "ok",
        "redis": "ok",
        "geoip": False,
    }


def test_health_reports_geoip_available(
    client: TestClient,
    healthy_dependencies: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """
    Флаг geoip становится true, если файл базы присутствует.
    """
    geoip_file: Path = tmp_path / "GeoLite2-City.mmdb"
    geoip_file.write_bytes(b"stub")
    monkeypatch.setattr(settings, "geoip_db_path", str(geoip_file))

    response: Any = client.get("/health")

    assert response.status_code == status.HTTP_200_OK
    assert response.json()["geoip"] is True


def test_health_degraded_when_dependencies_fail(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    При недоступной БД или Redis /health возвращает 503.
    """

    async def fake_check_database() -> bool:
        return False

    async def fake_check_redis() -> bool:
        return False

    monkeypatch.setattr(core, "check_database", fake_check_database)
    monkeypatch.setattr(core, "check_redis", fake_check_redis)

    response: Any = client.get("/health")

    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    body: dict[str, object] = response.json()
    assert body["status"] == "error"
    assert body["db"] == "error"
    assert body["redis"] == "error"
    assert isinstance(body["geoip"], bool)
