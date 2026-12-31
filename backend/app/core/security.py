"""
Криптографические примитивы: пароли, JWT, API-ключи и обезличенные хэши IP.
"""

import asyncio
import hashlib
import secrets
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from typing import Any, cast

import jwt
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from .config import settings
from .consts import UTF8_ENCODING
from .exceptions import ExpiredTokenError, TokenError
from .schemas import TokenPayload
from .types import TokenType

_password_hasher: PasswordHash = PasswordHash((Argon2Hasher(),))
_password_executor: ThreadPoolExecutor = ThreadPoolExecutor(
    max_workers=settings.password_hash_max_workers,
    thread_name_prefix="shortify-password",
)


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


async def hash_password_async(password: str) -> str:
    """
    Хэширует пароль Argon2id в ограниченном пуле потоков.

    Args:
        password: Пароль в открытом виде.

    Returns:
        str: Хэш пароля в формате PHC.

    Notes:
        Argon2id — CPU-bound операция, поэтому выполняется в отдельном
        ограниченном ``ThreadPoolExecutor`` и не блокирует event loop.

    Examples:
        >>> hashed = await hash_password_async("strong-password")
        >>> hashed.startswith("$argon2id$")
        True
    """
    loop: asyncio.AbstractEventLoop = asyncio.get_running_loop()
    hashed: str = await loop.run_in_executor(_password_executor, hash_password, password)

    return hashed


async def verify_password_async(plain_password: str, password_hash: str) -> bool:
    """
    Проверяет пароль Argon2id в ограниченном пуле потоков.

    Args:
        plain_password: Проверяемый пароль в открытом виде.
        password_hash: Ранее сохранённый хэш пароля.

    Returns:
        bool: ``True``, если пароль совпадает с хэшем, иначе ``False``.

    Notes:
        Операция проверки выполняется вне event loop, а повреждённый хэш
        безопасно превращается в ``False``.

    Examples:
        >>> hashed = await hash_password_async("strong-password")
        >>> await verify_password_async("strong-password", hashed)
        True
    """
    loop: asyncio.AbstractEventLoop = asyncio.get_running_loop()
    verified: bool = bool(
        await loop.run_in_executor(_password_executor, verify_password, plain_password, password_hash)
    )

    return verified


def _create_token(
    subject: uuid.UUID | str,
    token_type: TokenType,
    expires_delta: timedelta | None,
    default_ttl: timedelta,
    *,
    family_id: str | None = None,
) -> str:
    """
    Создаёт подписанный JWT с обязательным набором claims.
    """
    now: datetime = datetime.now(UTC)
    expires_at: datetime = now + (expires_delta if expires_delta is not None else default_ttl)
    payload: dict[str, Any] = {
        "sub": str(subject),
        "type": token_type,
        "jti": uuid.uuid4().hex,
        "iat": now,
        "exp": expires_at,
    }

    if family_id is not None:
        payload["fam"] = family_id

    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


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
    ttl: timedelta = timedelta(minutes=settings.access_token_expire_minutes)
    return _create_token(
        subject,
        token_type="access",
        expires_delta=expires_delta,
        default_ttl=ttl,
    )


def create_refresh_token(
    subject: uuid.UUID | str,
    expires_delta: timedelta | None = None,
    *,
    family_id: str | None = None,
) -> str:
    """
    Создаёт JWT refresh-токен для пользователя.

    Args:
        subject: Идентификатор пользователя (UUID или его строковое представление).
        expires_delta: Необязательный переопределённый срок жизни токена.
            По умолчанию используется ``REFRESH_TOKEN_EXPIRE_DAYS`` (7 дней).
        family_id: Необязательный идентификатор семейства refresh-токенов.
            Если не задан, создаётся новый уникальный идентификатор.

    Returns:
        str: Подписанный JWT (HS256) с claims ``sub``, ``type=refresh``,
        ``jti``, ``fam``, ``iat`` и ``exp``.

    Notes:
        Значение ``jti`` из полезной нагрузки используется сервисом
        аутентификации как ключ ``refresh:{user_id}:{jti}`` в Redis, а
        ``fam`` — как идентификатор семейства ``refresh:family:{user_id}:{fam}``
        для обнаружения повторного использования refresh-токена.

    Examples:
        >>> token = create_refresh_token(uuid.uuid4())
        >>> payload = decode_token(token, expected_type="refresh")
        >>> payload.token_type
        'refresh'
    """
    ttl: timedelta = timedelta(days=settings.refresh_token_expire_days)
    resolved_family_id: str = family_id if family_id is not None else uuid.uuid4().hex

    return _create_token(
        subject,
        token_type="refresh",
        expires_delta=expires_delta,
        default_ttl=ttl,
        family_id=resolved_family_id,
    )


