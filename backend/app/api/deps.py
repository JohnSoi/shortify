"""
Зависимости авторизации и ограничения запросов FastAPI.
"""

from typing import Any

from fastapi import Depends, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import (
    RATE_LIMIT_AUTH_KEY_PREFIX,
    RATE_LIMIT_GUEST_CREATE_KEY_PREFIX,
    RATE_LIMIT_PASSWORD_KEY_PREFIX,
    RATE_LIMIT_REDIRECT_KEY_PREFIX,
    RateLimitResult,
    UnauthorizedError,
    decode_token,
    enforce_rate_limit,
    get_client_ip,
    get_db,
    get_redis,
    seconds_until_utc_midnight,
    settings,
)
from app.models import User
from app.services import get_user_by_id

bearer_scheme: HTTPBearer = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    session: AsyncSession = Depends(get_db),
) -> User:
    """
    Возвращает текущего пользователя по access JWT из заголовка Authorization.

    Args:
        credentials: Извлечённые учётные данные схемы ``Bearer`` или ``None``.
        session: Асинхронная сессия SQLAlchemy.

    Returns:
        User: Активный пользователь, соответствующий ``sub`` токена.

    Raises:
        UnauthorizedError: Если заголовок отсутствует, схема не ``Bearer``,
            пользователь не найден или деактивирован.
        TokenError: Если access-токен некорректен или просрочен.
        ExpiredTokenError: Если срок действия access-токена истёк.

    Notes:
        Права доступа к API-ключам и проверка ``scopes`` будут добавлены в
        этапе 6 в отдельной зависимости ``require_auth``. Текущая зависимость
        принимает только JWT access-токены.

    Examples:
        >>> from fastapi import Depends
        >>> async def handler(user: User = Depends(get_current_user)) -> str:
        ...     return user.email
    """

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError()

    payload = decode_token(credentials.credentials, expected_type="access")
    user: User | None = await get_user_by_id(session, payload.user_id)

    if user is None or not user.is_active:
        raise UnauthorizedError("Пользователь не найден или деактивирован")

    return user


async def auth_rate_limit(
    request: Request,
    response: Response,
    redis: Any = Depends(get_redis),
) -> RateLimitResult:
    """
    Ограничивает частоту запросов регистрации и входа по IP-адресу.

    Args:
        request: Входящий HTTP-запрос.
        response: Объект ответа для добавления заголовков ``X-RateLimit-*``.
        redis: Асинхронный клиент Redis.

    Returns:
        RateLimitResult: Результат проверки лимита.

    Raises:
        RateLimitExceededError: Если превышен лимит ``AUTH_RATE_LIMIT``
            запросов за ``AUTH_RATE_WINDOW_SECONDS`` секунд.

    Notes:
        Использует ключ Redis ``rl:auth:{ip}``. Заголовки лимита добавляются
        как к успешным ответам, так и к ответу ``429``.

    Examples:
        >>> from fastapi import Depends
        >>> async def handler(
        ...     _limit: RateLimitResult = Depends(auth_rate_limit),
        ... ) -> None: ...
    """
    client_ip: str = get_client_ip(request)
    key: str = f"{RATE_LIMIT_AUTH_KEY_PREFIX}{client_ip}"

    result: RateLimitResult = await enforce_rate_limit(
        redis,
        key=key,
        limit=settings.auth_rate_limit,
        window_seconds=settings.auth_rate_window_seconds,
        response=response,
        request=request,
    )

    return result


