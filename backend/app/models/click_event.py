"""
ORM-модель события клика по короткой ссылке.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CHAR,
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    String,
    desc,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.link import Link


class ClickEvent(Base):
    """
    ORM-модель события клика по короткой ссылке.

    Attributes:
        id: Автоинкрементный идентификатор события (IDENTITY).
        link_id: Идентификатор ссылки, по которой выполнен переход.
        clicked_at: Время клика (UTC).
        visitor_hash: Суточный хэш посетителя ``sha256(daily_salt + ip + ua)``.
        referer_domain: Доменное имя источника перехода или ``None``.
        browser: Название браузера.
        os: Название операционной системы.
        device_type: Тип устройства: ``desktop``, ``mobile``, ``tablet``,
            ``bot`` или ``other``.
        country_code: Код страны ISO 3166-1 alpha-2.
        country_name: Название страны.
        city: Название города.
        link: Связанная короткая ссылка.

    Notes:
        Сырой IP-адрес посетителя не хранится: для оценки уникальных кликов
        используется только ``visitor_hash``. При удалении ссылки события
        кликов удаляются каскадно на уровне БД.

    Examples:
        >>> event = ClickEvent(
        ...     link_id=uuid.uuid4(),
        ...     visitor_hash="b" * 64,
        ... )
        >>> event.device_type is None
        True
    """

    __tablename__ = "click_events"
    __table_args__ = (
        CheckConstraint(
            "device_type IS NULL OR "
            "device_type IN ('desktop', 'mobile', 'tablet', 'bot', 'other')",
            name="device_type_valid",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(),
        primary_key=True,
    )
    link_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("links.id", ondelete="CASCADE"),
        nullable=False,
    )
    clicked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    visitor_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    referer_domain: Mapped[str | None] = mapped_column(String(255), nullable=True)
    browser: Mapped[str | None] = mapped_column(String(64), nullable=True)
    os: Mapped[str | None] = mapped_column(String(64), nullable=True)
    device_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    country_code: Mapped[str | None] = mapped_column(CHAR(2), nullable=True)
    country_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)

    link: Mapped[Link] = relationship("Link", back_populates="click_events")


Index(
    "ix_click_events_link_clicked",
    ClickEvent.link_id,
    # Ограничение стабов SQLAlchemy: Index не принимает UnaryExpression в аннотации
    desc(ClickEvent.clicked_at),  # type: ignore[arg-type]
)
