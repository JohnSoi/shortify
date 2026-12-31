"""
Константы ядра приложения Shortify.
"""

import re

from fastapi import status

UTF8_ENCODING: str = "utf-8"
API_V1_PATH_PREFIX: str = "/api/v1"

MAX_URL_LENGTH: int = 2048
ALIAS_MIN_LENGTH: int = 3
ALIAS_MAX_LENGTH: int = 32
ALIAS_PATTERN: re.Pattern[str] = re.compile(r"^[a-zA-Z0-9_-]{3,32}$")
ALLOWED_URL_SCHEMES: frozenset[str] = frozenset({"http", "https"})

# Зарезервированные пути (в нижнем регистре) — их нельзя занимать под алиасы
RESERVED_ALIASES: frozenset[str] = frozenset(
    {
        "api",
        "mcp",
        "docs",
        "redoc",
        "openapi.json",
        "health",
        "ready",
        "login",
        "register",
        "logout",
        "dashboard",
        "links",
        "keys",
        "settings",
        "analytics",
        "p",
        "expired",
        "404",
        "assets",
        "static",
        "favicon.ico",
        "robots.txt",
        "sitemap.xml",
        "admin",
        "metrics",
    }
)

INTERNAL_ERROR_CODE: str = "internal_error"
INTERNAL_ERROR_MESSAGE: str = "Внутренняя ошибка сервера"
VALIDATION_ERROR_CODE: str = "validation_error"
VALIDATION_ERROR_MESSAGE: str = "Ошибка валидации запроса"
DEFAULT_HTTP_ERROR: tuple[str, str] = ("http_error", "Ошибка запроса")

HTTP_ERROR_DEFAULTS: dict[int, tuple[str, str]] = {
    status.HTTP_400_BAD_REQUEST: ("bad_request", "Некорректный запрос"),
    status.HTTP_401_UNAUTHORIZED: ("unauthorized", "Требуется авторизация"),
    status.HTTP_403_FORBIDDEN: ("forbidden", "Доступ запрещён"),
    status.HTTP_404_NOT_FOUND: ("not_found", "Ресурс не найден"),
    status.HTTP_405_METHOD_NOT_ALLOWED: ("method_not_allowed", "Метод не поддерживается"),
    status.HTTP_409_CONFLICT: ("conflict", "Конфликт данных"),
    status.HTTP_410_GONE: ("gone", "Ресурс больше недоступен"),
    status.HTTP_422_UNPROCESSABLE_CONTENT: ("validation_error", "Ошибка валидации запроса"),
    status.HTTP_429_TOO_MANY_REQUESTS: ("too_many_requests", "Слишком много запросов"),
}

DEFAULT_HTTP_DETAILS: set[str] = {"Not Found", "Method Not Allowed", "Bad Request", "Gone"}

SECONDS_PER_DAY: int = 86400

PRODUCTION_SECRET_MIN_LENGTH: int = 32
PRODUCTION_DATABASE_PASSWORD_MIN_LENGTH: int = 16
PRODUCTION_GRAFANA_PASSWORD_MIN_LENGTH: int = 16
PRODUCTION_SECRET_MIN_UNIQUE_CHARS: int = 8
SECRET_PLACEHOLDER_MARKERS: tuple[str, ...] = (
    "change-me",
    "change_me",
    "changeme",
    "replace-me",
    "replace_me",
    "placeholder",
    "example",
)
KNOWN_INSECURE_SECRET_VALUES: frozenset[str] = frozenset(
    {
        "shortify",
        "admin",
        "password",
        "secret",
        "change-me-super-secret-jwt-key-min-32-chars-long",
        "change-me-random-salt-for-ip-hashing",
        "change-me-strong-password",
    }
)

REFRESH_COOKIE_NAME: str = "refresh_token"
REFRESH_COOKIE_PATH: str = "/api/v1/auth"
REFRESH_TOKEN_KEY_PREFIX: str = "refresh:"
REFRESH_FAMILY_KEY_PREFIX: str = "refresh:family:"

RATE_LIMIT_KEY_PREFIX: str = "rl:"
RATE_LIMIT_AUTH_KEY_PREFIX: str = f"{RATE_LIMIT_KEY_PREFIX}auth:"
RATE_LIMIT_GUEST_CREATE_KEY_PREFIX: str = f"{RATE_LIMIT_KEY_PREFIX}guest:create:"
RATE_LIMIT_USER_CREATE_KEY_PREFIX: str = f"{RATE_LIMIT_KEY_PREFIX}user:create:"
RATE_LIMIT_PASSWORD_KEY_PREFIX: str = f"{RATE_LIMIT_KEY_PREFIX}pwd:"
RATE_LIMIT_REDIRECT_KEY_PREFIX: str = f"{RATE_LIMIT_KEY_PREFIX}redir:"
RATE_LIMIT_API_KEY_PREFIX: str = f"{RATE_LIMIT_KEY_PREFIX}apikey:"
RATE_LIMIT_API_KEY_CREATE_KEY_PREFIX: str = f"{RATE_LIMIT_KEY_PREFIX}apikey:create:"
RATE_LIMIT_LIMIT_HEADER: str = "X-RateLimit-Limit"
RATE_LIMIT_REMAINING_HEADER: str = "X-RateLimit-Remaining"
RATE_LIMIT_RESET_HEADER: str = "X-RateLimit-Reset"
RETRY_AFTER_HEADER: str = "Retry-After"