async def guest_create_rate_limit(
    request: Request,
    response: Response,
    redis: Any = Depends(get_redis),
) -> RateLimitResult:
    """
    Ограничивает гостевые создания ссылок лимитом в сутки UTC по IP.

    Args:
        request: Входящий HTTP-запрос.
        response: Объект ответа для добавления заголовков ``X-RateLimit-*``.
        redis: Асинхронный клиент Redis.

    Returns:
        RateLimitResult: Результат проверки лимита с оставшейся квотой.

    Raises:
        RateLimitExceededError: Если IP исчерпал суточный лимит
            ``GUEST_DAILY_LIMIT``.

    Notes:
        Использует ключ Redis ``rl:guest:create:{ip}`` и окно до ближайшей
        полуночи UTC, поэтому квота сбрасывается ровно в 00:00 UTC.

    Examples:
        >>> from fastapi import Depends
        >>> async def handler(
        ...     _limit: RateLimitResult = Depends(guest_create_rate_limit),
        ... ) -> None: ...
    """
    client_ip: str = get_client_ip(request)
    key: str = f"{RATE_LIMIT_GUEST_CREATE_KEY_PREFIX}{client_ip}"
    window_seconds: int = seconds_until_utc_midnight()

    result: RateLimitResult = await enforce_rate_limit(
        redis,
        key=key,
        limit=settings.guest_daily_limit,
        window_seconds=window_seconds,
        response=response,
        request=request,
    )

    return result


async def redirect_rate_limit(
    request: Request,
    response: Response,
    redis: Any = Depends(get_redis),
) -> RateLimitResult:
    """
    Ограничивает частоту переходов по коротким ссылкам по IP-адресу.

    Args:
        request: Входящий HTTP-запрос.
        response: Объект ответа для добавления заголовков ``X-RateLimit-*``.
        redis: Асинхронный клиент Redis.

    Returns:
        RateLimitResult: Результат проверки лимита.

    Raises:
        RateLimitExceededError: Если превышен лимит ``REDIRECT_RATE_LIMIT``
            запросов за ``REDIRECT_RATE_WINDOW_SECONDS`` секунд.

    Notes:
        Использует ключ Redis ``rl:redir:{ip}``. Возвращаемый результат
        позволяет эндпоинту редиректа вручную выставить заголовки на
        возвращаемом ``RedirectResponse``.

    Examples:
        >>> from fastapi import Depends
        >>> async def handler(
        ...     _limit: RateLimitResult = Depends(redirect_rate_limit),
        ... ) -> None: ...
    """
    client_ip: str = get_client_ip(request)
    key: str = f"{RATE_LIMIT_REDIRECT_KEY_PREFIX}{client_ip}"

    result: RateLimitResult = await enforce_rate_limit(
        redis,
        key=key,
        limit=settings.redirect_rate_limit,
        window_seconds=settings.redirect_rate_window_seconds,
        response=response,
        request=request,
    )

    return result


async def password_attempt_rate_limit(
    short_code: str,
    request: Request,
    response: Response,
    redis: Any = Depends(get_redis),
) -> RateLimitResult:
    """
    Ограничивает число попыток подбора пароля ссылки по коду и IP.

    Args:
        short_code: Короткий код ссылки из пути запроса.
        request: Входящий HTTP-запрос.
        response: Объект ответа для добавления заголовков ``X-RateLimit-*``.
        redis: Асинхронный клиент Redis.

    Returns:
        RateLimitResult: Результат проверки лимита.

    Raises:
        RateLimitExceededError: Если превышен лимит ``PASSWORD_ATTEMPT_LIMIT``
            попыток за ``PASSWORD_ATTEMPT_WINDOW_SECONDS`` секунд.

    Notes:
        Использует ключ Redis ``rl:pwd:{code_lower}:{ip}``, поэтому лимит
        считается отдельно для каждой ссылки и каждого IP-адреса.

    Examples:
        >>> from fastapi import Depends
        >>> async def handler(
        ...     _limit: RateLimitResult = Depends(password_attempt_rate_limit),
        ... ) -> None: ...
    """
    client_ip: str = get_client_ip(request)
    key: str = f"{RATE_LIMIT_PASSWORD_KEY_PREFIX}{short_code.lower()}:{client_ip}"

    result: RateLimitResult = await enforce_rate_limit(
        redis,
        key=key,
        limit=settings.password_attempt_limit,
        window_seconds=settings.password_attempt_window_seconds,
        response=response,
        request=request,
    )

    return result
