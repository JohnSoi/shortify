"""
Криптографические примитивы: пароли, JWT, API-ключи и обезличенные хэши IP.
"""

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal, cast

import jwt
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from app.core.config import settings
from app.core.exceptions import ExpiredTokenError, TokenError

TokenType = Literal["access", "refresh"]

JWT_ALGORITHM = "HS256"

API_KEY_PREFIX = "shrt_"
API_KEY_RANDOM_PART_LENGTH = 32
API_KEY_DISPLAY_LENGTH = 12

_password_hasher = PasswordHash((Argon2Hasher(),))


@dataclass(frozen=True, slots=True)
class TokenPayload:
    """
    Разобранное и проверенное содержимое JWT-токена.

    Attributes:
        user_id: Идентификатор пользователя из claim ``sub``.
        token_type: Тип токена: ``access`` или ``refresh``.
        jti: Уникальный идентификатор токена (для refresh хранится в Redis).
        issued_at: Время выпуска токена (UTC).
        expires_at: Время истечения токена (UTC).

    Notes:
        Создаётся только функцией ``decode_token`` после проверки подписи,
        срока действия и обязательных claims.

    Examples:
        >>> payload = TokenPayload(
        ...     user_id=uuid.uuid4(),
        ...     token_type="access",
        ...     jti="abc",
        ...     issued_at=datetime.now(UTC),
        ...     expires_at=datetime.now(UTC),
        ... )
        >>> payload.token_type
        'access'
    """

    user_id: uuid.UUID
    token_type: TokenType
    jti: str
    issued_at: datetime
    expires_at: datetime


