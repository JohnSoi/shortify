"""
Схемы данных ядра приложения Shortify.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from .types import TokenType


@dataclass(frozen=True, slots=True)
class TokenPayload:
    """
    Разобранное и проверенное содержимое JWT-токена.

    Attributes:
        user_id: Идентификатор пользователя из claim ``sub``.
        token_type: Тип токена: ``access`` или ``refresh``.
        jti: Уникальный идентификатор токена (для refresh хранится в Redis).
        family_id: Идентификатор семейства refresh-токенов из claim ``fam``.
        issued_at: Время выпуска токена (UTC).
        expires_at: Время истечения токена (UTC).

    Notes:
        Создаётся только функцией ``decode_token`` после проверки подписи,
        срока действия и обязательных claims.

    Examples:
        >>> from datetime import UTC, datetime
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
    family_id: str | None = None


@dataclass(frozen=True, slots=True)
class RateLimitResult:
    """
    Результат проверки лимита запросов в Redis.

    Attributes:
        allowed: Признак того, что запрос не превысил лимит.
        limit: Максимальное число запросов в окне.
        remaining: Оставшееся число запросов в текущем окне.
        reset_at: Unix-время сброса окна (UTC, секунды).
        retry_after: Число секунд до сброса окна.

    Notes:
        Создаётся функциями ``check_rate_limit`` и ``enforce_rate_limit``.
        Используется для формирования заголовков ``X-RateLimit-*`` и
        ``Retry-After``.

    Examples:
        >>> result = RateLimitResult(
        ...     allowed=True,
        ...     limit=10,
        ...     remaining=9,
        ...     reset_at=1766145600,
        ...     retry_after=60,
        ... )
        >>> result.allowed
        True
    """

    allowed: bool
    limit: int
    remaining: int
    reset_at: int
    retry_after: int
