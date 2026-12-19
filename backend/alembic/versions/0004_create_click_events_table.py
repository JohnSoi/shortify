"""
Создание таблицы click_events.

Revision ID: 0004_create_click_events_table
Revises: 0003_create_api_keys_table
Create Date: 2026-12-19
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0004_create_click_events_table"
down_revision: str | None = "0003_create_api_keys_table"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """
    Создаёт таблицу событий кликов и составной индекс по ссылке и времени.
    """
    op.create_table(
        "click_events",
        sa.Column(
            "id",
            sa.BigInteger(),
            sa.Identity(always=False),
            nullable=False,
        ),
        sa.Column("link_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "clicked_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("visitor_hash", sa.String(length=64), nullable=False),
        sa.Column("referer_domain", sa.String(length=255), nullable=True),
        sa.Column("browser", sa.String(length=64), nullable=True),
        sa.Column("os", sa.String(length=64), nullable=True),
        sa.Column("device_type", sa.String(length=32), nullable=True),
        sa.Column("country_code", sa.CHAR(length=2), nullable=True),
        sa.Column("country_name", sa.String(length=100), nullable=True),
        sa.Column("city", sa.String(length=100), nullable=True),
        sa.CheckConstraint(
            "device_type IS NULL OR "
            "device_type IN ('desktop', 'mobile', 'tablet', 'bot', 'other')",
            name="device_type_valid",
        ),
        sa.ForeignKeyConstraint(
            ["link_id"],
            ["links.id"],
            name="fk_click_events_link_id_links",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_click_events"),
    )
    op.create_index(
        "ix_click_events_link_clicked",
        "click_events",
        ["link_id", sa.text("clicked_at DESC")],
    )


def downgrade() -> None:
    """
    Удаляет индекс и таблицу click_events.
    """
    op.drop_index("ix_click_events_link_clicked", table_name="click_events")
    op.drop_table("click_events")
