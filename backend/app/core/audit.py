"""
Структурированный аудит-лог значимых действий без секретов и персональных данных.
"""

import logging
import uuid
from collections.abc import Mapping
from typing import Any

from .consts import AUDIT_LOGGER_NAME
from .logging import get_request_id

_audit_logger: logging.Logger = logging.getLogger(AUDIT_LOGGER_NAME)


def log_audit_event(
    event: str,
    *,
    actor_type: str,
    actor_id: uuid.UUID | None = None,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    result: str = "success",
    details: Mapping[str, Any] | None = None,
) -> None:
    """
    Записывает структурированное событие аудита в лог ``shortify.audit``.

    Args:
        event: Имя события (например, ``auth.register``, ``link.create``,
            ``api_key.create``, ``mcp.tool_call``).
        actor_type: Тип инициатора действия: ``user``, ``mcp`` или
            ``anonymous``.
        actor_id: UUID пользователя-инициатора или владельца ключа.
        entity_type: Тип объекта действия (``user``, ``link``, ``api_key``,
            ``mcp_tool``).
        entity_id: UUID объекта действия, если применимо.
        result: Итог операции: ``success`` или ``failure``.
        details: Безопасные дополнительные поля (без паролей, токенов,
            email, сырых IP и полных URL).

    Returns:
        None: Функция ничего не возвращает.

    Notes:
        Запись проходит через ``JsonLogFormatter``, который добавляет
        ``timestamp``, ``request_id`` и ``trace_id`` (при активном
        OpenTelemetry-спане) и дополнительно редактирует чувствительные
        ключи. Аудит-события попадают в общий поток JSON-логов и в Loki.

    Examples:
        >>> log_audit_event(
        ...     "link.create",
        ...     actor_type="user",
        ...     entity_type="link",
        ...     details={"created_via": "web"},
        ... )
    """
    extra: dict[str, Any] = {
        "event": event,
        "audit": True,
        "actor_type": actor_type,
        "result": result,
    }
    request_id: str | None = get_request_id()

    if request_id is not None:
        extra["request_id"] = request_id

    if actor_id is not None:
        extra["actor_id"] = str(actor_id)

    if entity_type is not None:
        extra["entity_type"] = entity_type

    if entity_id is not None:
        extra["entity_id"] = str(entity_id)

    if details:
        extra["details"] = dict(details)

    _audit_logger.info("Аудит-событие", extra=extra)
