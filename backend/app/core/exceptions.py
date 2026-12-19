"""
Доменные исключения приложения и единый формат JSON-ответов об ошибках.
"""

import logging
from collections.abc import Mapping
from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger: logging.Logger = logging.getLogger(__name__)


class AppError(Exception):
    """
    Базовое доменное исключение приложения.

    Attributes:
        status_code: HTTP-статус ответа.
        error_code: Машиночитаемый код ошибки для клиента.
        message: Человекочитаемое описание ошибки.
        details: Необязательные дополнительные данные (например, детали валидации).

    Notes:
        Наследники переопределяют ``status_code``, ``error_code`` и
        ``default_message``. Обработчик ``_app_error_handler`` преобразует
        исключение в единый JSON-формат ``{"error": {...}}``.

    Examples:
        >>> error = AppError("Что-то пошло не так")
        >>> error.status_code
        500
        >>> error.error_code
        'internal_error'
    """

    status_code: int = 500
    error_code: str = "internal_error"
    default_message: str = "Внутренняя ошибка сервера"

    def __init__(
        self,
        message: str | None = None,
        *,
        error_code: str | None = None,
        status_code: int | None = None,
        details: Any = None,
    ) -> None:
        """
        Инициализирует доменное исключение.

        Args:
            message: Текст сообщения для клиента. Если не передан,
                используется ``default_message`` класса.
            error_code: Машиночитаемый код ошибки. Если не передан,
                используется ``error_code`` класса.
            status_code: HTTP-статус ответа. Если не передан, используется
                ``status_code`` класса.
            details: Дополнительные сериализуемые данные для поля ``details``.

        Notes:
            Значения по умолчанию задаются на уровне класса, поэтому
            наследникам достаточно переопределить атрибуты класса.

        Examples:
            >>> error = AppError("Ошибка", error_code="custom", status_code=400)
            >>> error.status_code
            400
        """
        self.message: str = message if message is not None else self.default_message
        self.error_code: str | None = error_code if error_code is not None else type(self).error_code

        self.status_code: int | None = status_code if status_code is not None else type(self).status_code
        self.details: Any = details
        super().__init__(self.message)


class InvalidURLError(AppError):
    """
    Ошибка валидации исходного URL.

    Notes:
        Используется, если URL пустой, длиннее 2048 символов, содержит
        запрещённую схему, не имеет домена или ведёт на собственный хост.
    """

    status_code: int = 422
    error_code: str = "invalid_url"
    default_message: str = "Некорректный URL"


class InvalidAliasError(AppError):
    """
    Ошибка валидации пользовательского алиаса.

    Notes:
        Возникает при несоответствии формату ``^[a-zA-Z0-9_-]{3,32}$``.
    """

    status_code: int = 422
    error_code: str = "invalid_alias"
    default_message: str = "Некорректный алиас"


class ReservedAliasError(AppError):
    """
    Ошибка попытки использовать зарезервированный алиас.

    Notes:
        Зарезервированные пути (``api``, ``login``, ``mcp`` и др.) нельзя
        занимать под короткие ссылки.
    """

    status_code: int = 422
    error_code: str = "reserved_alias"
    default_message: str = "Алиас зарезервирован"


class TokenError(AppError):
    """
    Ошибка декодирования или проверки JWT-токена.

    Notes:
        Возвращает HTTP 401 и код ``invalid_token``.
    """

    status_code: int = 401
    error_code: str = "invalid_token"
    default_message: str = "Некорректный токен"


class ExpiredTokenError(TokenError):
    """
    Ошибка истечения срока действия JWT-токена.

    Notes:
        Наследуется от ``TokenError``, но имеет отдельный код
        ``token_expired``, чтобы клиент мог отличить истёкший токен.
    """

    error_code: str = "token_expired"
    default_message: str = "Срок действия токена истёк"


class UnauthorizedError(AppError):
    """
    Ошибка отсутствия или недостаточности учётных данных.

    Notes:
        Возвращает HTTP 401 и код ``unauthorized``.
    """

    status_code: int = 401
    error_code: str = "unauthorized"
    default_message: str = "Требуется авторизация"


class ForbiddenError(AppError):
    """
    Ошибка недостатка прав для выполнения операции.

    Notes:
        Возвращает HTTP 403 и код ``forbidden``.
    """

    status_code: int = 403
    error_code: str = "forbidden"
    default_message: str = "Доступ запрещён"


