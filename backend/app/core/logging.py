"""
Структурированное JSON-логирование, контекст запроса и редакция секретов.
"""

import json
import logging
import sys
from collections.abc import Mapping
from contextvars import ContextVar, Token
from datetime import UTC, datetime
from typing import Any

from opentelemetry import trace

from .config import settings
from .consts import (
    LOG_BEARER_PATTERN,
    LOG_REDACTED_VALUE,
    LOG_RESERVED_RECORD_ATTRS,
    LOG_SENSITIVE_KEY_PARTS,
    LOG_SERVICE_NAME,
    LOG_TOKEN_PATTERN,
)

_request_id_var: ContextVar[str | None] = ContextVar("shortify_request_id", default=None)


def bind_request_id(request_id: str) -> Token[str | None]:
    """
    Привязывает идентификатор запроса к текущему контексту выполнения.

    Args:
        request_id: Валидированный идентификатор запроса.

    Returns:
        Token[str | None]: Токен контекстной переменной для последующего
        сброса через ``reset_request_id``.

    Notes:
        Используется middleware в начале обработки HTTP-запроса, чтобы все
        записи логов (включая фоновые задачи и обработчики ошибок) содержали
        одинаковый ``request_id``.

    Examples:
        >>> token = bind_request_id("req-123")
        >>> get_request_id()
        'req-123'
        >>> reset_request_id(token)
    """
    return _request_id_var.set(request_id)


def reset_request_id(token: Token[str | None]) -> None:
    """
    Восстанавливает предыдущее значение контекстного идентификатора запроса.

    Args:
        token: Токен, полученный от ``bind_request_id``.

    Returns:
        None: Функция ничего не возвращает.

    Notes:
        Вызывается в ``finally`` middleware, чтобы не «протекать» между
        запросами при переиспользовании контекста.

    Examples:
        >>> token = bind_request_id("req-123")
        >>> reset_request_id(token)
    """
    _request_id_var.reset(token)


def get_request_id() -> str | None:
    """
    Возвращает идентификатор текущего HTTP-запроса из контекста.

    Returns:
        str | None: Значение ``request_id`` или ``None`` вне контекста запроса.

    Notes:
        Используется JSON-форматтером логов и access-логгером; не требует
        передачи параметра в каждую функцию.

    Examples:
        >>> get_request_id() is None
        True
    """
    return _request_id_var.get()


def _is_sensitive_key(key: str) -> bool:
    """
    Проверяет, относится ли ключ поля лога к чувствительным данным.
    """
    lowered: str = key.lower()

    return any(part in lowered for part in LOG_SENSITIVE_KEY_PARTS)


def _redact_sensitive_text(value: str) -> str:
    """
    Маскирует API-ключи и Bearer-токены внутри строкового значения.
    """
    masked: str = LOG_TOKEN_PATTERN.sub(LOG_REDACTED_VALUE, value)

    return LOG_BEARER_PATTERN.sub(f"Bearer {LOG_REDACTED_VALUE}", masked)


def redact_log_value(key: str, value: Any) -> Any:
    """
    Рекурсивно редактирует значение поля лога, скрывая секреты.

    Args:
        key: Имя поля (используется для проверки на чувствительность).
        value: Значение поля любого типа.

    Returns:
        Any: Значение с заменёнными секретами; для словарей и списков
        редактирование выполняется рекурсивно.

    Notes:
        Ключи, содержащие ``password``, ``token``, ``authorization``,
        ``cookie``, ``secret``, ``api_key``/``apikey``, ``plain_key`` или
        ``credential``, полностью заменяются на ``[REDACTED]``. В строках
        дополнительно маскируются последовательности ``shrt_...`` и
        ``Bearer ...``.

    Examples:
        >>> redact_log_value("password", "secret")
        '[REDACTED]'
        >>> redact_log_value("note", "token shrt_abcdef")
        'token [REDACTED]'
    """

    if _is_sensitive_key(key):
        return LOG_REDACTED_VALUE

    if isinstance(value, str):
        return _redact_sensitive_text(value)

    if isinstance(value, Mapping):
        return {str(item_key): redact_log_value(str(item_key), item_value) for item_key, item_value in value.items()}

    if isinstance(value, (list, tuple)):
        return [redact_log_value(key, item) for item in value]

    return value