def hash_password(password: str) -> str:
    """
    Хэширует пароль алгоритмом Argon2id.

    Args:
        password: Пароль в открытом виде.

    Returns:
        str: Хэш в формате PHC, начинающийся с ``$argon2id$``.

    Notes:
        Использует параметры Argon2id по умолчанию из ``pwdlib``
        (memory_cost=65536 КиБ, time_cost=3, parallelism=4). Минимальная
        длина пароля проверяется на уровне схем и сервисов.

    Examples:
        >>> hashed = hash_password("strong-password")
        >>> hashed.startswith("$argon2id$")
        True
    """
    return _password_hasher.hash(password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """
    Проверяет пароль в открытом виде по сохранённому Argon2id-хэшу.

    Args:
        plain_password: Проверяемый пароль.
        password_hash: Ранее сохранённый хэш пароля.

    Returns:
        bool: ``True``, если пароль совпадает с хэшем, иначе ``False``.

    Notes:
        Повреждённый или неизвестный формат хэша не приводит к исключению —
        функция возвращает ``False``, чтобы не раскрывать детали проверки.

    Examples:
        >>> hashed = hash_password("secret-pass")
        >>> verify_password("secret-pass", hashed)
        True
        >>> verify_password("wrong-pass", hashed)
        False
    """
    try:
        return bool(_password_hasher.verify(plain_password, password_hash))
    except Exception:
        return False


def _create_token(
    subject: uuid.UUID | str,
    token_type: TokenType,
    expires_delta: timedelta | None,
    default_ttl: timedelta,
) -> str:
    """
    Создаёт подписанный JWT с обязательным набором claims.
    """
    now = datetime.now(UTC)
    expires_at = now + (expires_delta if expires_delta is not None else default_ttl)
    payload: dict[str, Any] = {
        "sub": str(subject),
        "type": token_type,
        "jti": uuid.uuid4().hex,
        "iat": now,
        "exp": expires_at,
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=JWT_ALGORITHM)


def create_access_token(
    subject: uuid.UUID | str,
    expires_delta: timedelta | None = None,
) -> str:
    """
    Создаёт JWT access-токен для пользователя.

    Args:
        subject: Идентификатор пользователя (UUID или его строковое представление).
        expires_delta: Необязательный переопределённый срок жизни токена.
            По умолчанию используется ``ACCESS_TOKEN_EXPIRE_MINUTES`` (15 минут).

    Returns:
        str: Подписанный JWT (HS256) с claims ``sub``, ``type=access``,
        ``jti``, ``iat`` и ``exp``.

    Notes:
        Токен передаётся клиенту в теле ответа и хранится только в памяти
        фронтенда. В Redis access-токены не сохраняются.

    Examples:
        >>> token = create_access_token(uuid.uuid4())
        >>> isinstance(token, str)
        True
    """
    return _create_token(
        subject,
        token_type="access",
        expires_delta=expires_delta,
        default_ttl=timedelta(minutes=settings.access_token_expire_minutes),
    )


def create_refresh_token(
    subject: uuid.UUID | str,
    expires_delta: timedelta | None = None,
) -> str:
    """
    Создаёт JWT refresh-токен для пользователя.

    Args:
        subject: Идентификатор пользователя (UUID или его строковое представление).
        expires_delta: Необязательный переопределённый срок жизни токена.
            По умолчанию используется ``REFRESH_TOKEN_EXPIRE_DAYS`` (7 дней).

    Returns:
        str: Подписанный JWT (HS256) с claims ``sub``, ``type=refresh``,
        ``jti``, ``iat`` и ``exp``.

    Notes:
        Значение ``jti`` из полезной нагрузки используется сервисом
        аутентификации как ключ ``refresh:{user_id}:{jti}`` в Redis.

    Examples:
        >>> token = create_refresh_token(uuid.uuid4())
        >>> payload = decode_token(token, expected_type="refresh")
        >>> payload.token_type
        'refresh'
    """
    return _create_token(
        subject,
        token_type="refresh",
        expires_delta=expires_delta,
        default_ttl=timedelta(days=settings.refresh_token_expire_days),
    )


def decode_token(token: str, expected_type: TokenType | None = None) -> TokenPayload:
    """
    Декодирует и проверяет JWT-токен.

    Args:
        token: Строка JWT-токена.
        expected_type: Ожидаемый тип токена (``access`` или ``refresh``).
            Если передан, несовпадение типа приводит к ``TokenError``.

    Returns:
        TokenPayload: Проверенные данные токена.

    Raises:
        ExpiredTokenError: Если срок действия токена истёк.
        TokenError: Если подпись или формат токена некорректны, отсутствуют
            обязательные claims, тип не совпал с ``expected_type`` или
            ``sub`` не является корректным UUID.

    Notes:
        Проверяются подпись HS256, срок действия и наличие claims
        ``sub``, ``type``, ``jti``, ``iat`` и ``exp``.

    Examples:
        >>> user_id = uuid.uuid4()
        >>> token = create_access_token(user_id)
        >>> decode_token(token, expected_type="access").user_id == user_id
        True
    """
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "type", "jti", "iat", "exp"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise ExpiredTokenError() from exc
    except jwt.InvalidTokenError as exc:
        raise TokenError() from exc

    raw_sub = claims.get("sub")
    raw_type = claims.get("type")
    raw_jti = claims.get("jti")
    raw_iat = claims.get("iat")
    raw_exp = claims.get("exp")

    if (
        not isinstance(raw_sub, str)
        or not isinstance(raw_type, str)
        or raw_type not in ("access", "refresh")
        or not isinstance(raw_jti, str)
        or not isinstance(raw_iat, (int, float))
        or not isinstance(raw_exp, (int, float))
    ):
        raise TokenError("Некорректное содержимое токена")

    if expected_type is not None and raw_type != expected_type:
        raise TokenError("Неверный тип токена")

    try:
        user_id = uuid.UUID(raw_sub)
    except ValueError as exc:
        raise TokenError("Некорректный идентификатор пользователя в токене") from exc

    return TokenPayload(
        user_id=user_id,
        token_type=cast(TokenType, raw_type),
        jti=raw_jti,
        issued_at=datetime.fromtimestamp(raw_iat, tz=UTC),
        expires_at=datetime.fromtimestamp(raw_exp, tz=UTC),
    )


def generate_api_key() -> str:
    """
    Генерирует новый секретный API-ключ.

    Returns:
        str: Ключ формата ``shrt_<32 символа>`` (всего 37 символов).

    Notes:
        Используется ``secrets.token_urlsafe(24)`` — 24 случайных байта
        дают ровно 32 URL-safe base64-символа (алфавит ``A-Za-z0-9_-``).

    Examples:
        >>> key = generate_api_key()
        >>> key.startswith("shrt_")
        True
        >>> len(key)
        37
    """
    return f"{API_KEY_PREFIX}{secrets.token_urlsafe(24)}"


def extract_api_key_prefix(api_key: str) -> str:
    """
    Возвращает отображаемый префикс API-ключа для хранения и UI.

    Args:
        api_key: Полный секретный API-ключ.

    Returns:
        str: Первые 12 символов ключа (``shrt_`` и 8 случайных символов).

    Notes:
        Префикс не является секретом и служит только для идентификации
        ключа в списке ключей пользователя.

    Examples:
        >>> extract_api_key_prefix("shrt_abcdefghijklmnopqrstuvwxyz012345")
        'shrt_abcdefgh'
    """
    return api_key[:API_KEY_DISPLAY_LENGTH]


def hash_api_key(api_key: str) -> str:
    """
    Вычисляет SHA-256 хэш API-ключа для хранения в базе данных.

    Args:
        api_key: Полный секретный API-ключ.

    Returns:
        str: 64-символьная шестнадцатеричная строка SHA-256.

    Notes:
        В БД сохраняется только этот хэш; открытый ключ показывается
        пользователю один раз при создании.

    Examples:
        >>> digest = hash_api_key("shrt_example")
        >>> len(digest)
        64
    """
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


def hash_ip_address(ip_address: str, *, salt: str | None = None) -> str:
    """
    Вычисляет солёный SHA-256 хэш IP-адреса.

    Args:
        ip_address: IP-адрес клиента.
        salt: Необязательная соль. По умолчанию используется ``IP_HASH_SALT``
            из настроек приложения.

    Returns:
        str: 64-символьная шестнадцатеричная строка SHA-256.

    Notes:
        Применяется для поля ``links.creator_ip_hash`` и других сценариев,
        где нужен аудит без сохранения сырого IP-адреса.

    Examples:
        >>> digest = hash_ip_address("203.0.113.10")
        >>> len(digest)
        64
        >>> "203.0.113.10" in digest
        False
    """
    effective_salt = salt if salt is not None else settings.ip_hash_salt
    raw = f"{effective_salt}:{ip_address}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def compute_visitor_hash(
    ip_address: str,
    user_agent: str,
    *,
    on_date: date | None = None,
) -> str:
    """
    Вычисляет суточный обезличенный хэш посетителя для аналитики.

    Args:
        ip_address: IP-адрес посетителя.
        user_agent: Строка ``User-Agent`` запроса.
        on_date: Дата (UTC), для которой формируется суточная соль.
            По умолчанию используется текущая дата UTC.

    Returns:
        str: 64-символьная шестнадцатеричная строка SHA-256.

    Notes:
        Суточная соль вычисляется из ``IP_HASH_SALT`` и даты, после чего
        хэшируется комбинация соли, IP и ``User-Agent``. Хэш меняется каждый
        день, что позволяет считать уникальных посетителей за сутки без
        хранения сырых IP-адресов в PostgreSQL.

    Examples:
        >>> digest = compute_visitor_hash("203.0.113.10", "Mozilla/5.0")
        >>> len(digest)
        64
        >>> digest == compute_visitor_hash("203.0.113.10", "Mozilla/5.0")
        True
    """
    day = on_date if on_date is not None else datetime.now(UTC).date()
    daily_salt = hashlib.sha256(
        f"{settings.ip_hash_salt}:{day.isoformat()}".encode()
    ).hexdigest()
    raw = f"{daily_salt}:{ip_address}:{user_agent}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
