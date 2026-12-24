"""
Зависимости авторизации и ограничения запросов FastAPI.
"""

from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import Depends, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import (
    RATE_LIMIT_API_KEY_CREATE_KEY_PREFIX,
    RATE_LIMIT_API_KEY_PREFIX,
    RATE_LIMIT_AUTH_KEY_PREFIX,
    RATE_LIMIT_GUEST_CREATE_KEY_PREFIX,
    RATE_LIMIT_PASSWORD_KEY_PREFIX,
    RATE_LIMIT_REDIRECT_KEY_PREFIX,
    RATE_LIMIT_USER_CREATE_KEY_PREFIX,
    ApiKeyScope,
    ForbiddenError,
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
from app.models import ApiKey, User
from app.services import authenticate_api_key, get_user_by_id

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


def extract_api_key_from_request(request: Request) -> str | None:
    """
    Извлекает API-ключ из заголовков ``X-API-Key`` или ``Authorization``.

    Args:
        request: Входящий HTTP-запрос.

    Returns:
        str | None: Строка ключа либо ``None``, если запрос не содержит
        API-ключ (например, используется JWT access-токен).

    Notes:
        Приоритет имеет заголовок ``X-API-Key``; также поддерживается
        ``Authorization: Bearer shrt_...``. JWT-токены без префикса
        ``API_KEY_PREFIX`` не считаются API-ключами.

    Examples:
        >>> from starlette.requests import Request
        >>> scope = {
        ...     "type": "http",
        ...     "method": "GET",
        ...     "path": "/",
        ...     "headers": [(b"x-api-key", b"shrt_example")],
        ... }
        >>> extract_api_key_from_request(Request(scope))
        'shrt_example'
    """
    header_value: str | None = request.headers.get("x-api-key")

    if header_value is not None:
        return header_value.strip()

    authorization: str = request.headers.get("authorization", "")

    if authorization.lower().startswith("bearer "):
        token: str = authorization[7:].strip()

        if token.startswith(settings.api_key_prefix):
            return token

    return None


async def authorize_api_key_request(
    *,
    request: Request,
    response: Response,
    session: AsyncSession,
    redis: Any,
    plain_key: str,
    required_scope: ApiKeyScope,
) -> User:
    """
    Авторизует запрос по API-ключу и проверяет требуемый scope.

    Args:
        request: Входящий HTTP-запрос.
        response: Объект ответа для заголовков ``X-RateLimit-*``.
        session: Асинхронная сессия SQLAlchemy.
        redis: Асинхронный клиент Redis.
        plain_key: Полный секретный API-ключ.
        required_scope: Область доступа, необходимая эндпоинту.

    Returns:
        User: Владелец API-ключа.

    Raises:
        UnauthorizedError: Если ключ недействителен, отозван, просрочен или
            владелец деактивирован.
        ForbiddenError: Если у ключа нет ``required_scope``.
        RateLimitExceededError: Если превышен лимит
            ``API_KEY_RATE_LIMIT`` запросов за окно.

    Notes:
        Лимит считается по ключу Redis ``rl:apikey:{key_id}``. Атрибуты
        ``request.state.auth_method`` и ``request.state.created_via``
        устанавливаются в ``"api_key"`` для последующего аудита.

    Examples:
        >>> user = await authorize_api_key_request(
        ...     request=request,
        ...     response=response,
        ...     session=session,
        ...     redis=redis,
        ...     plain_key="shrt_example",
        ...     required_scope="links:read",
        ... )  # doctest: +SKIP
    """
    api_key: ApiKey = await authenticate_api_key(session, plain_key)

    if required_scope not in api_key.scopes:
        raise ForbiddenError(f"Недостаточно прав: требуется scope {required_scope}")

    await enforce_rate_limit(
        redis,
        key=f"{RATE_LIMIT_API_KEY_PREFIX}{api_key.id}",
        limit=settings.api_key_rate_limit,
        window_seconds=settings.api_key_rate_window_seconds,
        response=response,
        request=request,
    )
    owner: User | None = await get_user_by_id(session, api_key.owner_id)

    if owner is None or not owner.is_active:
        raise UnauthorizedError("Владелец API-ключа не найден или деактивирован")

    request.state.auth_method = "api_key"
    request.state.created_via = "api_key"

    return owner


def require_auth(scope: ApiKeyScope) -> Callable[..., Awaitable[User]]:
    """
    Создаёт FastAPI-зависимость авторизации с проверкой scope для API-ключа.

    Args:
        scope: Требуемая область доступа API-ключа. Для JWT-запросов
            игнорируется (аккаунт имеет полный доступ к своим ресурсам).

    Returns:
        Callable[..., Awaitable[User]]: Зависимость, возвращающая владельца
        ресурсов (пользователя JWT или владельца API-ключа).

    Raises:
        UnauthorizedError: Если учётные данные отсутствуют или недействительны.
        TokenError: Если JWT некорректен или просрочен.
        ForbiddenError: Если у API-ключа нет требуемого scope.
        RateLimitExceededError: Если превышен лимит запросов по API-ключу.

    Notes:
        Поддерживает JWT access-токен (``Authorization: Bearer <jwt>``) и
        API-ключ (``X-API-Key: shrt_...`` или
        ``Authorization: Bearer shrt_...``). Для эндпоинтов, доступных только
        по JWT (управление API-ключами, ``/auth/me``), используется
        ``get_current_user``.

    Examples:
        >>> from fastapi import Depends
        >>> async def handler(
        ...     user: User = Depends(require_auth("links:read")),
        ... ) -> str:
        ...     return str(user.id)
    """

    async def dependency(
        request: Request,
        response: Response,
        session: AsyncSession = Depends(get_db),
        redis: Any = Depends(get_redis),
    ) -> User:
        """
        Разрешает пользователя по JWT или API-ключу для запроса.
        """
        plain_key: str | None = extract_api_key_from_request(request)

        if plain_key is not None:
            return await authorize_api_key_request(
                request=request,
                response=response,
                session=session,
                redis=redis,
                plain_key=plain_key,
                required_scope=scope,
            )

        credentials: HTTPAuthorizationCredentials | None = await bearer_scheme(request)
        user: User = await get_current_user(credentials=credentials, session=session)
        request.state.auth_method = "jwt"
        request.state.created_via = "web"

        return user

    return dependency


async def authorize_link_creation(
    request: Request,
    response: Response,
    redis: Any = Depends(get_redis),
    current_user: User = Depends(require_auth("links:write")),
) -> User:
    """
    Авторизует создание ссылки и применяет лимит к JWT-пользователю.

    Args:
        request: Входящий HTTP-запрос.
        response: Объект ответа для заголовков ``X-RateLimit-*``.
        redis: Асинхронный клиент Redis.
        current_user: Владелец ссылки из JWT или API-ключа.

    Returns:
        User: Авторизованный владелец создаваемой ссылки.

    Raises:
        UnauthorizedError: Если учётные данные отсутствуют или недействительны.
        ForbiddenError: Если у API-ключа нет scope ``links:write``.
        RateLimitExceededError: Если JWT-пользователь превысил лимит
            ``USER_CREATE_RATE_LIMIT`` за окно
            ``USER_CREATE_RATE_WINDOW_SECONDS``.

    Notes:
        Лимит считается по ключу ``rl:user:create:{user_id}`` только для JWT.
        API-ключи ограничиваются отдельным лимитом по ключу в
        ``authorize_api_key_request``.

    Examples:
        >>> from fastapi import Depends
        >>> async def handler(user: User = Depends(authorize_link_creation)) -> str:
        ...     return str(user.id)
    """

    if getattr(request.state, "auth_method", None) == "jwt":
        await enforce_rate_limit(
            redis,
            key=f"{RATE_LIMIT_USER_CREATE_KEY_PREFIX}{current_user.id}",
            limit=settings.user_create_rate_limit,
            window_seconds=settings.user_create_rate_window_seconds,
            response=response,
            request=request,
        )

    return current_user


async def authorize_api_key_creation(
    request: Request,
    response: Response,
    redis: Any = Depends(get_redis),
    current_user: User = Depends(get_current_user),
) -> User:
    """
    Авторизует создание API-ключа по JWT и применяет пользовательский лимит.

    Args:
        request: Входящий HTTP-запрос.
        response: Объект ответа для заголовков ``X-RateLimit-*``.
        redis: Асинхронный клиент Redis.
        current_user: Пользователь, определённый по access JWT.

    Returns:
        User: Пользователь, создающий API-ключ.

    Raises:
        UnauthorizedError: Если JWT отсутствует или недействителен.
        RateLimitExceededError: Если превышен лимит
            ``API_KEY_CREATE_RATE_LIMIT`` за окно
            ``API_KEY_CREATE_RATE_WINDOW_SECONDS``.

    Notes:
        Использует ключ Redis ``rl:apikey:create:{user_id}``. API-ключи не
        могут создавать новые ключи, поэтому зависимость принимает только JWT.

    Examples:
        >>> from fastapi import Depends
        >>> async def handler(user: User = Depends(authorize_api_key_creation)) -> str:
        ...     return str(user.id)
    """
    await enforce_rate_limit(
        redis,
        key=f"{RATE_LIMIT_API_KEY_CREATE_KEY_PREFIX}{current_user.id}",
        limit=settings.api_key_create_rate_limit,
        window_seconds=settings.api_key_create_rate_window_seconds,
        response=response,
        request=request,
    )

    return current_user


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
