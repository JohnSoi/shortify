"""
ORM-модель короткой ссылки.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    desc,
    false,
    func,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.click_event import ClickEvent
    from app.models.user import User


class Link(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """
    ORM-модель короткой ссылки.

    Attributes:
        owner_id: Идентификатор владельца; ``None`` для гостевых ссылок.
        short_code: Короткий код или пользовательский алиас (регистр сохраняется).
        original_url: Валидированный исходный URL.
        is_custom_alias: Признак пользовательского алиаса.
        title: Необязательный заголовок или заметка владельца.
        password_hash: Хэш пароля Argon2id, если ссылка защищена паролем.
        expires_at: Дата и время истечения ссылки (UTC) или ``None``.
        is_active: Флаг активности ссылки.
        clicks_count: Денормализованный счётчик кликов.
        created_via: Источник создания: ``guest``, ``web``, ``api_key`` или ``mcp``.
        creator_ip_hash: Солёный SHA-256 хэш IP создателя для аудита.
        owner: Связанный пользователь-владелец.
        click_events: События кликов по ссылке.

    Notes:
        Уникальность ``short_code`` проверяется без учёта регистра через
        функциональный уникальный индекс ``ix_links_short_code_lower``.
        Дополнительно действует обычное ограничение уникальности
        ``uq_links_short_code``.

    Examples:
        >>> link = Link(
        ...     short_code="promo",
        ...     original_url="https://example.com",
        ...     created_via="web",
        ... )
        >>> link.is_active
        True
    """

    __tablename__ = "links"
    __table_args__ = (
        CheckConstraint(
            "created_via IN ('guest', 'web', 'api_key', 'mcp')",
            name="created_via_valid",
        ),
    )

    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    short_code: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        unique=True,
    )
    original_url: Mapped[str] = mapped_column(Text, nullable=False)
    is_custom_alias: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=true(),
    )
    clicks_count: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    created_via: Mapped[str] = mapped_column(String(16), nullable=False)
    creator_ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)

    owner: Mapped[User | None] = relationship("User", back_populates="links")
    click_events: Mapped[list[ClickEvent]] = relationship(
        "ClickEvent",
        back_populates="link",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


Index(
    "ix_links_short_code_lower",
    func.lower(Link.short_code),
    unique=True,
)
Index(
    "ix_links_owner_created",
    Link.owner_id,
    # Ограничение стабов SQLAlchemy: Index не принимает UnaryExpression в аннотации
    desc(Link.created_at),  # type: ignore[arg-type]
)
