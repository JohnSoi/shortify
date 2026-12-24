"""
Тесты production-валидации секретов конфигурации.
"""

import pytest
from pydantic import ValidationError

from app.core.config import Settings

VALID_JWT_SECRET: str = "prod-test-jwt-6f3a1c9e7b2d4f8a0c5e6d7b9a1f2c3d"
VALID_IP_SALT: str = "prod-test-salt-9c4e2a7f1b8d3e6a0f5c7b2d4e9a1c3f"
VALID_DATABASE_URL: str = "postgresql+asyncpg://shortify:prod-test-db-7f2a9c4e1b8d3e6a@db:5432/shortify"
VALID_GRAFANA_PASSWORD: str = "prod-test-grafana-1a2b3c4d5e6f"


def test_development_settings_allow_local_defaults() -> None:
    """
    В development-режиме локальные заглушки не блокируют запуск.
    """
    config = Settings(
        environment="development",
        jwt_secret_key="dev-jwt",
        ip_hash_salt="dev-salt",
        database_url="postgresql+asyncpg://shortify:shortify@db:5432/shortify",
        grafana_admin_password="change-me-strong-password",
    )

    assert config.is_production is False
    assert config.environment == "development"


def test_production_settings_accept_strong_secrets() -> None:
    """
    Production-конфигурация с уникальными секретами проходит валидацию.
    """
    config = Settings(
        environment="production",
        jwt_secret_key=VALID_JWT_SECRET,
        ip_hash_salt=VALID_IP_SALT,
        database_url=VALID_DATABASE_URL,
        grafana_admin_password=VALID_GRAFANA_PASSWORD,
    )

    assert config.is_production is True
    assert config.app_name == "Shortify"


def test_production_settings_accept_empty_optional_grafana_password() -> None:
    """
    Backend без стека мониторинга может не задавать пароль Grafana.
    """
    config = Settings(
        environment="production",
        jwt_secret_key=VALID_JWT_SECRET,
        ip_hash_salt=VALID_IP_SALT,
        database_url=VALID_DATABASE_URL,
        grafana_admin_password="",
    )

    assert config.grafana_admin_password == ""


def test_production_rejects_placeholder_jwt_secret() -> None:
    """
    Известный JWT-секрет из шаблона останавливает production-запуск.
    """
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            environment="production",
            jwt_secret_key="change-me-super-secret-jwt-key-min-32-chars-long",
            ip_hash_salt=VALID_IP_SALT,
            database_url=VALID_DATABASE_URL,
        )

    assert "JWT_SECRET_KEY" in str(exc_info.value)


def test_production_rejects_short_ip_salt() -> None:
    """
    Слишком короткая соль хэширования IP отклоняется в production.
    """
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            environment="production",
            jwt_secret_key=VALID_JWT_SECRET,
            ip_hash_salt="too-short",
            database_url=VALID_DATABASE_URL,
        )

    assert "IP_HASH_SALT" in str(exc_info.value)


def test_production_rejects_default_database_password() -> None:
    """
    Известный пароль PostgreSQL из compose-файла отклоняется в production.
    """
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            environment="production",
            jwt_secret_key=VALID_JWT_SECRET,
            ip_hash_salt=VALID_IP_SALT,
            database_url="postgresql+asyncpg://shortify:shortify@db:5432/shortify",
        )

    assert "DATABASE_URL" in str(exc_info.value)


def test_production_rejects_database_url_without_password() -> None:
    """
    DSN PostgreSQL без пароля отклоняется в production.
    """
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            environment="production",
            jwt_secret_key=VALID_JWT_SECRET,
            ip_hash_salt=VALID_IP_SALT,
            database_url="postgresql+asyncpg://shortify@db:5432/shortify",
        )

    assert "DATABASE_URL" in str(exc_info.value)


def test_production_rejects_placeholder_grafana_password() -> None:
    """
    Заданный шаблонный пароль Grafana останавливает production-запуск.
    """
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            environment="production",
            jwt_secret_key=VALID_JWT_SECRET,
            ip_hash_salt=VALID_IP_SALT,
            database_url=VALID_DATABASE_URL,
            grafana_admin_password="change-me-strong-password",
        )

    assert "GRAFANA_ADMIN_PASSWORD" in str(exc_info.value)