class NotFoundError(AppError):
    """
    Ошибка отсутствия запрошенного ресурса.

    Notes:
        Возвращает HTTP 404 и код ``not_found``.
    """

    status_code: int = 404
    error_code: str = "not_found"
    default_message: str = "Ресурс не найден"


class ConflictError(AppError):
    """
    Ошибка конфликта данных (например, занятый алиас или email).

    Notes:
        Возвращает HTTP 409 и код ``conflict``.
    """

    status_code: int = 409
    error_code: str = "conflict"
    default_message: str = "Конфликт данных"


class RateLimitExceededError(AppError):
    """
    Ошибка превышения лимита запросов.

    Notes:
        Возвращает HTTP 429 и код ``rate_limit_exceeded``. Заголовки
        ``Retry-After`` и ``X-RateLimit-*`` добавляются на уровне зависимости
        rate limiter'а.
    """

    status_code: int = 429
    error_code: str = "rate_limit_exceeded"
    default_message: str = "Слишком много запросов"


_HTTP_ERROR_DEFAULTS: dict[int, tuple[str, str]] = {
    400: ("bad_request", "Некорректный запрос"),
    401: ("unauthorized", "Требуется авторизация"),
    403: ("forbidden", "Доступ запрещён"),
    404: ("not_found", "Ресурс не найден"),
    405: ("method_not_allowed", "Метод не поддерживается"),
    409: ("conflict", "Конфликт данных"),
    422: ("validation_error", "Ошибка валидации запроса"),
    429: ("too_many_requests", "Слишком много запросов"),
}

_DEFAULT_HTTP_DETAILS: set[str] = {"Not Found", "Method Not Allowed", "Bad Request"}


def _error_response(
    status_code: int,
    error_code: str,
    message: str,
    details: Any = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    """
    Формирует JSON-ответ единого формата ошибки.
    """
    content: dict[str, Any] = {
        "error": {
            "code": error_code,
            "message": message,
            "details": details,
        }
    }
    return JSONResponse(status_code=status_code, content=content, headers=headers)


def _resolve_http_error(status_code: int, detail: Any) -> tuple[str, str]:
    """
    Подбирает код и сообщение для стандартного HTTP-исключения Starlette.
    """
    defaults: tuple[str, str] = _HTTP_ERROR_DEFAULTS.get(
        status_code,
        ("http_error", "Ошибка запроса"),
    )
    default_code, default_message = defaults

    if isinstance(detail, str) and detail and detail not in _DEFAULT_HTTP_DETAILS:
        return default_code, detail

    return default_code, default_message


async def _app_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    """
    Обработчик доменных исключений ``AppError``.
    """
    if not isinstance(exc, AppError):
        return _error_response(500, "internal_error", "Внутренняя ошибка сервера")
    return _error_response(
        exc.status_code,
        exc.error_code,
        exc.message,
        details=exc.details,
    )


async def _validation_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    """
    Обработчик ошибок валидации Pydantic/FastAPI.
    """
    details: Any = None
    if isinstance(exc, RequestValidationError):
        details = jsonable_encoder(exc.errors())
    return _error_response(
        422,
        "validation_error",
        "Ошибка валидации запроса",
        details=details,
    )


async def _http_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    """
    Обработчик стандартных HTTP-исключений Starlette/FastAPI.
    """
    if not isinstance(exc, StarletteHTTPException):
        return _error_response(500, "internal_error", "Внутренняя ошибка сервера")

    resolved: tuple[str, str] = _resolve_http_error(exc.status_code, exc.detail)
    code, message = resolved
    headers: dict[str, str] | None = dict(exc.headers) if exc.headers else None
    return _error_response(exc.status_code, code, message, headers=headers)


async def _unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    """
    Обработчик непредвиденных исключений: логирует и скрывает детали от клиента.
    """
    logger.error("Необработанное исключение при обработке запроса", exc_info=exc)
    return _error_response(500, "internal_error", "Внутренняя ошибка сервера")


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
    app.add_exception_handler(AppError, _app_error_handler)
    app.add_exception_handler(RequestValidationError, _validation_exception_handler)
    app.add_exception_handler(StarletteHTTPException, _http_exception_handler)
    app.add_exception_handler(Exception, _unhandled_exception_handler)
