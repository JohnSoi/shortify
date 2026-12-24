"""
Сервис аутентификации: регистрация, вход и управление refresh-сессиями.
"""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import (
    AUDIT_ACTOR_ANONYMOUS,
    AUDIT_ACTOR_USER,
    AUDIT_ENTITY_USER,
    AUDIT_EVENT_AUTH_LOGIN,
    AUDIT_EVENT_AUTH_LOGOUT,
    AUDIT_EVENT_AUTH_REGISTER,
    AUDIT_RESULT_FAILURE,
    AUDIT_RESULT_SUCCESS,
    REFRESH_FAMILY_KEY_PREFIX,
    REFRESH_TOKEN_KEY_PREFIX,
    SECONDS_PER_DAY,
    ConflictError,
    TokenError,
    UnauthorizedError,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_password_async,
    log_audit_event,
    settings,
    verify_password_async,
)
from app.models import User
from app.schemas import IssuedTokens

DUMMY_PASSWORD_HASH: str = hash_password("dummy-password-for-timing")


def _refresh_key(user_id: uuid.UUID, jti: str) -> str:
    """
    Формирует ключ Redis для активного refresh-токена.
    """
    return f"{REFRESH_TOKEN_KEY_PREFIX}{user_id}:{jti}"


def _refresh_family_key(user_id: uuid.UUID, family_id: str) -> str:
    """
    Формирует ключ Redis для семейства refresh-токенов.
    """
    return f"{REFRESH_FAMILY_KEY_PREFIX}{user_id}:{family_id}"


def _normalize_email(email: str) -> str:
    """
    Приводит email к нижнему регистру и удаляет окружающие пробелы.
    """
    return email.strip().lower()


async def register_user(session: AsyncSession, *, email: str, password: str) -> User:
    """
    Создаёт нового пользователя с хэшем пароля Argon2id.

    Args:
        session: Асинхронная сессия SQLAlchemy.
        email: Email пользователя (нормализуется в нижний регистр).
        password: Пароль в открытом виде.

    Returns:
        User: Созданная ORM-модель пользователя.

    Raises:
        ConflictError: Если пользователь с таким email уже существует.

    Notes:
        Проверка уникальности выполняется до вставки, а нарушение уникального
        индекса PostgreSQL дополнительно перехватывается на случай гонки.

    Examples:
        >>> user = await register_user(session, email="user@example.com", password="strongpass")
        >>> user.email
        'user@example.com'
    """
    normalized_email: str = _normalize_email(email)
    existing: User | None = await session.scalar(select(User).where(User.email == normalized_email))

    if existing is not None:
        raise ConflictError("Пользователь с таким email уже существует")

    password_hash: str = await hash_password_async(password)
    user: User = User(
        email=normalized_email,
        password_hash=password_hash,
    )
    session.add(user)

    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise ConflictError("Пользователь с таким email уже существует") from exc

    await session.refresh(user)
    log_audit_event(
        AUDIT_EVENT_AUTH_REGISTER,
        actor_type=AUDIT_ACTOR_USER,
        actor_id=user.id,
        entity_type=AUDIT_ENTITY_USER,
        entity_id=user.id,
        result=AUDIT_RESULT_SUCCESS,
    )

    return user


async def authenticate_user(session: AsyncSession, *, email: str, password: str) -> User:
    """
    Проверяет email и пароль пользователя.

    Args:
        session: Асинхронная сессия SQLAlchemy.
        email: Email пользователя.
        password: Пароль в открытом виде.

    Returns:
        User: Активный пользователь при успешной проверке.

    Raises:
        UnauthorizedError: Если пользователь не найден, пароль неверен или
            аккаунт деактивирован.

    Notes:
        Для несуществующего пользователя проверяется заранее подготовленный
        dummy-хэш Argon2id, чтобы время ответа было сопоставимо с проверкой
        реального пользователя. Неверные учётные данные и деактивированный
        аккаунт возвращают одинаковое публичное сообщение.

    Examples:
        >>> user = await authenticate_user(session, email="user@example.com", password="strongpass")
        >>> user.is_active
        True
    """
    normalized_email: str = _normalize_email(email)
    user: User | None = await session.scalar(select(User).where(User.email == normalized_email))
    password_hash: str = user.password_hash if user is not None else DUMMY_PASSWORD_HASH
    password_valid: bool = await verify_password_async(password, password_hash)

    if user is None or not password_valid:
        log_audit_event(
            AUDIT_EVENT_AUTH_LOGIN,
            actor_type=AUDIT_ACTOR_ANONYMOUS,
            entity_type=AUDIT_ENTITY_USER,
            result=AUDIT_RESULT_FAILURE,
            details={"reason": "invalid_credentials"},
        )
        raise UnauthorizedError("Неверный email или пароль")

    if not user.is_active:
        log_audit_event(
            AUDIT_EVENT_AUTH_LOGIN,
            actor_type=AUDIT_ACTOR_USER,
            actor_id=user.id,
            entity_type=AUDIT_ENTITY_USER,
            entity_id=user.id,
            result=AUDIT_RESULT_FAILURE,
            details={"reason": "inactive_account"},
        )
        raise UnauthorizedError("Неверный email или пароль")

    log_audit_event(
        AUDIT_EVENT_AUTH_LOGIN,
        actor_type=AUDIT_ACTOR_USER,
        actor_id=user.id,
        entity_type=AUDIT_ENTITY_USER,
        entity_id=user.id,
        result=AUDIT_RESULT_SUCCESS,
    )

    return user


