"""
Тесты наблюдаемости: X-Request-ID, JSON-логи, редакция секретов и метрики.
"""

import io
import json
import logging
import uuid
from typing import Any, cast

from fastapi import FastAPI, Request, status
from fastapi.testclient import TestClient
from prometheus_client import REGISTRY

from app.core import (
    JsonLogFormatter,
    RequestContextMiddleware,
    is_reserved_alias,
    record_background_error,
    record_cache_request,
    record_geoip_fallback,
    record_link_created,
    record_mcp_tool_call,
    record_rate_limit_exceeded,
    record_redirect_result,
)


def _build_test_app() -> FastAPI:
    """
    Создаёт тестовое FastAPI-приложение с RequestContextMiddleware.
    """
    test_app: FastAPI = FastAPI()
    test_app.add_middleware(RequestContextMiddleware)

    @test_app.get("/ping")
    async def ping(request: Request) -> dict[str, str]:
        request.state.auth_method = "jwt"
        request.state.created_via = "web"

        return {"request_id": str(request.state.request_id)}

    @test_app.get("/crash")
    async def crash() -> None:
        raise RuntimeError("boom")

    return test_app


def _format_json_log(**extra: Any) -> dict[str, Any]:
    """
    Форматирует одну запись лога через JsonLogFormatter и возвращает JSON.
    """
    stream: io.StringIO = io.StringIO()
    handler: logging.Handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonLogFormatter())
    test_logger: logging.Logger = logging.getLogger(f"tests.observability.{uuid.uuid4().hex}")
    test_logger.handlers.clear()
    test_logger.addHandler(handler)
    test_logger.propagate = False
    test_logger.setLevel(logging.INFO)
    test_logger.info("Тестовое сообщение с shrt_secret", extra=extra)
    handler.flush()
    raw_line: str = stream.getvalue().strip().splitlines()[-1]
    payload: Any = json.loads(raw_line)

    return cast(dict[str, Any], payload)


def test_request_id_generated_validated_and_returned() -> None:
    """
    Middleware генерирует X-Request-ID при отсутствии и принимает валидный.
    """
    test_app: FastAPI = _build_test_app()

    with TestClient(test_app) as client:
        generated = client.get("/ping")
        accepted = client.get("/ping", headers={"X-Request-ID": "trace_123.abc"})
        rejected = client.get("/ping", headers={"X-Request-ID": "bad id!"})

    generated_id: str = generated.headers["X-Request-ID"]
    assert len(generated_id) == 32
    assert generated.json()["request_id"] == generated_id
    assert accepted.headers["X-Request-ID"] == "trace_123.abc"
    assert accepted.json()["request_id"] == "trace_123.abc"
    assert rejected.headers["X-Request-ID"] != "bad id!"
    assert len(rejected.headers["X-Request-ID"]) == 32


def test_access_log_is_json_with_request_id_and_fields() -> None:
    """
    Access-лог содержит поля запроса, request_id и не содержит query string.
    """
    test_app: FastAPI = _build_test_app()
    stream: io.StringIO = io.StringIO()
    handler: logging.Handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonLogFormatter())
    access_logger: logging.Logger = logging.getLogger("shortify.access")
    old_handlers: list[logging.Handler] = list(access_logger.handlers)
    old_propagate: bool = access_logger.propagate
    access_logger.handlers = [handler]
    access_logger.propagate = False

    try:
        with TestClient(test_app) as client:
            response = client.get("/ping?token=secret", headers={"X-Request-ID": "trace-log-1"})
    finally:
        access_logger.handlers = old_handlers
        access_logger.propagate = old_propagate

    payloads: list[dict[str, Any]] = [json.loads(line) for line in stream.getvalue().splitlines()]
    record: dict[str, Any] = payloads[-1]
    assert response.status_code == status.HTTP_200_OK
    assert record["logger"] == "shortify.access"
    assert record["event"] == "http_request"
    assert record["request_id"] == "trace-log-1"
    assert record["method"] == "GET"
    assert record["path"] == "/ping"
    assert record["route"] == "/ping"
    assert record["status_code"] == status.HTTP_200_OK
    assert isinstance(record["duration_ms"], (int, float))
    assert record["auth_method"] == "jwt"
    assert record["created_via"] == "web"
    assert "secret" not in json.dumps(record, ensure_ascii=False)


def test_unhandled_exception_returns_json_with_request_id() -> None:
    """
    Необработанное исключение возвращает 500 и X-Request-ID через middleware.
    """
    test_app: FastAPI = _build_test_app()

    with TestClient(test_app) as client:
        response = client.get("/crash", headers={"X-Request-ID": "trace-crash-1"})

    assert response.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
    assert response.headers["X-Request-ID"] == "trace-crash-1"
    assert response.json()["error"]["code"] == "internal_error"


def test_json_formatter_redacts_sensitive_values() -> None:
    """
    JsonLogFormatter скрывает секретные поля и маскирует токены в строках.
    """
    payload: dict[str, Any] = _format_json_log(
        password="secret-password",
        token="secret-token",
        authorization="Bearer secret",
        cookie="refresh_token=abc",
        api_key="secret-api-key",
        plain_key="shrt_plain_key",
        safe="visible-value",
        note="use shrt_abcdef and Bearer xyz.token",
    )

    assert payload["password"] == "[REDACTED]"
    assert payload["token"] == "[REDACTED]"
    assert payload["authorization"] == "[REDACTED]"
    assert payload["cookie"] == "[REDACTED]"
    assert payload["api_key"] == "[REDACTED]"
    assert payload["plain_key"] == "[REDACTED]"
    assert payload["safe"] == "visible-value"
    assert "shrt_abcdef" not in payload["note"]
    assert "xyz.token" not in payload["note"]
    assert "shrt_secret" not in payload["message"]
    assert payload["service"] == "shortify-backend"


