"""
ORM-модель API-ключа пользователя.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, String, false, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.user import User


class ApiKey(UUIDPrimaryKeyMixin, Base):
    """
    ORM-модель API-ключа пользователя.

    Attributes:
        owner_id: Идентификатор владельца ключа.
        name: Человекочитаемое название ключа.
        prefix: Отображаемый префикс ключа (например, ``shrt_a1b2c3d4``).
        key_hash: SHA-256 хэш полного секретного ключа.
        scopes: Список разрешённых областей доступа.
        expires_at: Дата и время истечения ключа (UTC) или ``None``.
        last_used_at: Время последнего использования ключа (UTC).
        is_revoked: Признак отзыва ключа.
        owner: Связанный пользователь-владелец.

    Notes:
        Полный секретный ключ в БД не хранится: только SHA-256 хэш в
        ``key_hash`` и укороченный ``prefix`` для отображения в интерфейсе.

    Examples:
        >>> key = ApiKey(
        ...     owner_id=uuid.uuid4(),
        ...     name="MCP",
        ...     prefix="shrt_a1b2c3d4",
        ...     key_hash="a" * 64,
        ...     scopes=["links:read"],
        ... )
        >>> key.is_revoked
        False
    """

    __tablename__ = "api_keys"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    prefix: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    key_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    scopes: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
    )
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    last_used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    is_revoked: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    owner: Mapped[User] = relationship("User", back_populates="api_keys")
