"""
Тесты метаданных и структуры ORM-моделей.
"""

from typing import cast

from sqlalchemy import Index, Table

from app.models import ApiKey, Base, ClickEvent, Link, User


def test_metadata_contains_all_tables() -> None:
    """
    Метаданные содержат ровно четыре таблицы этапа 1.
    """
    tables: set[str] = set(Base.metadata.tables)

    assert tables == {"users", "links", "api_keys", "click_events"}


def test_users_table_columns_and_indexes() -> None:
    """
    Таблица users имеет уникальный индекс по email и флаги по умолчанию.
    """
    table: Table = cast(Table, User.__table__)
    indexes: dict[str, Index] = {
        str(index.name): index for index in table.indexes if index.name
    }

    assert table.c.email.nullable is False
    assert "ix_users_email" in indexes
    assert indexes["ix_users_email"].unique is True
    assert table.c.is_active.nullable is False
    assert table.c.is_admin.nullable is False


def test_links_table_indexes_and_constraints() -> None:
    """
    Таблица links содержит функциональный уникальный и составной индексы.
    """
    table: Table = cast(Table, Link.__table__)
    indexes: dict[str, Index] = {
        str(index.name): index for index in table.indexes if index.name
    }
    checks: set[str] = {
        str(constraint.name) for constraint in table.constraints if constraint.name
    }

    assert "ix_links_short_code_lower" in indexes
    assert indexes["ix_links_short_code_lower"].unique is True
    assert "ix_links_owner_created" in indexes
    assert "ix_links_owner_id" in indexes
    assert "ix_links_expires_at" in indexes
    assert "ck_links_created_via_valid" in checks
    assert table.c.owner_id.nullable is True


def test_api_keys_table_structure() -> None:
    """
    Таблица api_keys хранит хэш ключа уникальным и scopes в JSONB.
    """
    table: Table = cast(Table, ApiKey.__table__)
    indexes: dict[str, Index] = {
        str(index.name): index for index in table.indexes if index.name
    }
    unique_names: set[str] = {
        str(constraint.name)
        for constraint in table.constraints
        if constraint.name and str(constraint.name).startswith("uq_")
    }

    assert "ix_api_keys_owner_id" in indexes
    assert "ix_api_keys_prefix" in indexes
    assert "uq_api_keys_key_hash" in unique_names
    assert table.c.owner_id.nullable is False
    assert table.c.scopes.nullable is False


def test_click_events_table_structure() -> None:
    """
    Таблица click_events использует IDENTITY и составной индекс по времени.
    """
    table: Table = cast(Table, ClickEvent.__table__)
    indexes: dict[str, Index] = {
        str(index.name): index for index in table.indexes if index.name
    }
    checks: set[str] = {
        str(constraint.name) for constraint in table.constraints if constraint.name
    }

    assert table.c.id.identity is not None
    assert "ix_click_events_link_clicked" in indexes
    assert "ck_click_events_device_type_valid" in checks
    assert table.c.link_id.nullable is False
    assert table.c.visitor_hash.nullable is False
