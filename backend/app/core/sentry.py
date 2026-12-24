"""
Опциональная интеграция с Sentry/GlitchTip для backend Shortify.
"""

from typing import Any

import sentry_sdk
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.integrations.redis import RedisIntegration
from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration
from sentry_sdk.types import Event, Hint

from .config import settings
from .consts import SENTRY_SCRUBBED_HEADERS, SENTRY_SCRUBBED_REQUEST_FIELDS
from .logging import get_request_id

_sentry_enabled: bool = False


def _scrub_request_data(event: Event) -> None:
    """
    Удаляет тела запросов, cookie и чувствительные заголовки из события Sentry.
    """
    request: Any = event.get("request")

    if not isinstance(request, dict):
        return

    request_data: dict[str, Any] = request

    for field_name in SENTRY_SCRUBBED_REQUEST_FIELDS:
        request_data.pop(field_name, None)

    headers: Any = request_data.get("headers")

    if isinstance(headers, dict):
        headers_dict: dict[str, Any] = headers

        for header_name in list(headers_dict):
            if header_name.lower() in SENTRY_SCRUBBED_HEADERS:
                headers_dict.pop(header_name, None)


def _before_send(event: Event, _hint: Hint) -> Event | None:
    """
    Добавляет тег request_id и вычищает чувствительные данные из события.
    """
    request_id: str | None = get_request_id()

    if request_id is not None:
        tags: Any = event.setdefault("tags", {})

        if isinstance(tags, dict):
            tags.setdefault("request_id", request_id)

    _scrub_request_data(event)

    return event


def configure_sentry() -> bool:
    """
    Инициализирует Sentry/GlitchTip, если задан ``SENTRY_DSN``.

    Returns:
        bool: ``True``, если Sentry инициализирован, иначе ``False``.

    Notes:
        При пустом ``SENTRY_DSN`` интеграция полностью отключена и не создаёт
        фоновых ошибок. ``send_default_pii`` выключен, тела запросов и
        чувствительные заголовки не отправляются, а к событиям добавляется тег
        ``request_id`` из контекста логирования. Повторный вызов с уже
        инициализированным клиентом безопасен.

    Examples:
        >>> enabled = configure_sentry()
        >>> isinstance(enabled, bool)
        True
    """
    global _sentry_enabled

    if not settings.sentry_dsn:
        _sentry_enabled = False

        return False

    if _sentry_enabled:
        return True

    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.environment,
        release=settings.sentry_release or None,
        traces_sample_rate=settings.sentry_traces_sample_rate,
        send_default_pii=False,
        max_request_body_size="never",
        integrations=[
            FastApiIntegration(),
            SqlalchemyIntegration(),
            RedisIntegration(),
        ],
        before_send=_before_send,
    )
    _sentry_enabled = True

    return True


def capture_exception(exc: BaseException) -> None:
    """
    Отправляет исключение в Sentry, если интеграция включена.

    Args:
        exc: Перехваченное исключение.

    Returns:
        None: Функция ничего не возвращает.

    Notes:
        Вызывается из ``RequestContextMiddleware`` до преобразования
        необработанного исключения в JSON-ответ ``500``. При отключённом
        Sentry вызов ничего не делает.

    Examples:
        >>> capture_exception(RuntimeError("boom"))
    """

    if _sentry_enabled:
        sentry_sdk.capture_exception(exc)