def extract_token_claims(token: str) -> dict[str, Any]:
    """
    Декодирует JWT и возвращает проверенные по подписи claims.

    Args:
        token: Строка JWT-токена.

    Returns:
        dict[str, Any]: Набор claims из токена.

    Raises:
        ExpiredTokenError: Если срок действия токена истёк.
        TokenError: Если подпись или формат токена некорректны либо
            отсутствуют обязательные claims.

    Notes:
        Проверяет подпись HS256, срок действия и наличие claims
        ``sub``, ``type``, ``jti``, ``iat`` и ``exp``.

    Examples:
        >>> claims = extract_token_claims(create_access_token(uuid.uuid4()))
        >>> claims["type"]
        'access'
    """
    try:
        claims: dict[str, Any] = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "type", "jti", "iat", "exp"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise ExpiredTokenError() from exc
    except jwt.InvalidTokenError as exc:
        raise TokenError() from exc

    return claims


def require_string_claim(claims: dict[str, Any], name: str) -> str:
    """
    Извлекает обязательный строковый claim из набора JWT.

    Args:
        claims: Декодированные claims токена.
        name: Имя claim.

    Returns:
        str: Строковое значение claim.

    Raises:
        TokenError: Если claim отсутствует или не является строкой.

    Notes:
        Пустые строки для ``jti`` и ``sub`` дополнительно отсекаются
        последующими парсерами.

    Examples:
        >>> require_string_claim({"jti": "abc"}, "jti")
        'abc'
    """
    value: object = claims.get(name)

    if not isinstance(value, str):
        raise TokenError("Некорректное содержимое токена")

    return value


def require_numeric_claim(claims: dict[str, Any], name: str) -> float:
    """
    Извлекает обязательный числовой claim (Unix-время) из набора JWT.

    Args:
        claims: Декодированные claims токена.
        name: Имя claim.

    Returns:
        float: Числовое значение claim.

    Raises:
        TokenError: Если claim отсутствует или не является числом.

    Notes:
        Принимает как целые, так и вещественные значения.

    Examples:
        >>> require_numeric_claim({"iat": 1766145600}, "iat")
        1766145600.0
    """
    value: object = claims.get(name)

    if not isinstance(value, (int, float)):
        raise TokenError("Некорректное содержимое токена")

    return float(value)


def parse_token_type(raw_type: str) -> TokenType:
    """
    Проверяет допустимость типа JWT-токена.

    Args:
        raw_type: Значение claim ``type``.

    Returns:
        TokenType: ``access`` или ``refresh``.

    Raises:
        TokenError: Если тип токена не поддерживается.

    Notes:
        Использует ``cast`` к литеральному типу ``TokenType`` после проверки.

    Examples:
        >>> parse_token_type("access")
        'access'
    """
    if raw_type not in ("access", "refresh"):
        raise TokenError("Некорректное содержимое токена")

    return cast(TokenType, raw_type)


