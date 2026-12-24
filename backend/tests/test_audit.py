"""
Тесты аудит-лога и опциональных интеграций Sentry/OpenTelemetry.
"""

import io
import json
import logging
import uuid
from typing import Any, cast

import pytest
from fastapi import FastAPI
from httpx import AsyncClient, Response

from app.core import (
    JsonLogFormatter,
    capture_exception,
    configure_sentry,
    configure_tracing,
    settings,
    shutdown_tracing,
)

AUDIT_LOGGER_NAME: str = "shortify.audit"


def _attach_audit_handler() -> tuple[logging.Handler, io.StringIO, list[logging.Handler], bool]:
    """
    Подключает перехватчик JSON-логов аудита и возвращает состояние для отката.
    """
    stream: io.StringIO = io.StringIO()
    handler: logging.Handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonLogFormatter())
    audit_logger: logging.Logger = logging.getLogger(AUDIT_LOGGER_NAME)
    old_handlers: list[logging.Handler] = list(audit_logger.handlers)
    old_propagate: bool = audit_logger.propagate
    audit_logger.handlers = [handler]
    audit_logger.propagate = False
    audit_logger.setLevel(logging.INFO)

    return handler, stream, old_handlers, old_propagate


def _restore_audit_handler(old_handlers: list[logging.Handler], old_propagate: bool) -> None:
    """
    Восстанавливает обработчики логгера аудита после теста.
    """
    audit_logger: logging.Logger = logging.getLogger(AUDIT_LOGGER_NAME)
    audit_logger.handlers = old_handlers
    audit_logger.propagate = old_propagate
    audit_logger.setLevel(logging.NOTSET)


async def test_audit_events_for_account_links_and_api_keys(api_client: AsyncClient) -> None:
    """
    Регистрация, вход, CRUD ссылок и API-ключей пишут структурированный аудит.
    """
    _handler, stream, old_handlers, old_propagate = _attach_audit_handler()

    try:
        email: str = f"test-{uuid.uuid4().hex[:10]}@example.com"
        password: str = "strong-password-123"
        secret_url: str = "https://example.com/audit-secret-target"

        register: Response = await api_client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password},
        )
        assert register.status_code == 201

        login: Response = await api_client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
        )
        assert login.status_code == 200
        token: str = str(login.json()["access_token"])
        auth: dict[str, str] = {"Authorization": f"Bearer {token}"}

        alias: str = f"audit-{uuid.uuid4().hex[:8]}"
        created_link: Response = await api_client.post(
            "/api/v1/links",
            headers=auth,
            json={"original_url": secret_url, "custom_alias": alias, "password": "link-secret-123"},
        )
        assert created_link.status_code == 201
        link_id: str = str(created_link.json()["id"])

        updated_link: Response = await api_client.patch(
            f"/api/v1/links/{link_id}",
            headers=auth,
            json={"title": "Audit title", "is_active": False},
        )
        assert updated_link.status_code == 200

        created_key: Response = await api_client.post(
            "/api/v1/api-keys",
            headers=auth,
            json={"name": "Audit key", "scopes": ["links:read"]},
        )
        assert created_key.status_code == 201
        key_id: str = str(created_key.json()["id"])
        plain_key: str = str(created_key.json()["plain_key"])

        revoked_key: Response = await api_client.delete(f"/api/v1/api-keys/{key_id}", headers=auth)
        assert revoked_key.status_code == 204

        deleted_link: Response = await api_client.delete(f"/api/v1/links/{link_id}", headers=auth)
        assert deleted_link.status_code == 204

        logout: Response = await api_client.post("/api/v1/auth/logout")
        assert logout.status_code == 204
    finally:
        _restore_audit_handler(old_handlers, old_propagate)

    raw_output: str = stream.getvalue()
    payloads: list[dict[str, Any]] = [
        cast(dict[str, Any], json.loads(line)) for line in raw_output.splitlines() if line
    ]
    audit_events: list[dict[str, Any]] = [item for item in payloads if item.get("audit") is True]
    event_names: set[str] = {str(item["event"]) for item in audit_events}

    assert {
        "auth.register",
        "auth.login",
        "auth.logout",
        "link.create",
        "link.update",
        "link.delete",
        "api_key.create",
        "api_key.revoke",
    } <= event_names
    assert all(item["result"] == "success" for item in audit_events)
    assert all(item.get("request_id") for item in audit_events)
    assert all(item["actor_type"] in {"user", "mcp", "anonymous"} for item in audit_events)

    assert email not in raw_output
    assert password not in raw_output
    assert "link-secret" not in raw_output
    assert secret_url not in raw_output
    assert plain_key not in raw_output
    assert "shrt_" not in raw_output


def test_sentry_and_tracing_disabled_without_config(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Без DSN и при OTEL_ENABLED=false интеграции Sentry/OTel безопасно отключены.
    """
    monkeypatch.setattr(settings, "sentry_dsn", "")
    monkeypatch.setattr(settings, "otel_enabled", False)

    assert configure_sentry() is False
    capture_exception(RuntimeError("boom"))
    shutdown_tracing()
    test_app: FastAPI = FastAPI()
    assert configure_tracing(test_app) is False
