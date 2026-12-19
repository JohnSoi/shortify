"""
Пакет ядра приложения Shortify.

Реэкспортирует только тот публичный API, который используется за пределами
пакета ``app.core``.
"""

from .config import settings
from .database import check_database, dispose_database
from .exceptions import (
    ExpiredTokenError,
    InvalidAliasError,
    InvalidURLError,
    ReservedAliasError,
    TokenError,
    register_exception_handlers,
)
from .redis import check_redis, close_redis
from .reserved import (
    ALIAS_MAX_LENGTH,
    MAX_URL_LENGTH,
    is_reserved_alias,
    validate_alias,
    validate_url,
)
from .security import (
    TokenPayload,
    compute_visitor_hash,
    create_access_token,
    create_refresh_token,
    decode_token,
    extract_api_key_prefix,
    generate_api_key,
    hash_api_key,
    hash_ip_address,
    hash_password,
    verify_password,
)

__all__ = [
    "ALIAS_MAX_LENGTH",
    "MAX_URL_LENGTH",
    "ExpiredTokenError",
    "InvalidAliasError",
    "InvalidURLError",
    "ReservedAliasError",
    "TokenError",
    "TokenPayload",
    "check_database",
    "check_redis",
    "close_redis",
    "compute_visitor_hash",
    "create_access_token",
    "create_refresh_token",
    "decode_token",
    "dispose_database",
    "extract_api_key_prefix",
    "generate_api_key",
    "hash_api_key",
    "hash_ip_address",
    "hash_password",
    "is_reserved_alias",
    "register_exception_handlers",
    "settings",
    "validate_alias",
    "validate_url",
    "verify_password",
]
