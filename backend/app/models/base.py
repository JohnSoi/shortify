"""
Базовый класс ORM-моделей, миксины и единые правила именования ограничений.
"""

import uuid
from datetime import datetime
from typing import ClassVar

from sqlalchemy import DateTime, MetaData, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Единые правила именования ограничений и индексов для предсказуемых миграций Alembic
NAMING_CONVENTION: dict[str, str] = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """
    Базовый класс всех ORM-моделей Shortify.

    Notes:
        Метаданные используют ``NAMING_CONVENTION``, чтобы имена индексов и
        ограничений в миграциях Alembic были детерминированными.

    Examples:
        >>> class Example(Base):
        ...     __tablename__ = "examples"
        ...     id: Mapped[int] = mapped_column(primary_key=True)
    """

    metadata: ClassVar[MetaData] = MetaData(naming_convention=NAMING_CONVENTION)


class UUIDPrimaryKeyMixin:
    """
    Миксин первичного ключа типа ``UUID``.

    Notes:
        Значение по умолчанию генерируется на стороне Python через
        ``uuid.uuid4()``, поэтому миграции не создают серверный DEFAULT.

    Examples:
        >>> class Item(UUIDPrimaryKeyMixin, Base):
        ...     __tablename__ = "items"
        >>> isinstance(Item().id, uuid.UUID)
        True
    """

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )


class TimestampMixin:
    """
    Миксин временных меток создания и обновления записи.

    Notes:
        Оба поля хранятся в ``TIMESTAMPTZ`` (UTC). Значения по умолчанию
        задаются на стороне PostgreSQL через ``now()``, а ``updated_at``
        дополнительно обновляется ORM при изменении записи.

    Examples:
        >>> class Item(TimestampMixin, Base):
        ...     __tablename__ = "items"
        >>> Item.__table__.c.created_at.nullable
        False
    """

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
