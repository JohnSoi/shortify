"""
Роуты аутентификации: регистрация, вход, обновление и отзыв сессии.
"""

from typing import Any

from fastapi import APIRouter, Cookie, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import auth_rate_limit, get_current_user
from app.core import (
    REFRESH_COOKIE_NAME,
    RateLimitResult,
    UnauthorizedError,
    get_db,
    get_redis,
)
from app.models import User
from app.schemas import (
    AuthResponse,
    IssuedTokens,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from app.services import (
    authenticate_user,
    issue_tokens,
    register_user,
    revoke_refresh_token,
    rotate_refresh_token,
)

from .utils import clear_refresh_cookie, set_refresh_cookie

router: APIRouter = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Регистрация аккаунта",
)
async def register(
    payload: RegisterRequest,
    response: Response,
    session: AsyncSession = Depends(get_db),
    redis: Any = Depends(get_redis),
    _rate_limit: RateLimitResult = Depends(auth_rate_limit),
) -> AuthResponse:
    """
    Создаёт аккаунт, выпускает access-токен и устанавливает refresh cookie.

    Args:
        payload: Email и пароль нового пользователя.
        response: Объект ответа для установки refresh cookie.
        session: Асинхронная сессия SQLAlchemy.
        redis: Асинхронный клиент Redis.
        _rate_limit: Зависимость rate limit по IP (результат не используется).

    Returns:
        AuthResponse: Access-токен и публичные данные созданного пользователя.

    Raises:
        ConflictError: Если email уже зарегистрирован.
        RateLimitExceededError: Если превышен лимит попыток с IP.

    Notes:
        Refresh-токен сохраняется только в httpOnly cookie и в Redis
        (``refresh:{user_id}:{jti}``), в теле ответа он не возвращается.

    Examples:
        >>> response = await register(
        ...     RegisterRequest(email="user@example.com", password="strongpass"),
        ...     response,
        ... )
        >>> response.token_type
        'bearer'
    """
    user: User = await register_user(
        session,
        email=payload.email,
        password=payload.password,
    )
    tokens: IssuedTokens = await issue_tokens(user.id, redis)
    set_refresh_cookie(response, tokens.refresh_token)

    auth_response: AuthResponse = AuthResponse(
        access_token=tokens.access_token,
        user=UserResponse.model_validate(user),
    )

    return auth_response


@router.post(
    "/login",
    response_model=AuthResponse,
    summary="Вход в аккаунт",
)
async def login(
    payload: LoginRequest,
    response: Response,
    session: AsyncSession = Depends(get_db),
    redis: Any = Depends(get_redis),
    _rate_limit: RateLimitResult = Depends(auth_rate_limit),
) -> AuthResponse:
    """
    Проверяет учётные данные и выпускает новую пару токенов.

    Args:
        payload: Email и пароль пользователя.
        response: Объект ответа для установки refresh cookie.
        session: Асинхронная сессия SQLAlchemy.
        redis: Асинхронный клиент Redis.
        _rate_limit: Зависимость rate limit по IP.

    Returns:
        AuthResponse: Access-токен и публичные данные пользователя.

    Raises:
        UnauthorizedError: Если email или пароль неверны либо аккаунт
            деактивирован.
        RateLimitExceededError: Если превышен лимит попыток входа с IP.

    Notes:
        Refresh-токен передаётся в httpOnly cookie, access-токен — в JSON.

    Examples:
        >>> response = await login(
        ...     LoginRequest(email="user@example.com", password="strongpass"),
        ...     response,
        ... )
        >>> response.user.email
        'user@example.com'
    """
    user: User = await authenticate_user(
        session,
        email=payload.email,
        password=payload.password,
    )
    tokens: IssuedTokens = await issue_tokens(user.id, redis)
    set_refresh_cookie(response, tokens.refresh_token)

    auth_response: AuthResponse = AuthResponse(
        access_token=tokens.access_token,
        user=UserResponse.model_validate(user),
    )

    return auth_response


@router.post(
    "/refresh",
    response_model=TokenResponse,
    summary="Обновление access-токена",
)
async def refresh(
    response: Response,
    refresh_token: str | None = Cookie(default=None, alias=REFRESH_COOKIE_NAME),
    session: AsyncSession = Depends(get_db),
    redis: Any = Depends(get_redis),
) -> TokenResponse:
    """
    Ротирует refresh-токен из cookie и выпускает новый access-токен.

    Args:
        response: Объект ответа для обновления refresh cookie.
        refresh_token: Refresh JWT из httpOnly cookie.
        session: Асинхронная сессия SQLAlchemy.
        redis: Асинхронный клиент Redis.

    Returns:
        TokenResponse: Новый access-токен.

    Raises:
        UnauthorizedError: Если refresh cookie отсутствует или пользователь
            неактивен.
        TokenError: Если refresh-токен некорректен или уже использован.

    Notes:
        Старый ``jti`` удаляется из Redis, поэтому повторное использование
        прежнего refresh-токена возвращает ``401``.

    Examples:
        >>> response = await refresh(response, refresh_token, session, redis)
        >>> response.token_type
        'bearer'
    """

    if not refresh_token:
        raise UnauthorizedError("Refresh-токен отсутствует")

    tokens: IssuedTokens = await rotate_refresh_token(session, redis, refresh_token)
    set_refresh_cookie(response, tokens.refresh_token)

    token_response: TokenResponse = TokenResponse(access_token=tokens.access_token)

    return token_response


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Выход из аккаунта",
)
async def logout(
    response: Response,
    refresh_token: str | None = Cookie(default=None, alias=REFRESH_COOKIE_NAME),
    redis: Any = Depends(get_redis),
) -> None:
    """
    Отзывает refresh-токен в Redis и очищает refresh cookie.

    Args:
        response: Объект ответа для удаления cookie.
        refresh_token: Refresh JWT из httpOnly cookie (может отсутствовать).
        redis: Асинхронный клиент Redis.

    Returns:
        None: Ответ ``204 No Content`` без тела.

    Notes:
        Операция идемпотентна: без cookie или с уже отозванным токеном всё
        равно возвращает ``204`` и очищает cookie.

    Examples:
        >>> await logout(response, refresh_token, redis)
    """

    if refresh_token:
        await revoke_refresh_token(redis, refresh_token)

    clear_refresh_cookie(response)


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Текущий пользователь",
)
async def me(current_user: User = Depends(get_current_user)) -> UserResponse:
    """
    Возвращает данные текущего авторизованного пользователя.

    Args:
        current_user: Пользователь, определённый по access JWT.

    Returns:
        UserResponse: Публичные данные пользователя.

    Raises:
        UnauthorizedError: Если JWT отсутствует или пользователь неактивен.
        TokenError: Если JWT некорректен или просрочен.

    Notes:
        Требует заголовок ``Authorization: Bearer <access_token>``.

    Examples:
        >>> response = await me(current_user)
        >>> response.email
        'user@example.com'
    """
    user_response: UserResponse = UserResponse.model_validate(current_user)

    return user_response
