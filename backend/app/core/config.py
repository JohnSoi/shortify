"""
Конфигурация приложения на основе pydantic-settings.
"""

from functools import lru_cache
from typing import ClassVar

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from .consts import UTF8_ENCODING
from .utils import validate_production_settings


class Settings(BaseSettings):
    """
    Конфигурация приложения, читаемая из переменных окружения и `.env`.

    Notes:
        Переменные окружения имеют приоритет над файлами ``.env`` и
        ``../.env`` (пути указаны относительно рабочего каталога запуска).
        В production проверяются обязательные секреты; запуск с известными
        значениями-заглушками останавливается ошибкой валидации.
    """

    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding=UTF8_ENCODING,
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "Shortify"
    environment: str = "development"
    log_level: str = "INFO"
    base_url: str = "http://localhost:8080"
    cors_origins: str = "http://localhost:5173,http://localhost:8080"

    sentry_dsn: str = ""
    sentry_release: str = "shortify-backend@0.1.0"
    sentry_traces_sample_rate: float = 0.0
    grafana_admin_password: str = ""

    otel_enabled: bool = False
    otel_service_name: str = "shortify-backend"
    otel_exporter_otlp_endpoint: str = "http://tempo:4318/v1/traces"
    otel_traces_sample_ratio: float = 1.0

    jwt_secret_key: str = "change-me-super-secret-jwt-key-min-32-chars-long"
    jwt_algorithm: str = "HS256"
    api_key_prefix: str = "shrt_"
    api_key_random_part_length: int = 32
    api_key_display_length: int = 12
    ip_hash_salt: str = "change-me-random-salt-for-ip-hashing"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

    database_url: str = "postgresql+asyncpg://shortify:shortify@db:5432/shortify"
    redis_url: str = "redis://redis:6379/0"

    default_code_length: int = 7
    guest_daily_limit: int = 5
    guest_link_ttl_days: int = 7
    link_min_ttl_minutes: int = Field(default=60, ge=1)

    auth_rate_limit: int = 10
    auth_rate_window_seconds: int = 60
    user_create_rate_limit: int = 60
    user_create_rate_window_seconds: int = 60
    api_key_rate_limit: int = 120
    api_key_rate_window_seconds: int = 60
    api_key_create_rate_limit: int = 10
    api_key_create_rate_window_seconds: int = 60
    api_key_last_used_throttle_seconds: int = 60
    password_hash_max_workers: int = Field(default=4, ge=1)
    password_attempt_limit: int = 10
    password_attempt_window_seconds: int = 600
    redirect_rate_limit: int = 300
    redirect_rate_window_seconds: int = 60
    link_cache_ttl_seconds: int = 3600
    qr_cache_ttl_seconds: int = 3600

    geoip_db_path: str = "/data/GeoLite2-City.mmdb"

    @model_validator(mode="after")
    def _validate_production_secrets(self) -> "Settings":
        """
        Проверяет production-секреты и запрещает запуск с заглушками.
        """

        if self.environment.lower() == "production":
            validate_production_settings(
                jwt_secret_key=self.jwt_secret_key,
                ip_hash_salt=self.ip_hash_salt,
                database_url=self.database_url,
                grafana_admin_password=self.grafana_admin_password,
            )

        return self

    @property
    def cors_origins_list(self) -> list[str]:
        """
        Возвращает список разрешённых CORS-origin'ов.

        Returns:
            list[str]: Непустые origin'ы, полученные разбиением строки
            ``CORS_ORIGINS`` по запятой с удалением пробелов.

        Notes:
            Поле ``cors_origins`` хранится строкой, поскольку
            ``pydantic-settings`` пытается декодировать значения типа
            ``list[str]`` из переменных окружения как JSON и не принимает
            формат через запятую.

        Examples:
            >>> settings = Settings(cors_origins="http://a.test, http://b.test")
            >>> settings.cors_origins_list
            ['http://a.test', 'http://b.test']
        """
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def is_production(self) -> bool:
        """
        Определяет, запущено ли приложение в продакшен-режиме.

        Returns:
            bool: ``True``, если ``environment`` равно ``production``
            без учёта регистра.

        Notes:
            Используется для включения флага ``Secure`` у refresh-cookie
            и других прод-настроек.

        Examples:
            >>> Settings(environment="production").is_production
            True
            >>> Settings(environment="development").is_production
            False
        """
        return self.environment.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    """
    Возвращает кэшированный экземпляр настроек приложения.

    Returns:
        Settings: Единственный экземпляр конфигурации, созданный при первом
        вызове.

    Notes:
        Результат кэшируется декоратором ``lru_cache``: повторные вызовы
        не перечитывают ``.env`` и переменные окружения.

    Examples:
        >>> settings = get_settings()
        >>> settings.app_name
        'Shortify'
    """
    return Settings()


settings: Settings = get_settings()
