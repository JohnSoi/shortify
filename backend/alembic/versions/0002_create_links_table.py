"""
Создание таблицы links.

Revision ID: 0002_create_links_table
Revises: 0001_create_users_table
Create Date: 2026-12-19
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0002_create_links_table"
down_revision: str | None = "0001_create_users_table"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """
    Создаёт таблицу коротких ссылок и все её индексы и ограничения.
    """
    op.create_table(
        "links",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("short_code", sa.String(length=32), nullable=False),
        sa.Column("original_url", sa.Text(), nullable=False),
        sa.Column(
            "is_custom_alias",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=255), nullable=True),
        sa.Column("password_hash", sa.String(length=255), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.true(),
            nullable=False,
        ),
        sa.Column(
            "clicks_count",
            sa.BigInteger(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("created_via", sa.String(length=16), nullable=False),
        sa.Column("creator_ip_hash", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "created_via IN ('guest', 'web', 'api_key', 'mcp')",
            name="created_via_valid",
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"],
            ["users.id"],
            name="fk_links_owner_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_links"),
        sa.UniqueConstraint("short_code", name="uq_links_short_code"),
    )
    op.create_index("ix_links_owner_id", "links", ["owner_id"])
    op.create_index("ix_links_expires_at", "links", ["expires_at"])
    op.create_index(
        "ix_links_short_code_lower",
        "links",
        [sa.text("lower(short_code)")],
        unique=True,
    )
    op.create_index(
        "ix_links_owner_created",
        "links",
        ["owner_id", sa.text("created_at DESC")],
    )


def downgrade() -> None:
    """
    Удаляет индексы и таблицу links.
    """
    op.drop_index("ix_links_owner_created", table_name="links")
    op.drop_index("ix_links_short_code_lower", table_name="links")
    op.drop_index("ix_links_expires_at", table_name="links")
    op.drop_index("ix_links_owner_id", table_name="links")
    op.drop_table("links")
