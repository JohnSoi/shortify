"""
Служебные утилиты ядра приложения Shortify.
"""

import logging
from collections.abc import Mapping
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .consts import (
    DEFAULT_HTTP_DETAILS,
    DEFAULT_HTTP_ERROR,
    HTTP_ERROR_DEFAULTS,
    INTERNAL_ERROR_CODE,
    INTERNAL_ERROR_MESSAGE,
    VALIDATION_ERROR_CODE,
    VALIDATION_ERROR_MESSAGE,
)
from .exceptions import AppError

logger: logging.Logger = logging.getLogger(__name__)


def build_error_response(
    status_code: int,
    error_code: str,
    message: str,
    details: Any = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    """
    Формирует JSON-ответ единого формата ошибки.

    Args:
        status_code: HTTP-статус ответа.
        error_code: Машиночитаемый код ошибки.
        message: Человекочитаемое описание ошибки.
        details: Необязательные дополнительные данные.
        headers: Необязательные HTTP-заголовки ответа.

    Returns:
        JSONResponse: Ответ с телом ``{"error": {"code", "message", "details"}}``.

    Notes:
        Используется всеми обработчиками ошибок для единообразного формата.

    Examples:
        >>> response = build_error_response(404, "not_found", "Ресурс не найден")
        >>> response.status_code
        404
    """
    content: dict[str, Any] = {
        "error": {
            "code": error_code,
            "message": message,
            "details": details,
        }
    }

    return JSONResponse(status_code=status_code, content=content, headers=headers)


def resolve_http_error(status_code: int, detail: Any) -> tuple[str, str]:
    """
    Подбирает код и сообщение для стандартного HTTP-исключения Starlette.

    Args:
        status_code: HTTP-статус исключения.
        detail: Значение ``detail`` из исключения.

    Returns:
        tuple[str, str]: Пара ``(код ошибки, сообщение)``.

    Notes:
        Если ``detail`` не является строкой или совпадает со стандартным
        англоязычным сообщением Starlette, используется сообщение по умолчанию.

    Examples:
        >>> resolve_http_error(404, "Not Found")
        ('not_found', "Ресурс не найден")
    """
    defaults: tuple[str, str] = HTTP_ERROR_DEFAULTS.get(status_code, DEFAULT_HTTP_ERROR)
    default_code, default_message = defaults

    if isinstance(detail, str) and detail and detail not in DEFAULT_HTTP_DETAILS:
        return default_code, detail

    return default_code, default_message


def _merge_rate_limit_headers(
    request: Request,
    headers: Mapping[str, str] | None,
) -> dict[str, str] | None:
    """
    Объединяет заголовки ошибки с заголовками rate limit из состояния запроса.
    """
    stored: Any = getattr(request.state, "rate_limit_headers", None)
    merged: dict[str, str] = dict(stored) if isinstance(stored, Mapping) else {}

    if headers is not None:
        merged.update(headers)

    if not merged:
        return None

    return merged


async def handle_app_error(request: Request, exc: Exception) -> JSONResponse:
    """
    Обрабатывает доменные исключения ``AppError``.

    Args:
        request: Входящий HTTP-запрос.
        exc: Перехваченное исключение.

    Returns:
        JSONResponse: Ответ с кодом и сообщением из ``AppError`` либо 500.

    Notes:
        Используется как обработчик исключений в ``register_exception_handlers``.
        К ответу добавляются заголовки ``X-RateLimit-*``, если зависимость
        rate limiter успела их выставить для текущего запроса.

    Examples:
        >>> import asyncio
        >>> response = asyncio.run(handle_app_error(None, AppError()))  # doctest: +SKIP
    """

    if not isinstance(exc, AppError):
        return build_error_response(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            INTERNAL_ERROR_CODE,
            INTERNAL_ERROR_MESSAGE,
        )

    headers: dict[str, str] | None = _merge_rate_limit_headers(request, exc.headers)

    return build_error_response(
        exc.status_code,
        exc.error_code,
        exc.message,
        details=exc.details,
        headers=headers,
    )


async def handle_validation_error(_request: Request, exc: Exception) -> JSONResponse:
    """
    Обрабатывает ошибки валидации Pydantic/FastAPI.

    Args:
        _request: Входящий HTTP-запрос.
        exc: Перехваченное исключение.

    Returns:
        JSONResponse: Ответ 422 с деталями валидации в едином формате.

    Notes:
        Детали ошибок сериализуются через ``jsonable_encoder``.

    Examples:
        >>> import asyncio
        >>> response = asyncio.run(handle_validation_error(None, Exception()))  # doctest: +SKIP
    """
    details: Any = None

    if isinstance(exc, RequestValidationError):
        details = jsonable_encoder(exc.errors())

    return build_error_response(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        VALIDATION_ERROR_CODE,
        VALIDATION_ERROR_MESSAGE,
        details=details,
    )


async def handle_http_exception(_request: Request, exc: Exception) -> JSONResponse:
    """
    Обрабатывает стандартные HTTP-исключения Starlette/FastAPI.

    Args:
        _request: Входящий HTTP-запрос.
        exc: Перехваченное исключение.

    Returns:
        JSONResponse: Ответ с исходным HTTP-статусом и единым форматом ошибки.

    Notes:
        Заголовки исходного ``HTTPException`` сохраняются в ответе.

    Examples:
        >>> import asyncio
        >>> response = asyncio.run(handle_http_exception(None, Exception()))  # doctest: +SKIP
    """

    if not isinstance(exc, StarletteHTTPException):
        return build_error_response(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            INTERNAL_ERROR_CODE,
            INTERNAL_ERROR_MESSAGE,
        )

    resolved: tuple[str, str] = resolve_http_error(exc.status_code, exc.detail)
    code, message = resolved
    headers: dict[str, str] | None = dict(exc.headers) if exc.headers else None

    return build_error_response(exc.status_code, code, message, headers=headers)


async def handle_unhandled_exception(_request: Request, exc: Exception) -> JSONResponse:
    """
    Обрабатывает непредвиденные исключения.

    Args:
        _request: Входящий HTTP-запрос.
        exc: Перехваченное исключение.

    Returns:
        JSONResponse: Ответ 500 без раскрытия деталей ошибки клиенту.

    Notes:
        Исключение логируется с трассировкой для последующей диагностики.

    Examples:
        >>> import asyncio
        >>> response = asyncio.run(handle_unhandled_exception(None, Exception()))  # doctest: +SKIP
    """
    logger.error("Необработанное исключение при обработке запроса", exc_info=exc)

    return build_error_response(
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        INTERNAL_ERROR_CODE,
        INTERNAL_ERROR_MESSAGE,
    )


def register_exception_handlers(app: FastAPI) -> None:
    """
    Регистрирует единые обработчики ошибок в приложении FastAPI.

    Args:
        app: Экземпляр FastAPI, в который добавляются обработчики.

    Returns:
        None: Функция ничего не возвращает.

    Notes:
        Переопределяет стандартные обработчики FastAPI для
        ``RequestValidationError`` и ``StarletteHTTPException``, а также
        подключает обработку ``AppError`` и непредвиденных исключений.
        Формат ответа: ``{"error": {"code": ..., "message": ..., "details": ...}}``.

    Examples:
        >>> app = FastAPI()
        >>> register_exception_handlers(app)
    """
    app.add_exception_handler(AppError, handle_app_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(StarletteHTTPException, handle_http_exception)
    app.add_exception_handler(Exception, handle_unhandled_exception)
