"""
MCP-middleware для учёта вызовов инструментов в Prometheus-метриках.
"""

import time
from typing import Any

from mcp.server import MethodHandler, MethodMiddleware, ServerRequestContext
from mcp_types import CallToolRequestParams, CallToolResult, Result

from app.core import (
    AUDIT_ACTOR_MCP,
    AUDIT_ENTITY_MCP_TOOL,
    AUDIT_EVENT_MCP_TOOL_CALL,
    AUDIT_RESULT_FAILURE,
    AUDIT_RESULT_SUCCESS,
    log_audit_event,
    record_mcp_tool_call,
)

from .consts import MCP_STATUS_ERROR, MCP_STATUS_OK


class McpToolMetricsMiddleware(MethodMiddleware):
    """
    Оборачивает ``tools/call`` и обновляет метрики длительности/ошибок.

    Notes:
        Регистрируется в ``mcp_server.middleware`` в ``app.mcp.server``.
        Для каждого вызова инструмента увеличивает
        ``shortify_mcp_tool_calls_total{tool,status}`` и наблюдает
        ``shortify_mcp_tool_call_duration_seconds{tool}``. Статус ``error``
        выставляется как для результата с ``is_error=True``, так и для
        исключения, которое пробрасывается дальше в MCP SDK.

    Examples:
        >>> mcp_server.middleware.append(McpToolMetricsMiddleware())
    """

    async def on_call_tool(
        self,
        ctx: ServerRequestContext[Any],
        params: CallToolRequestParams,
        call_next: MethodHandler[CallToolRequestParams, Result],
    ) -> Result:
        """
        Измеряет длительность вызова MCP-инструмента и фиксирует его статус.

        Args:
            ctx: Контекст запроса MCP-сервера.
            params: Параметры ``tools/call`` (включая имя инструмента).
            call_next: Следующий обработчик в цепочке middleware.

        Returns:
            Result: Результат выполнения инструмента без изменений.

        Raises:
            Exception: Пробрасывает исключение обработчика после фиксации
                метрики ошибки.

        Notes:
            Метка ``tool`` берётся из ``params.name``; статус ``error``
            выставляется при исключении или ``CallToolResult.is_error``.
            Каждый вызов также фиксируется в аудит-логе ``shortify.audit``
            событием ``mcp.tool_call`` (без аргументов и секретов).

        Examples:
            >>> result = await middleware.on_call_tool(ctx, params, call_next)  # doctest: +SKIP
        """
        tool_name: str = params.name
        started_at: float = time.perf_counter()
        status: str = MCP_STATUS_OK

        try:
            result: Result = await call_next(ctx, params)
        except Exception:
            record_mcp_tool_call(
                tool=tool_name,
                status=MCP_STATUS_ERROR,
                duration_seconds=time.perf_counter() - started_at,
            )
            log_audit_event(
                AUDIT_EVENT_MCP_TOOL_CALL,
                actor_type=AUDIT_ACTOR_MCP,
                entity_type=AUDIT_ENTITY_MCP_TOOL,
                result=AUDIT_RESULT_FAILURE,
                details={"tool": tool_name},
            )
            raise

        if isinstance(result, CallToolResult) and result.is_error:
            status = MCP_STATUS_ERROR

        record_mcp_tool_call(
            tool=tool_name,
            status=status,
            duration_seconds=time.perf_counter() - started_at,
        )
        log_audit_event(
            AUDIT_EVENT_MCP_TOOL_CALL,
            actor_type=AUDIT_ACTOR_MCP,
            entity_type=AUDIT_ENTITY_MCP_TOOL,
            result=AUDIT_RESULT_SUCCESS if status == MCP_STATUS_OK else AUDIT_RESULT_FAILURE,
            details={"tool": tool_name},
        )

        return result
