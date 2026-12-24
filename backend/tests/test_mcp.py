"""
Интеграционные тесты встроенного MCP-сервера (/mcp).
"""

import base64
import json
import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2
import pytest
from fastapi import status
from httpx import AsyncClient, Response
from mcp.client.client import Client
from mcp.client.streamable_http import streamable_http_client
from prometheus_client import REGISTRY
from sqlalchemy import select

from app.core import AsyncSessionLocal, settings
from app.main import app
from app.mcp import mcp_server
from app.models import ApiKey, Link

TEST_PASSWORD: str = "strong-password-123"
ALL_SCOPES: list[str] = [
    "links:read",
    "links:write",
    "links:delete",
    "analytics:read",
    "qr:read",
]
EXPECTED_TOOLS: set[str] = {
    "shorten_url",
    "list_links",
    "get_link",
    "update_link",
    "delete_link",
    "get_link_analytics",
    "get_link_qr",
}


def _unique_email() -> str:
    """
    Генерирует уникальный тестовый email.
    """
    return f"test-{uuid.uuid4().hex}@example.com"


def _auth_headers(token: str) -> dict[str, str]:
    """
    Формирует заголовок Authorization с Bearer JWT.
    """
    return {"Authorization": f"Bearer {token}"}


async def _register_user(api_client: AsyncClient) -> str:
    """
    Регистрирует тестового пользователя и возвращает JWT.
    """
    response: Response = await api_client.post(
        "/api/v1/auth/register",
        json={"email": _unique_email(), "password": TEST_PASSWORD},
    )
    assert response.status_code == status.HTTP_201_CREATED

    return str(response.json()["access_token"])


async def _create_api_key(
    api_client: AsyncClient,
    *,
    token: str,
    scopes: list[str] | None = None,
    name: str = "MCP test key",
) -> dict[str, Any]:
    """
    Создаёт API-ключ через REST API и возвращает тело ответа.
    """
    response: Response = await api_client.post(
        "/api/v1/api-keys",
        headers=_auth_headers(token),
        json={"name": name, "scopes": scopes if scopes is not None else ALL_SCOPES},
    )
    assert response.status_code == status.HTTP_201_CREATED
    body: dict[str, Any] = response.json()

    return body


def _create_transport(plain_key: str, *, bearer: bool = False) -> Any:
    """
    Создаёт Streamable HTTP транспорт MCP-клиента поверх ASGI-приложения.
    """
    headers: dict[str, str] = {"Authorization": f"Bearer {plain_key}"} if bearer else {"X-API-Key": plain_key}
    http_client: httpx2.AsyncClient = httpx2.AsyncClient(
        transport=httpx2.ASGITransport(app=app),
        base_url="http://localhost:8080",
        headers=headers,
        timeout=30.0,
    )

    return http_client, streamable_http_client("http://localhost:8080/mcp", http_client=http_client)


def _result_text(result: Any) -> str:
    """
    Возвращает текст первого content-блока результата инструмента.
    """
    content: list[Any] = list(result.content)

    return str(getattr(content[0], "text", "")) if content else ""


def _result_is_error(result: Any) -> bool:
    """
    Возвращает флаг ошибки выполнения MCP-инструмента.
    """
    return bool(getattr(result, "is_error", False))


async def test_mcp_requires_valid_api_key(api_client: AsyncClient) -> None:
    """
    Запросы к /mcp без ключа или с неверным/отозванным/просроченным ключом
    получают 401.
    """
    no_key_response: Response = await api_client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
    )
    wrong_key_response: Response = await api_client.post(
        "/mcp",
        headers={"X-API-Key": "shrt_" + "z" * settings.api_key_random_part_length},
        json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
    )
    token: str = await _register_user(api_client)
    created: dict[str, Any] = await _create_api_key(api_client, token=token)
    plain_key: str = str(created["plain_key"])

    revoke_response: Response = await api_client.delete(
        f"/api/v1/api-keys/{created['id']}",
        headers=_auth_headers(token),
    )
    assert revoke_response.status_code == status.HTTP_204_NO_CONTENT

    revoked_response: Response = await api_client.post(
        "/mcp",
        headers={"X-API-Key": plain_key},
        json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
    )
    revoked_bearer_response: Response = await api_client.post(
        "/mcp",
        headers={"Authorization": f"Bearer {plain_key}"},
        json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
    )

    assert no_key_response.status_code == status.HTTP_401_UNAUTHORIZED
    assert wrong_key_response.status_code == status.HTTP_401_UNAUTHORIZED
    assert revoked_response.status_code == status.HTTP_401_UNAUTHORIZED
    assert revoked_bearer_response.status_code == status.HTTP_401_UNAUTHORIZED
    assert no_key_response.json()["error"]["code"] == "unauthorized"