async def issue_tokens(
    user_id: uuid.UUID,
    redis: Any,
    *,
    family_id: str | None = None,
) -> IssuedTokens:
    """
    Выпускает пару access/refresh токенов и сохраняет refresh-сессию в Redis.

    Args:
        user_id: Идентификатор пользователя.
        redis: Асинхронный клиент Redis.
        family_id: Необязательный идентификатор семейства refresh-токенов.
            Если не задан, создаётся новое семейство.

    Returns:
        IssuedTokens: Пара JWT-токенов для ответа и refresh cookie.

    Notes:
        В Redis сохраняются ключ активного токена ``refresh:{user_id}:{jti}``
        со значением ``"1"`` и ключ семейства
        ``refresh:family:{user_id}:{fam}`` с текущим ``jti``. Оба ключа
        получают TTL, равный времени жизни refresh-токена
        (``REFRESH_TOKEN_EXPIRE_DAYS``).

    Examples:
        >>> tokens = await issue_tokens(user.id, redis)
        >>> tokens.access_token
        'eyJ...'
    """
    access_token: str = create_access_token(user_id)
    resolved_family_id: str = family_id if family_id is not None else uuid.uuid4().hex
    refresh_token: str = create_refresh_token(user_id, family_id=resolved_family_id)
    payload = decode_token(refresh_token, expected_type="refresh")
    ttl_seconds: int = settings.refresh_token_expire_days * SECONDS_PER_DAY
    await redis.set(_refresh_key(user_id, payload.jti), "1", ex=ttl_seconds)
    await redis.set(_refresh_family_key(user_id, resolved_family_id), payload.jti, ex=ttl_seconds)

    tokens: IssuedTokens = IssuedTokens(
        access_token=access_token,
        refresh_token=refresh_token,
    )

    return tokens


async def rotate_refresh_token(
    session: AsyncSession,
    redis: Any,
    refresh_token: str,
) -> IssuedTokens:
    """
    Выполняет ротацию refresh-токена с одноразовым использованием ``jti``.

    Args:
        session: Асинхронная сессия SQLAlchemy.
        redis: Асинхронный клиент Redis.
        refresh_token: Текущий refresh JWT из cookie.

    Returns:
        IssuedTokens: Новая пара access/refresh токенов.

    Raises:
        TokenError: Если токен некорректен, не является refresh, отсутствует
            в Redis или уже был использован.
        UnauthorizedError: Если пользователь не найден или деактивирован.

    Notes:
        Старый ключ ``refresh:{user_id}:{jti}`` удаляется из Redis до выпуска
        новой пары. Ключ семейства хранит текущий ``jti``; повторное
        использование уже ротированного токена при ещё существующем семействе
        считается reuse-атакой и отзывает весь семейный сеанс.

    Examples:
        >>> new_tokens = await rotate_refresh_token(session, redis, old_refresh_token)
        >>> new_tokens.refresh_token != old_refresh_token
        True
    """
    payload = decode_token(refresh_token, expected_type="refresh")
    family_id: str = payload.family_id if payload.family_id is not None else payload.jti
    old_key: str = _refresh_key(payload.user_id, payload.jti)
    family_key: str = _refresh_family_key(payload.user_id, family_id)
    deleted: int = int(await redis.delete(old_key))

    if deleted == 0:
        current_jti: Any = await redis.get(family_key)

        if current_jti is not None:
            await redis.delete(family_key)
            await redis.delete(_refresh_key(payload.user_id, str(current_jti)))

        raise TokenError("Сессия недействительна или уже завершена")

    user: User | None = await get_user_by_id(session, payload.user_id)

    if user is None or not user.is_active:
        await redis.delete(family_key)
        raise UnauthorizedError("Пользователь не найден или деактивирован")

    return await issue_tokens(payload.user_id, redis, family_id=family_id)


async def revoke_refresh_token(redis: Any, refresh_token: str) -> None:
    """
    Отзывает refresh-токен и всё его семейство в Redis.

    Args:
        redis: Асинхронный клиент Redis.
        refresh_token: Refresh JWT из cookie.

    Returns:
        None: Функция ничего не возвращает.

    Notes:
        Операция идемпотентна: отсутствующий, повреждённый или просроченный
        токен не приводит к ошибке. Удаляются активный ключ и ключ семейства,
        поэтому logout завершает все токены данной сессии, но не другие входы
        пользователя.

    Examples:
        >>> await revoke_refresh_token(redis, refresh_token)
    """

    try:
        payload = decode_token(refresh_token, expected_type="refresh")
    except TokenError:
        return

    family_id: str = payload.family_id if payload.family_id is not None else payload.jti
    await redis.delete(_refresh_key(payload.user_id, payload.jti))
    await redis.delete(_refresh_family_key(payload.user_id, family_id))
    log_audit_event(
        AUDIT_EVENT_AUTH_LOGOUT,
        actor_type=AUDIT_ACTOR_USER,
        actor_id=payload.user_id,
        entity_type=AUDIT_ENTITY_USER,
        entity_id=payload.user_id,
        result=AUDIT_RESULT_SUCCESS,
    )


async def get_user_by_id(session: AsyncSession, user_id: uuid.UUID) -> User | None:
    """
    Возвращает пользователя по идентификатору.

    Args:
        session: Асинхронная сессия SQLAlchemy.
        user_id: Идентификатор пользователя (UUID).

    Returns:
        User | None: Найденный пользователь или ``None``.

    Notes:
        Используется зависимостью ``get_current_user`` после проверки
        access-токена.

    Examples:
        >>> user = await get_user_by_id(session, user_id)
        >>> user is not None
        True
    """
    user: User | None = await session.get(User, user_id)

    return user
