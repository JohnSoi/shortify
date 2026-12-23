"""
Вспомогательные утилиты API-слоя Shortify.
"""

from fastapi import Request

from app.core import RateLimitResult, build_rate_limit_headers
from app.services import CreatedVia

from .consts import CACHE_CONTROL_HEADER, CACHE_CONTROL_NO_STORE


def wants_json_response(request: Request) -> bool:
    """
    Определяет, ожидает ли клиент JSON-ответ вместо браузерного редиректа.

    Args:
        request: Входящий HTTP-запрос.

    Returns:
        bool: ``True``, если заголовок ``Accept`` содержит
        ``application/json``.

    Notes:
        Используется в ``GET /{short_code}`` для выбора между браузерным
        редиректом на SPA-страницы и JSON-ответом с соответствующим HTTP-
        статусом.

    Examples:
        >>> from starlette.requests import Request
        >>> scope = {
        ...     "type": "http",
        ...     "method": "GET",
        ...     "path": "/abc",
        ...     "headers": [(b"accept", b"application/json")],
        ... }
        >>> wants_json_response(Request(scope))
        True
    """
    accept: str = request.headers.get("accept", "").lower()

    return "application/json" in accept


def build_no_store_headers(
    rate_limit_result: RateLimitResult | None = None,
) -> dict[str, str]:
    """
    Формирует заголовки ответа с запретом кэширования и лимитами.

    Args:
        rate_limit_result: Необязательный результат проверки rate limit.

    Returns:
        dict[str, str]: Заголовок ``Cache-Control: no-store`` и, если передан
        результат лимита, заголовки ``X-RateLimit-*``.

    Notes:
        Применяется к редиректам и служебным ответам ``GET /{short_code}``,
        возвращаемым напрямую как ``Response`` (FastAPI не переносит в них
        заголовки из внедрённого ``Response``).

    Examples:
        >>> headers = build_no_store_headers()
        >>> headers["Cache-Control"]
        'no-store'
    """
    headers: dict[str, str] = {CACHE_CONTROL_HEADER: CACHE_CONTROL_NO_STORE}

    if rate_limit_result is not None:
        rate_headers: dict[str, str] = build_rate_limit_headers(
            rate_limit_result,
            include_retry_after=False,
        )
        headers.update(rate_headers)

    return headers


def get_request_created_via(request: Request) -> CreatedVia:
    """
    Возвращает значение ``created_via`` для создаваемой через HTTP ссылки.

    Args:
        request: Входящий HTTP-запрос.

    Returns:
        CreatedVia: ``"api_key"``, если запрос авторизован API-ключом, иначе
        ``"web"``.

    Notes:
        Значение устанавливается зависимостью ``require_auth`` в
        ``request.state.created_via``.

    Examples:
        >>> from starlette.requests import Request
        >>> request = Request({"type": "http", "method": "POST", "path": "/", "headers": []})
        >>> get_request_created_via(request)
        'web'
    """
    value: object = getattr(request.state, "created_via", "web")

    if value == "api_key":
        return "api_key"

    return "web"
