from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Конфигурация приложения, читаемая из переменных окружения и .env."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "Shortify"
    environment: str = "development"
    base_url: str = "http://localhost:8080"
    cors_origins: str = "http://localhost:5173,http://localhost:8080"

    jwt_secret_key: str = "change-me-super-secret-jwt-key-min-32-chars-long"
    ip_hash_salt: str = "change-me-random-salt-for-ip-hashing"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

    database_url: str = "postgresql+asyncpg://shortify:shortify@db:5432/shortify"
    redis_url: str = "redis://redis:6379/0"

    default_code_length: int = 7
    guest_daily_limit: int = 5
    guest_link_ttl_days: int = 7

    geoip_db_path: str = "/data/GeoLite2-City.mmdb"

    @property
    def cors_origins_list(self) -> list[str]:
        """Список разрешённых origin'ов из строки через запятую."""
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