def test_request_context_updates_http_metrics() -> None:
    """
    Middleware увеличивает счётчик и гистограмму HTTP-запросов.
    """
    test_app: FastAPI = _build_test_app()
    labels: dict[str, str] = {"method": "GET", "route": "/ping", "status": "200"}
    before: float = float(REGISTRY.get_sample_value("shortify_http_requests_total", labels) or 0.0)

    with TestClient(test_app) as client:
        response = client.get("/ping")

    after: float = float(REGISTRY.get_sample_value("shortify_http_requests_total", labels) or 0.0)
    assert response.status_code == status.HTTP_200_OK
    assert after == before + 1.0


def test_metrics_helpers_and_endpoint(client: TestClient) -> None:
    """
    Счётчики доменных метрик обновляются, а /metrics отдаёт формат Prometheus.
    """
    redirect_labels: dict[str, str] = {"result": "ok"}
    redirect_before: float = float(REGISTRY.get_sample_value("shortify_redirects_total", redirect_labels) or 0.0)
    record_redirect_result("ok")
    assert REGISTRY.get_sample_value("shortify_redirects_total", redirect_labels) == redirect_before + 1.0

    link_labels: dict[str, str] = {"created_via": "guest"}
    link_before: float = float(REGISTRY.get_sample_value("shortify_links_created_total", link_labels) or 0.0)
    record_link_created("guest")
    assert REGISTRY.get_sample_value("shortify_links_created_total", link_labels) == link_before + 1.0

    rate_labels: dict[str, str] = {"scope": "auth"}
    rate_before: float = float(REGISTRY.get_sample_value("shortify_rate_limit_exceeded_total", rate_labels) or 0.0)
    record_rate_limit_exceeded("rl:auth:203.0.113.10")
    assert REGISTRY.get_sample_value("shortify_rate_limit_exceeded_total", rate_labels) == rate_before + 1.0

    mcp_labels: dict[str, str] = {"tool": "shorten_url", "status": "ok"}
    mcp_before: float = float(REGISTRY.get_sample_value("shortify_mcp_tool_calls_total", mcp_labels) or 0.0)
    record_mcp_tool_call(tool="shorten_url", status="ok", duration_seconds=0.05)
    assert REGISTRY.get_sample_value("shortify_mcp_tool_calls_total", mcp_labels) == mcp_before + 1.0

    cache_labels: dict[str, str] = {"cache": "redirect", "result": "hit"}
    cache_before: float = float(REGISTRY.get_sample_value("shortify_cache_requests_total", cache_labels) or 0.0)
    record_cache_request(cache="redirect", result="hit")
    assert REGISTRY.get_sample_value("shortify_cache_requests_total", cache_labels) == cache_before + 1.0

    bg_labels: dict[str, str] = {"task": "analytics_record_click"}
    bg_before: float = float(REGISTRY.get_sample_value("shortify_background_errors_total", bg_labels) or 0.0)
    record_background_error("analytics_record_click")
    assert REGISTRY.get_sample_value("shortify_background_errors_total", bg_labels) == bg_before + 1.0

    geo_labels: dict[str, str] = {"reason": "missing_db"}
    geo_before: float = float(REGISTRY.get_sample_value("shortify_geoip_fallback_total", geo_labels) or 0.0)
    record_geoip_fallback("missing_db")
    assert REGISTRY.get_sample_value("shortify_geoip_fallback_total", geo_labels) == geo_before + 1.0

    not_found = client.get("/api/v1/unknown")
    unauthorized = client.get("/api/v1/auth/me")
    metrics_response = client.get("/metrics")

    assert not_found.status_code == status.HTTP_404_NOT_FOUND
    assert unauthorized.status_code == status.HTTP_401_UNAUTHORIZED
    assert metrics_response.status_code == status.HTTP_200_OK
    assert metrics_response.headers["content-type"].startswith("text/plain")
    assert metrics_response.headers["cache-control"] == "no-store"
    assert 'route="unmatched"' in metrics_response.text
    assert 'route="/api/v1/auth/me"' in metrics_response.text
    assert "shortify_http_requests_total" in metrics_response.text
    assert "shortify_http_request_duration_seconds" in metrics_response.text
    assert "shortify_redirects_total" in metrics_response.text
    assert "shortify_links_created_total" in metrics_response.text
    assert "shortify_rate_limit_exceeded_total" in metrics_response.text
    assert "shortify_mcp_tool_calls_total" in metrics_response.text
    assert "shortify_cache_requests_total" in metrics_response.text
    assert "shortify_background_errors_total" in metrics_response.text
    assert "shortify_geoip_fallback_total" in metrics_response.text


def test_metrics_is_reserved_alias() -> None:
    """
    Слово metrics зарезервировано и не может быть кастомным алиасом.
    """
    assert is_reserved_alias("metrics") is True
    assert is_reserved_alias("METRICS") is True
