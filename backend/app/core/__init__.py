"""
Пакет ядра приложения Shortify.

Реэкспортирует только тот публичный API, который используется за пределами
пакета ``app.core``.
"""

from .config import settings
from .consts import (
    ALIAS_MAX_LENGTH,
    MAX_URL_LENGTH,
    RATE_LIMIT_API_KEY_PREFIX,
    RATE_LIMIT_AUTH_KEY_PREFIX,
    RATE_LIMIT_GUEST_CREATE_KEY_PREFIX,
    RATE_LIMIT_KEY_PREFIX,
    RATE_LIMIT_PASSWORD_KEY_PREFIX,
    RATE_LIMIT_REDIRECT_KEY_PREFIX,
    REFRESH_COOKIE_NAME,
    REFRESH_COOKIE_PATH,
    REFRESH_TOKEN_KEY_PREFIX,
    SECONDS_PER_DAY,
)
from .database import AsyncSessionLocal, check_database, dispose_database, get_db
from .exceptions import (
    AppError,
    ConflictError,
    ExpiredTokenError,
    ForbiddenError,
    GoneError,
    InvalidAliasError,
    InvalidQueryError,
    InvalidURLError,
    NotFoundError,
    RateLimitExceededError,
    ReservedAliasError,
    TokenError,
    UnauthorizedError,
)
from .rate_limit import (
    build_rate_limit_headers,
    check_rate_limit,
    enforce_rate_limit,
    get_client_ip,
    seconds_until_utc_midnight,
)
from .redis import check_redis, close_redis, get_redis, redis_client
from .reserved import is_reserved_alias, validate_alias, validate_url
from .schemas import RateLimitResult, TokenPayload
from .security import (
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
from .types import ApiKeyScope
from .utils import build_error_response, register_exception_handlers

__all__ = [
    "ALIAS_MAX_LENGTH",
    "MAX_URL_LENGTH",
    "RATE_LIMIT_API_KEY_PREFIX",
    "RATE_LIMIT_AUTH_KEY_PREFIX",
    "RATE_LIMIT_GUEST_CREATE_KEY_PREFIX",
    "RATE_LIMIT_KEY_PREFIX",
    "RATE_LIMIT_PASSWORD_KEY_PREFIX",
    "RATE_LIMIT_REDIRECT_KEY_PREFIX",
    "REFRESH_COOKIE_NAME",
    "REFRESH_COOKIE_PATH",
    "REFRESH_TOKEN_KEY_PREFIX",
    "SECONDS_PER_DAY",
    "AsyncSessionLocal",
    "ApiKeyScope",
    "AppError",
    "ConflictError",
    "ExpiredTokenError",
    "ForbiddenError",
    "GoneError",
    "InvalidAliasError",
    "InvalidQueryError",
    "InvalidURLError",
    "NotFoundError",
    "RateLimitExceededError",
    "RateLimitResult",
    "ReservedAliasError",
    "TokenError",
    "TokenPayload",
    "UnauthorizedError",
    "build_error_response",
    "build_rate_limit_headers",
    "check_database",
    "check_rate_limit",
    "check_redis",
    "close_redis",
    "compute_visitor_hash",
    "create_access_token",
    "create_refresh_token",
    "decode_token",
    "dispose_database",
    "enforce_rate_limit",
    "extract_api_key_prefix",
    "generate_api_key",
    "get_client_ip",
    "get_db",
    "get_redis",
    "hash_api_key",
    "hash_ip_address",
    "hash_password",
    "is_reserved_alias",
    "redis_client",
    "register_exception_handlers",
    "seconds_until_utc_midnight",
    "settings",
    "validate_alias",
    "validate_url",
    "verify_password",
]