REDIRECT_RESULT_OK: str = "ok"
REDIRECT_RESULT_PASSWORD: str = "password"
REDIRECT_RESULT_EXPIRED: str = "expired"
REDIRECT_RESULT_NOT_FOUND: str = "not_found"

RATE_LIMIT_SCOPE_OTHER: str = "other"
RATE_LIMIT_SCOPE_PREFIXES: tuple[tuple[str, str], ...] = (
    (RATE_LIMIT_API_KEY_CREATE_KEY_PREFIX, "api_key_create"),
    (RATE_LIMIT_API_KEY_PREFIX, "api_key"),
    (RATE_LIMIT_AUTH_KEY_PREFIX, "auth"),
    (RATE_LIMIT_GUEST_CREATE_KEY_PREFIX, "guest_create"),
    (RATE_LIMIT_USER_CREATE_KEY_PREFIX, "user_create"),
    (RATE_LIMIT_PASSWORD_KEY_PREFIX, "password_attempt"),
    (RATE_LIMIT_REDIRECT_KEY_PREFIX, "redirect"),
)

LOG_SERVICE_NAME: str = "shortify-backend"
ACCESS_LOGGER_NAME: str = "shortify.access"
REQUEST_ID_HEADER: str = "X-Request-ID"
REQUEST_ID_PATTERN: re.Pattern[str] = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
LOG_PATH_MAX_LENGTH: int = 256
LOG_REDACTED_VALUE: str = "[REDACTED]"
LOG_SENSITIVE_KEY_PARTS: tuple[str, ...] = (
    "password",
    "token",
    "authorization",
    "cookie",
    "secret",
    "api_key",
    "api-key",
    "apikey",
    "plain_key",
    "credential",
)
LOG_RESERVED_RECORD_ATTRS: frozenset[str] = frozenset(
    {
        "args",
        "asctime",
        "created",
        "exc_info",
        "exc_text",
        "filename",
        "funcName",
        "levelname",
        "levelno",
        "lineno",
        "message",
        "module",
        "msecs",
        "msg",
        "name",
        "pathname",
        "process",
        "processName",
        "relativeCreated",
        "stack_info",
        "taskName",
        "thread",
        "threadName",
    }
)
LOG_TOKEN_PATTERN: re.Pattern[str] = re.compile(r"shrt_[A-Za-z0-9_-]+")
LOG_BEARER_PATTERN: re.Pattern[str] = re.compile(r"Bearer\s+[A-Za-z0-9._~+/=-]+", re.IGNORECASE)

METRICS_ROUTE_PATH: str = "/metrics"
HTTP_DURATION_BUCKETS: tuple[float, ...] = (
    0.005,
    0.01,
    0.025,
    0.05,
    0.1,
    0.25,
    0.5,
    1.0,
    2.5,
    5.0,
    10.0,
)

CACHE_NAME_REDIRECT: str = "redirect"
CACHE_NAME_QR: str = "qr"
CACHE_RESULT_HIT: str = "hit"
CACHE_RESULT_MISS: str = "miss"

BACKGROUND_TASK_ANALYTICS_RECORD_CLICK: str = "analytics_record_click"

GEOIP_FALLBACK_MISSING_DB: str = "missing_db"
GEOIP_FALLBACK_OPEN_ERROR: str = "open_error"
GEOIP_FALLBACK_LOOKUP_ERROR: str = "lookup_error"

AUDIT_LOGGER_NAME: str = "shortify.audit"
AUDIT_ACTOR_USER: str = "user"
AUDIT_ACTOR_ANONYMOUS: str = "anonymous"
AUDIT_ACTOR_MCP: str = "mcp"
AUDIT_RESULT_SUCCESS: str = "success"
AUDIT_RESULT_FAILURE: str = "failure"
AUDIT_ENTITY_USER: str = "user"
AUDIT_ENTITY_LINK: str = "link"
AUDIT_ENTITY_API_KEY: str = "api_key"
AUDIT_ENTITY_MCP_TOOL: str = "mcp_tool"
AUDIT_EVENT_AUTH_REGISTER: str = "auth.register"
AUDIT_EVENT_AUTH_LOGIN: str = "auth.login"
AUDIT_EVENT_AUTH_LOGOUT: str = "auth.logout"
AUDIT_EVENT_LINK_CREATE: str = "link.create"
AUDIT_EVENT_LINK_UPDATE: str = "link.update"
AUDIT_EVENT_LINK_DELETE: str = "link.delete"
AUDIT_EVENT_API_KEY_CREATE: str = "api_key.create"
AUDIT_EVENT_API_KEY_REVOKE: str = "api_key.revoke"
AUDIT_EVENT_MCP_TOOL_CALL: str = "mcp.tool_call"

OTEL_EXCLUDED_URLS: str = "/health,/metrics"
SENTRY_SCRUBBED_REQUEST_FIELDS: tuple[str, ...] = ("data", "cookies")
SENTRY_SCRUBBED_HEADERS: tuple[str, ...] = ("authorization", "cookie", "set-cookie", "x-api-key")

RATE_LIMIT_LUA_SCRIPT: str = """
local current = redis.call("INCR", KEYS[1])
local ttl = redis.call("TTL", KEYS[1])
if current == 1 or ttl < 0 then
    redis.call("EXPIRE", KEYS[1], ARGV[1])
    ttl = tonumber(ARGV[1])
end
local now = redis.call("TIME")
return {current, ttl, tonumber(now[1]) + ttl}
"""
