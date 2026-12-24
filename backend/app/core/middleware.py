"""
ASGI-middleware контекста запроса: X-Request-ID, access-лог и HTTP-метрики.
"""

import logging
import time
import uuid
from contextvars import Token
from typing import Any, cast

from starlette.datastructures import Headers, MutableHeaders
from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .consts import (
    ACCESS_LOGGER_NAME,
    API_V1_PATH_PREFIX,
    LOG_PATH_MAX_LENGTH,
    REQUEST_ID_HEADER,
    REQUEST_ID_PATTERN,
)
from .logging import bind_request_id, reset_request_id
from .metrics import record_http_request
from .sentry import capture_exception
from .utils import handle_unhandled_exception

logger: logging.Logger = logging.getLogger(ACCESS_LOGGER_NAME)


def _resolve_request_id(headers: Headers) -> str:
    """
    Извлекает валидный X-Request-ID из заголовков или генерирует новый.
    """
    raw_value: str | None = headers.get(REQUEST_ID_HEADER)
    candidate: str = raw_value.strip() if raw_value is not None else ""

    if REQUEST_ID_PATTERN.fullmatch(candidate):
        return candidate

    return uuid.uuid4().hex


def _get_scope_state(scope: Scope) -> dict[str, Any]:
    """
    Возвращает словарь состояния ASGI-scope, создавая его при отсутствии.
    """
    state: Any = scope.get("state")

    if isinstance(state, dict):
        return cast(dict[str, Any], state)

    new_state: dict[str, Any] = {}
    scope["state"] = new_state

    return new_state


def _resolve_route_template(scope: Scope) -> str:
    """
    Возвращает шаблон сработавшего маршрута для метрик и логов.
    """
    route: Any = scope.get("route")
    route_path: Any = getattr(route, "path", None)

    if not isinstance(route_path, str) or not route_path:
        return "unmatched"

    request_path: str = str(scope.get("path", ""))

    if request_path.startswith(API_V1_PATH_PREFIX) and not route_path.startswith(API_V1_PATH_PREFIX):
        return f"{API_V1_PATH_PREFIX}{route_path}"

    return route_path


def _resolve_path(scope: Scope) -> str:
    """
    Возвращает путь запроса без query string, обрезанный до лимита длины.
    """
    path: Any = scope.get("path", "")
    text: str = path if isinstance(path, str) else ""

    return text[:LOG_PATH_MAX_LENGTH]


def _log_access(scope: Scope, *, status_code: int, duration_seconds: float) -> None:
    """
    Пишет структурированную запись access-лога по завершении HTTP-запроса.
    """
    state: Any = scope.get("state")
    extra: dict[str, Any] = {
        "event": "http_request",
        "method": str(scope.get("method", "")),
        "path": _resolve_path(scope),
        "route": _resolve_route_template(scope),
        "status_code": status_code,
        "duration_ms": round(duration_seconds * 1000, 2),
    }

    if isinstance(state, dict):
        state_values: dict[str, Any] = state

        for field_name in ("request_id", "auth_method", "created_via"):
            field_value: Any = state_values.get(field_name)

            if isinstance(field_value, str):
                extra[field_name] = field_value

    log_level: int = logging.ERROR if status_code >= 500 else logging.INFO
    logger.log(log_level, "HTTP-запрос обработан", extra=extra)


class RequestContextMiddleware:
    """
    ASGI-middleware сквозного request_id, access-логирования и HTTP-метрик.

    Notes:
        Принимает входящий ``X-Request-ID`` (если он соответствует шаблону
        ``^[A-Za-z0-9._-]{1,64}$``) или генерирует новый, сохраняет его в
        ``scope["state"]["request_id"]`` и ``ContextVar``, возвращает в ответе
        и добавляет во все JSON-логи запроса. После завершения запроса пишет
        access-лог ``shortify.access`` и обновляет счётчики/гистограммы
        ``prometheus_client``. Необработанные исключения передаются в
        ``handle_unhandled_exception`` с сохранением контекста ``request_id``.

    Examples:
        >>> app.add_middleware(RequestContextMiddleware)
    """

    def __init__(self, app: ASGIApp) -> None:
        """
        Сохраняет оборачиваемое ASGI-приложение.

        Args:
            app: Оборачиваемое ASGI-приложение.
        """
        self.app: ASGIApp = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """
        Обрабатывает HTTP-запрос: request_id, логирование, метрики, ошибки.

        Args:
            scope: ASGI-scope запроса.
            receive: Функция приёма ASGI-сообщений.
            send: Функция отправки ASGI-сообщений.

        Returns:
            None: Функция ничего не возвращает.

        Notes:
            Для не-HTTP событий (lifespan, websocket) middleware просто
            передаёт управление приложению без изменений.

        Examples:
            >>> await middleware(scope, receive, send)  # doctest: +SKIP
        """
        if scope["type"] != "http":
            await self.app(scope, receive, send)

            return

        headers: Headers = Headers(scope=scope)
        request_id: str = _resolve_request_id(headers)
        state: dict[str, Any] = _get_scope_state(scope)
        state["request_id"] = request_id
        token: Token[str | None] = bind_request_id(request_id)
        started_at: float = time.perf_counter()
        status_code: int = 500
        response_started: bool = False

        async def send_with_context(message: Message) -> None:
            """
            Добавляет X-Request-ID к старту ответа и фиксирует HTTP-статус.
            """
            nonlocal status_code, response_started

            if message["type"] == "http.response.start":
                response_started = True
                status_code = int(message["status"])
                mutable_headers: MutableHeaders = MutableHeaders(scope=message)
                mutable_headers[REQUEST_ID_HEADER] = request_id

            await send(message)

        try:
            await self.app(scope, receive, send_with_context)
        except Exception as exc:
            if response_started:
                raise

            capture_exception(exc)
            error_response = await handle_unhandled_exception(Request(scope), exc)
            await error_response(scope, receive, send_with_context)
        finally:
            duration_seconds: float = time.perf_counter() - started_at
            _log_access(scope, status_code=status_code, duration_seconds=duration_seconds)
            record_http_request(
                method=str(scope.get("method", "")),
                route=_resolve_route_template(scope),
                status_code=status_code,
                duration_seconds=duration_seconds,
            )
            reset_request_id(token)
