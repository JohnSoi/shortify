"""
Аутентификация MCP-запросов по API-ключу и проверка scopes в инструментах.
"""

import uuid
from dataclasses import dataclass
from typing import Any

from fastapi import Request, status
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.deps import extract_api_key_from_request
from app.core import (
    RATE_LIMIT_API_KEY_PREFIX,
    ApiKeyScope,
    AppError,
    AsyncSessionLocal,
    RateLimitExceededError,
    build_error_response,
    build_rate_limit_headers,
    enforce_rate_limit,
    redis_client,
    settings,
)
from app.services import authenticate_api_key


@dataclass(frozen=True, slots=True)
class McpPrincipal:
    """
    Аутентифицированный владелец MCP-запроса и его API-ключ.

    Attributes:
        api_key_id: Идентификатор использованного API-ключа.
        owner_id: Идентификатор владельца ключа.
        scopes: Кортеж разрешённых областей доступа ключа.

    Notes:
        Создаётся middleware ``McpAuthMiddleware`` после проверки API-ключа
        и сохраняется в ``scope["state"]["mcp_principal"]``. Инструменты
        получают его через ``get_mcp_principal`` и ``require_mcp_scope``.
    """

    api_key_id: uuid.UUID
    owner_id: uuid.UUID
    scopes: tuple[str, ...]


class McpAuthMiddleware:
    """
    ASGI-middleware аутентификации запросов к ``/mcp`` по API-ключу.

    Notes:
        Принимает ключ из ``X-API-Key`` или ``Authorization: Bearer shrt_...``.
        Отсутствующий, неверный, отозванный или просроченный ключ получает
        ``401`` в едином JSON-формате ошибок; превышение лимита запросов по
        ключу — ``429`` с ``Retry-After``. При успешной проверке в
        ``scope["state"]["mcp_principal"]`` помещается ``McpPrincipal``,
        а в ответ добавляются заголовки ``X-RateLimit-*``.

    Examples:
        >>> wrapped = McpAuthMiddleware(mcp_app)
    """

    def __init__(self, app: ASGIApp) -> None:
        """
        Сохраняет оборачиваемое ASGI-приложение.

        Args:
            app: ASGI-приложение MCP-сервера.
        """
        self.app: ASGIApp = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """
        Проверяет API-ключ и лимит запросов перед передачей запроса в MCP.

        Args:
            scope: ASGI-scope запроса.
            receive: Функция приёма ASGI-сообщений.
            send: Функция отправки ASGI-сообщений.

        Returns:
            None: Функция ничего не возвращает.
        """
        if scope["type"] != "http":
            await self.app(scope, receive, send)

            return

        request: Request = Request(scope, receive)
        plain_key: str | None = extract_api_key_from_request(request)

        if plain_key is None:
            unauthorized = build_error_response(
                status.HTTP_401_UNAUTHORIZED,
                "unauthorized",
                "Требуется API-ключ",
            )
            await unauthorized(scope, receive, send)

            return

        principal: McpPrincipal

        try:
            async with AsyncSessionLocal() as session:
                api_key = await authenticate_api_key(session, plain_key)
                principal = McpPrincipal(
                    api_key_id=api_key.id,
                    owner_id=api_key.owner_id,
                    scopes=tuple(api_key.scopes),
                )
        except AppError as exc:
            auth_error = build_error_response(
                exc.status_code,
                exc.error_code,
                exc.message,
                details=exc.details,
                headers=exc.headers,
            )
            await auth_error(scope, receive, send)

            return

        try:
            limit_result = await enforce_rate_limit(
                redis_client,
                key=f"{RATE_LIMIT_API_KEY_PREFIX}{principal.api_key_id}",
                limit=settings.api_key_rate_limit,
                window_seconds=settings.api_key_rate_window_seconds,
            )
        except RateLimitExceededError as exc:
            limited = build_error_response(
                exc.status_code,
                exc.error_code,
                exc.message,
                details=exc.details,
                headers=exc.headers,
            )
            await limited(scope, receive, send)

            return

        state: dict[str, Any] = scope.setdefault("state", {})
        state["mcp_principal"] = principal
        rate_headers: dict[str, str] = build_rate_limit_headers(
            limit_result,
            include_retry_after=False,
        )

        async def send_with_headers(message: Message) -> None:
            """
            Добавляет заголовки ``X-RateLimit-*`` к старту HTTP-ответа.
            """
            if message["type"] == "http.response.start":
                headers: MutableHeaders = MutableHeaders(scope=message)

                for header_name, header_value in rate_headers.items():
                    headers.append(header_name, header_value)

            await send(message)

        await self.app(scope, receive, send_with_headers)


def get_mcp_principal(ctx: Context[Any, Any]) -> McpPrincipal:
    """
    Возвращает владельца API-ключа из контекста MCP-инструмента.

    Args:
        ctx: Контекст вызова инструмента, внедряемый MCP SDK.

    Returns:
        McpPrincipal: Аутентифицированный владелец ключа и его scopes.

    Raises:
        ToolError: Если контекст не содержит аутентифицированного ключа.

    Notes:
        Значение устанавливается middleware ``McpAuthMiddleware`` в
        ``scope["state"]["mcp_principal"]`` и читается через ``request.state``
        текущего HTTP-запроса.

    Examples:
        >>> principal = get_mcp_principal(ctx)  # doctest: +SKIP
        >>> principal.owner_id
        UUID('...')
    """
    request: Any = ctx.request_context.request
    state: Any = getattr(request, "state", None)
    principal: Any = getattr(state, "mcp_principal", None) if state is not None else None

    if not isinstance(principal, McpPrincipal):
        raise ToolError("Не удалось определить API-ключ запроса")

    return principal


def require_mcp_scope(ctx: Context[Any, Any], scope: ApiKeyScope) -> McpPrincipal:
    """
    Проверяет наличие требуемого scope у API-ключа MCP-запроса.

    Args:
        ctx: Контекст вызова инструмента.
        scope: Область доступа, необходимая инструменту.

    Returns:
        McpPrincipal: Аутентифицированный владелец ключа.

    Raises:
        ToolError: Если API-ключ не определён или не имеет нужного scope.

    Notes:
        Используется в начале каждого MCP-инструмента; при нехватке прав
        клиент получает понятную ошибку инструмента.

    Examples:
        >>> principal = require_mcp_scope(ctx, "links:read")  # doctest: +SKIP
        >>> "links:read" in principal.scopes
        True
    """
    principal: McpPrincipal = get_mcp_principal(ctx)

    if scope not in principal.scopes:
        raise ToolError(f"Недостаточно прав: требуется scope {scope}")

    return principal