def parse_user_id(raw_sub: str) -> uuid.UUID:
    """
    Преобразует claim ``sub`` в UUID пользователя.

    Args:
        raw_sub: Строковое значение claim ``sub``.

    Returns:
        uuid.UUID: Идентификатор пользователя.

    Raises:
        TokenError: Если строка не является корректным UUID.

    Examples:
        >>> user_id = uuid.uuid4()
        >>> parse_user_id(str(user_id)) == user_id
        True
    """
    try:
        user_id: uuid.UUID = uuid.UUID(raw_sub)
    except ValueError as exc:
        raise TokenError("Некорректный идентификатор пользователя в токене") from exc

    return user_id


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
        Делегирует проверку подписи ``extract_token_claims``, разбор claims —
        ``require_string_claim``, ``require_numeric_claim``,
        ``parse_token_type`` и ``parse_user_id``. Для refresh-токена читает
        необязательный claim ``fam``; старые refresh-токены без него
        обрабатываются как отдельное семейство по ``jti``.

    Examples:
        >>> user_id = uuid.uuid4()
        >>> token = create_access_token(user_id)
        >>> decode_token(token, expected_type="access").user_id == user_id
        True
    """
    claims: dict[str, Any] = extract_token_claims(token)
    raw_sub: str = require_string_claim(claims, "sub")
    token_type: TokenType = parse_token_type(require_string_claim(claims, "type"))
    jti: str = require_string_claim(claims, "jti")
    issued_at: datetime = datetime.fromtimestamp(require_numeric_claim(claims, "iat"), tz=UTC)
    expires_at: datetime = datetime.fromtimestamp(require_numeric_claim(claims, "exp"), tz=UTC)
    family_id: str | None = None

    if token_type == "refresh" and claims.get("fam") is not None:
        family_id = require_string_claim(claims, "fam")

        if not family_id:
            raise TokenError("Некорректное содержимое токена")

    if expected_type is not None and token_type != expected_type:
        raise TokenError("Неверный тип токена")

    user_id: uuid.UUID = parse_user_id(raw_sub)
    payload: TokenPayload = TokenPayload(
        user_id=user_id,
        token_type=token_type,
        jti=jti,
        family_id=family_id,
        issued_at=issued_at,
        expires_at=expires_at,
    )

    return payload


def generate_api_key() -> str:
    """
    Генерирует новый секретный API-ключ.

    Returns:
        str: Ключ формата ``shrt_<32 символа>`` (всего 37 символов).

    Notes:
        Длина случайной части и префикс задаются полями
        ``settings.api_key_prefix`` и ``settings.api_key_random_part_length``.
        Используется URL-safe алфавит ``A-Za-z0-9_-``.

    Examples:
        >>> key = generate_api_key()
        >>> key.startswith("shrt_")
        True
        >>> len(key)
        37
    """
    length: int = settings.api_key_random_part_length
    random_part: str = secrets.token_urlsafe(length)[:length]
    return f"{settings.api_key_prefix}{random_part}"


def extract_api_key_prefix(api_key: str) -> str:
    """
    Возвращает отображаемый префикс API-ключа для хранения и UI.

    Args:
        api_key: Полный секретный API-ключ.

    Returns:
        str: Первые ``settings.api_key_display_length`` символов ключа
        (по умолчанию ``shrt_`` и 8 случайных символов).

    Notes:
        Префикс не является секретом и служит только для идентификации
        ключа в списке ключей пользователя.

    Examples:
        >>> extract_api_key_prefix("shrt_abcdefghijklmnopqrstuvwxyz012345")
        'shrt_abcdefgh'
    """
    prefix: str = api_key[: settings.api_key_display_length]
    return prefix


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
    digest: str = hashlib.sha256(api_key.encode(UTF8_ENCODING)).hexdigest()
    return digest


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
    effective_salt: str = salt if salt is not None else settings.ip_hash_salt
    raw: str = f"{effective_salt}:{ip_address}"
    digest: str = hashlib.sha256(raw.encode(UTF8_ENCODING)).hexdigest()
    return digest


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
    day: date = on_date if on_date is not None else datetime.now(UTC).date()
    daily_salt: str = hashlib.sha256(f"{settings.ip_hash_salt}:{day.isoformat()}".encode()).hexdigest()
    raw: str = f"{daily_salt}:{ip_address}:{user_agent}"
    digest: str = hashlib.sha256(raw.encode(UTF8_ENCODING)).hexdigest()
    return digest