async def test_mcp_requires_fresh_and_active_key(api_client: AsyncClient) -> None:
    """
    Просроченный API-ключ отклоняется middleware с 401.
    """
    token: str = await _register_user(api_client)
    created: dict[str, Any] = await _create_api_key(api_client, token=token)
    plain_key: str = str(created["plain_key"])

    async with AsyncSessionLocal() as session:
        api_key: ApiKey | None = await session.scalar(select(ApiKey).where(ApiKey.id == uuid.UUID(created["id"])))
        assert api_key is not None
        api_key.expires_at = datetime.now(UTC) - timedelta(minutes=1)
        await session.commit()

    response: Response = await api_client.post(
        "/mcp",
        headers={"X-API-Key": plain_key},
        json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["error"]["code"] == "unauthorized"


async def _run_full_tool_cycle(api_client: AsyncClient) -> None:
    """
    MCP-клиент получает список инструментов и проходит цикл создания,
    чтения, обновления, аналитики, QR и удаления ссылки.
    """
    token: str = await _register_user(api_client)
    created_key: dict[str, Any] = await _create_api_key(api_client, token=token)
    plain_key: str = str(created_key["plain_key"])
    alias: str = f"mcp-{uuid.uuid4().hex[:8]}"
    http_client, transport = _create_transport(plain_key)

    async with http_client, Client(transport, mode="legacy") as client:
        tools_result: Any = await client.list_tools()
        tool_names: set[str] = {tool.name for tool in tools_result.tools}
        assert tool_names == EXPECTED_TOOLS

        shorten_result: Any = await client.call_tool(
            "shorten_url",
            {
                "original_url": "https://example.com/mcp-target",
                "custom_alias": alias,
                "title": "MCP link",
                "password": "mcp-password",
            },
        )
        assert not _result_is_error(shorten_result)
        link_data: dict[str, Any] = json.loads(_result_text(shorten_result))
        link_id: str = str(link_data["id"])
        assert link_data["short_code"] == alias
        assert link_data["short_url"] == f"{settings.base_url.rstrip('/')}/{alias}"
        assert link_data["created_via"] == "mcp"
        assert link_data["has_password"] is True

        async with AsyncSessionLocal() as session:
            stored: Link | None = await session.scalar(select(Link).where(Link.id == uuid.UUID(link_id)))
            assert stored is not None
            assert stored.created_via == "mcp"
            assert stored.owner_id is not None

        list_result: Any = await client.call_tool(
            "list_links",
            {"search": alias, "page": 1, "page_size": 10},
        )
        assert not _result_is_error(list_result)
        list_data: dict[str, Any] = json.loads(_result_text(list_result))
        assert list_data["total"] == 1
        assert list_data["items"][0]["id"] == link_id

        get_by_code_result: Any = await client.call_tool("get_link", {"short_code": alias.upper()})
        assert not _result_is_error(get_by_code_result)
        assert json.loads(_result_text(get_by_code_result))["id"] == link_id

        get_by_id_result: Any = await client.call_tool("get_link", {"link_id": link_id})
        assert not _result_is_error(get_by_id_result)
        assert json.loads(_result_text(get_by_id_result))["short_code"] == alias

        update_conflict_result: Any = await client.call_tool(
            "update_link",
            {
                "link_id": link_id,
                "password": "new-password",
                "remove_password": True,
            },
        )
        assert _result_is_error(update_conflict_result)
        assert "Нельзя одновременно" in _result_text(update_conflict_result)

        update_result: Any = await client.call_tool(
            "update_link",
            {
                "link_id": link_id,
                "title": "Updated via MCP",
                "is_active": False,
                "remove_password": True,
            },
        )
        assert not _result_is_error(update_result)
        updated_data: dict[str, Any] = json.loads(_result_text(update_result))
        assert updated_data["title"] == "Updated via MCP"
        assert updated_data["is_active"] is False
        assert updated_data["has_password"] is False

        analytics_result: Any = await client.call_tool("get_link_analytics", {"link_id": link_id})
        assert not _result_is_error(analytics_result)
        analytics_data: dict[str, Any] = json.loads(_result_text(analytics_result))
        assert analytics_data["total_clicks"] == 0
        assert len(analytics_data["timeseries"]) == 7

        svg_result: Any = await client.call_tool(
            "get_link_qr",
            {"link_id": link_id, "format": "svg", "size": 256},
        )
        assert not _result_is_error(svg_result)
        assert "<svg" in _result_text(svg_result)

        png_result: Any = await client.call_tool(
            "get_link_qr",
            {"link_id": link_id, "format": "png", "size": 128},
        )
        assert not _result_is_error(png_result)
        png_bytes: bytes = base64.b64decode(_result_text(png_result))
        assert png_bytes.startswith(b"\x89PNG\r\n\x1a\n")

        delete_result: Any = await client.call_tool("delete_link", {"link_id": link_id})
        assert not _result_is_error(delete_result)
        assert json.loads(_result_text(delete_result)) == {"deleted": True}

        after_delete_result: Any = await client.call_tool("get_link", {"link_id": link_id})
        assert _result_is_error(after_delete_result)
        assert "Ссылка не найдена" in _result_text(after_delete_result)


async def _run_scope_checks(api_client: AsyncClient) -> None:
    """
    Ключ с одним scope получает отказ на инструментах без нужного scope,
    а ключ принимается также в заголовке Authorization Bearer.
    """
    token: str = await _register_user(api_client)
    link_response: Response = await api_client.post(
        "/api/v1/links",
        headers=_auth_headers(token),
        json={"original_url": "https://example.com/ro-target", "custom_alias": "mcp-ro-link"},
    )
    assert link_response.status_code == status.HTTP_201_CREATED
    link_id: str = str(link_response.json()["id"])

    read_only: dict[str, Any] = await _create_api_key(
        api_client,
        token=token,
        name="Read only MCP",
        scopes=["links:read"],
    )
    read_key: str = str(read_only["plain_key"])
    http_client, transport = _create_transport(read_key, bearer=True)

    async with http_client, Client(transport, mode="legacy") as client:
        list_result: Any = await client.call_tool("list_links", {})
        assert not _result_is_error(list_result)

        get_result: Any = await client.call_tool("get_link", {"link_id": link_id})
        assert not _result_is_error(get_result)
        assert json.loads(_result_text(get_result))["short_code"] == "mcp-ro-link"

        denied_calls: list[tuple[str, dict[str, Any], str]] = [
            ("shorten_url", {"original_url": "https://example.com/denied"}, "links:write"),
            ("update_link", {"link_id": link_id, "title": "Denied"}, "links:write"),
            ("delete_link", {"link_id": link_id}, "links:delete"),
            ("get_link_analytics", {"link_id": link_id}, "analytics:read"),
            ("get_link_qr", {"link_id": link_id}, "qr:read"),
        ]

        for tool_name, arguments, required_scope in denied_calls:
            denied_result: Any = await client.call_tool(tool_name, arguments)
            assert _result_is_error(denied_result)
            assert required_scope in _result_text(denied_result)


async def _run_rate_limit_check(api_client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Превышение лимита запросов по API-ключу на /mcp возвращает 429.
    """
    monkeypatch.setattr(settings, "api_key_rate_limit", 1)
    monkeypatch.setattr(settings, "api_key_rate_window_seconds", 60)
    token: str = await _register_user(api_client)
    created: dict[str, Any] = await _create_api_key(api_client, token=token)
    plain_key: str = str(created["plain_key"])
    payload: dict[str, Any] = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "ping",
    }

    first_response: Response = await api_client.post(
        "/mcp",
        headers={"X-API-Key": plain_key},
        json=payload,
    )
    limited_response: Response = await api_client.post(
        "/mcp",
        headers={"X-API-Key": plain_key},
        json=payload,
    )

    assert first_response.headers.get("X-RateLimit-Limit") == "1"
    assert limited_response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
    assert limited_response.headers["X-RateLimit-Limit"] == "1"
    assert limited_response.headers["X-RateLimit-Remaining"] == "0"
    assert int(limited_response.headers["Retry-After"]) >= 1
    assert limited_response.json()["error"]["code"] == "rate_limit_exceeded"


async def test_mcp_tools_scopes_and_rate_limit(
    api_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """
    Запускает Streamable HTTP MCP-сессию и проверяет инструменты, scopes и
    лимит запросов по API-ключу.

    Notes:
        Менеджер MCP-сессий можно запустить только один раз за процесс,
        поэтому все сценарии с реальным MCP-транспортом объединены в один
        тест под общим ``session_manager.run()``.
    """
    with caplog.at_level(logging.INFO, logger="shortify.audit"):
        async with mcp_server.session_manager.run():
            await _run_full_tool_cycle(api_client)
            await _run_scope_checks(api_client)
            await _run_rate_limit_check(api_client, monkeypatch)

    mcp_calls: float = float(
        REGISTRY.get_sample_value("shortify_mcp_tool_calls_total", {"tool": "shorten_url", "status": "ok"}) or 0.0
    )
    assert mcp_calls >= 1.0
    audit_records: list[logging.LogRecord] = [record for record in caplog.records if record.name == "shortify.audit"]
    assert any(getattr(record, "event", None) == "mcp.tool_call" for record in audit_records)
