"""
ORM-модель пользователя Shortify.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, String, false, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.api_key import ApiKey
    from app.models.link import Link


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """
    ORM-модель зарегистрированного пользователя Shortify.

    Attributes:
        email: Email пользователя (уникальный, хранится в нижнем регистре).
        password_hash: Хэш пароля Argon2id.
        is_active: Флаг активности аккаунта.
        is_admin: Флаг администратора.
        links: Список коротких ссылок, принадлежащих пользователю.
        api_keys: Список API-ключей пользователя.

    Notes:
        Приведение ``email`` к нижнему регистру выполняет сервисный слой
        перед сохранением. Удаление пользователя каскадно удаляет его ссылки
        и API-ключи на уровне внешних ключей PostgreSQL.

    Examples:
        >>> user = User(email="user@example.com", password_hash="hash")
        >>> user.is_active
        True
    """

    __tablename__ = "users"

    email: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        unique=True,
        index=True,
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=true(),
    )
    is_admin: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )

    links: Mapped[list[Link]] = relationship(
        "Link",
        back_populates="owner",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    api_keys: Mapped[list[ApiKey]] = relationship(
        "ApiKey",
        back_populates="owner",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
