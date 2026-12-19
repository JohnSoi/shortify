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
