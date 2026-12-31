"""
Доменные исключения приложения Shortify.
"""

from collections.abc import Mapping
from typing import Any

from fastapi import status

from .consts import INTERNAL_ERROR_CODE, INTERNAL_ERROR_MESSAGE


class AppError(Exception):
    """
    Базовое доменное исключение приложения.

    Attributes:
        status_code: HTTP-статус ответа.
        error_code: Машиночитаемый код ошибки для клиента.
        message: Человекочитаемое описание ошибки.
        details: Необязательные дополнительные данные (например, детали валидации).
        headers: Необязательные HTTP-заголовки, добавляемые к ответу с ошибкой.

    Notes:
        Наследники переопределяют ``status_code``, ``error_code`` и
        ``default_message``. Обработчик ``handle_app_error`` из
        ``app.core.utils`` преобразует исключение в единый JSON-формат
        ``{"error": {...}}``.

    Examples:
        >>> error = AppError("Что-то пошло не так")
        >>> error.status_code
        500
        >>> error.error_code
        'internal_error'
    """

    status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR
    error_code: str = INTERNAL_ERROR_CODE
    default_message: str = INTERNAL_ERROR_MESSAGE

    def __init__(
        self,
        message: str | None = None,
        *,
        error_code: str | None = None,
        status_code: int | None = None,
        details: Any = None,
        headers: Mapping[str, str] | None = None,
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
            headers: Необязательные HTTP-заголовки ответа с ошибкой.

        Notes:
            Значения по умолчанию задаются на уровне класса, поэтому
            наследникам достаточно переопределить атрибуты класса.

        Examples:
            >>> error = AppError("Ошибка", error_code="custom", status_code=400)
            >>> error.status_code
            400
        """
        self.message: str = message if message is not None else self.default_message
        self.error_code: str = error_code if error_code is not None else type(self).error_code

        self.status_code: int = status_code if status_code is not None else type(self).status_code

        self.details: Any = details

        self.headers: dict[str, str] | None = dict(headers) if headers is not None else None

        super().__init__(self.message)


class InvalidURLError(AppError):
    """
    Ошибка валидации исходного URL.

    Notes:
        Используется, если URL пустой, длиннее 2048 символов, содержит
        запрещённую схему, не имеет домена или ведёт на собственный хост.
    """

    status_code: int = status.HTTP_422_UNPROCESSABLE_CONTENT
    error_code: str = "invalid_url"
    default_message: str = "Некорректный URL"


class InvalidExpirationError(AppError):
    """
    Ошибка некорректного срока действия ссылки.

    Notes:
        Используется, если срок действия раньше минимально допустимого
        значения ``LINK_MIN_TTL_MINUTES`` от текущего момента. Возвращает
        HTTP 422 и код ``invalid_expiration``.
    """

    status_code: int = status.HTTP_422_UNPROCESSABLE_CONTENT
    error_code: str = "invalid_expiration"
    default_message: str = "Срок действия ссылки должен быть не ранее чем через 1 час"


class InvalidAliasError(AppError):
    """
    Ошибка валидации пользовательского алиаса.

    Notes:
        Возникает при несоответствии формату ``^[a-zA-Z0-9_-]{3,32}$``.
    """

    status_code: int = status.HTTP_422_UNPROCESSABLE_CONTENT
    error_code: str = "invalid_alias"
    default_message: str = "Некорректный алиас"


class ReservedAliasError(AppError):
    """
    Ошибка попытки использовать зарезервированный алиас.

    Notes:
        Зарезервированные пути (``api``, ``login``, ``mcp`` и др.) нельзя
        занимать под короткие ссылки.
    """

    status_code: int = status.HTTP_422_UNPROCESSABLE_CONTENT
    error_code: str = "reserved_alias"
    default_message: str = "Алиас зарезервирован"


class TokenError(AppError):
    """
    Ошибка декодирования или проверки JWT-токена.

    Notes:
        Возвращает HTTP 401 и код ``invalid_token``.
    """

    status_code: int = status.HTTP_401_UNAUTHORIZED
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

    status_code: int = status.HTTP_401_UNAUTHORIZED
    error_code: str = "unauthorized"
    default_message: str = "Требуется авторизация"


class ForbiddenError(AppError):
    """
    Ошибка недостатка прав для выполнения операции.

    Notes:
        Возвращает HTTP 403 и код ``forbidden``.
    """

    status_code: int = status.HTTP_403_FORBIDDEN
    error_code: str = "forbidden"
    default_message: str = "Доступ запрещён"


class NotFoundError(AppError):
    """
    Ошибка отсутствия запрошенного ресурса.

    Notes:
        Возвращает HTTP 404 и код ``not_found``.
    """

    status_code: int = status.HTTP_404_NOT_FOUND
    error_code: str = "not_found"
    default_message: str = "Ресурс не найден"


class InvalidQueryError(AppError):
    """
    Ошибка некорректных параметров запроса (таймзона, диапазон дат и т. п.).

    Notes:
        Возвращает HTTP 422 и код ``invalid_query``.
    """

    status_code: int = status.HTTP_422_UNPROCESSABLE_CONTENT
    error_code: str = "invalid_query"
    default_message: str = "Некорректные параметры запроса"


class GoneError(AppError):
    """
    Ошибка недоступности ресурса по причине истечения срока или отключения.

    Notes:
        Возвращает HTTP 410 и код ``gone``. Используется для истёкших или
        отключённых коротких ссылок при запросах JSON-клиентов.
    """

    status_code: int = status.HTTP_410_GONE
    error_code: str = "gone"
    default_message: str = "Ссылка неактивна или срок её действия истёк"


class ConflictError(AppError):
    """
    Ошибка конфликта данных (например, занятый алиас или email).

    Notes:
        Возвращает HTTP 409 и код ``conflict``.
    """

    status_code: int = status.HTTP_409_CONFLICT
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

    status_code: int = status.HTTP_429_TOO_MANY_REQUESTS
    error_code: str = "rate_limit_exceeded"
    default_message: str = "Слишком много запросов"