class JsonLogFormatter(logging.Formatter):
    """
    Форматтер логов в однострочный JSON с редакцией секретов.

    Notes:
        В JSON попадают базовые поля ``timestamp``, ``level``, ``service``,
        ``logger`` и ``message``, контекстный ``request_id`` (если есть),
        трассировка исключения и произвольные поля из ``extra``. Стандартные
        атрибуты ``LogRecord`` не дублируются. Время записывается в UTC в
        формате ISO 8601.

    Examples:
        >>> import logging
        >>> record = logging.LogRecord("demo", logging.INFO, __file__, 1, "Привет", (), None)
        >>> '"service":"shortify-backend"' in JsonLogFormatter().format(record)
        True
    """

    def format(self, record: logging.LogRecord) -> str:
        """
        Преобразует запись лога в JSON-строку.

        Args:
            record: Запись лога стандартного модуля ``logging``.

        Returns:
            str: Однострочный JSON с полями записи и отредактированными
            секретами.

        Notes:
            Исключения сериализуются в поле ``exception``, а ``extra``-поля
            добавляются в верхний уровень JSON. Несериализуемые значения
            преобразуются через ``str``.

        Examples:
            >>> import logging
            >>> record = logging.LogRecord("demo", logging.INFO, __file__, 1, "msg", (), None)
            >>> JsonLogFormatter().format(record).startswith("{")
            True
        """
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "service": LOG_SERVICE_NAME,
            "logger": record.name,
            "message": redact_log_value("message", record.getMessage()),
        }
        request_id: str | None = get_request_id()

        if request_id is not None:
            payload["request_id"] = request_id

        if record.exc_info:
            payload["exception"] = redact_log_value("exception", self.formatException(record.exc_info))

        if record.stack_info:
            payload["stack"] = redact_log_value("stack", self.formatStack(record.stack_info))

        for key, value in record.__dict__.items():
            if key in LOG_RESERVED_RECORD_ATTRS or key.startswith("_"):
                continue

            payload[key] = redact_log_value(key, value)

        span_context = trace.get_current_span().get_span_context()

        if span_context.is_valid:
            payload["trace_id"] = format(span_context.trace_id, "032x")
            payload["span_id"] = format(span_context.span_id, "016x")

        return json.dumps(payload, ensure_ascii=False, default=str, separators=(",", ":"))


def configure_logging() -> None:
    """
    Настраивает корневой логгер приложения на JSON-вывод в ``stderr``.

    Returns:
        None: Функция ничего не возвращает.

    Notes:
        Вызывается при создании FastAPI-приложения. Повторный вызов
        переустанавливает обработчики без дублирования. Уровень берётся из
        ``LOG_LEVEL``. Логгер ``uvicorn.access`` отключается, так как
        access-логи пишет ``RequestContextMiddleware``; ``uvicorn.error``
        пробрасывается в корневой JSON-обработчик.

    Examples:
        >>> configure_logging()
    """
    level_value: Any = getattr(logging, settings.log_level.upper(), logging.INFO)
    level: int = level_value if isinstance(level_value, int) else logging.INFO

    handler: logging.Handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(JsonLogFormatter())

    root_logger: logging.Logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(level)

    for logger_name in ("uvicorn", "uvicorn.error"):
        logger_instance: logging.Logger = logging.getLogger(logger_name)
        logger_instance.handlers.clear()
        logger_instance.propagate = True
        logger_instance.setLevel(level)

    access_logger: logging.Logger = logging.getLogger("uvicorn.access")
    access_logger.handlers.clear()
    access_logger.propagate = False
    access_logger.disabled = True
