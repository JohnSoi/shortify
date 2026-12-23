"""
Константы ядра приложения Shortify.
"""

import re

from fastapi import status

UTF8_ENCODING: str = "utf-8"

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

REFRESH_COOKIE_NAME: str = "refresh_token"
REFRESH_COOKIE_PATH: str = "/api/v1/auth"
REFRESH_TOKEN_KEY_PREFIX: str = "refresh:"

RATE_LIMIT_KEY_PREFIX: str = "rl:"
RATE_LIMIT_AUTH_KEY_PREFIX: str = f"{RATE_LIMIT_KEY_PREFIX}auth:"
RATE_LIMIT_GUEST_CREATE_KEY_PREFIX: str = f"{RATE_LIMIT_KEY_PREFIX}guest:create:"
RATE_LIMIT_PASSWORD_KEY_PREFIX: str = f"{RATE_LIMIT_KEY_PREFIX}pwd:"
RATE_LIMIT_REDIRECT_KEY_PREFIX: str = f"{RATE_LIMIT_KEY_PREFIX}redir:"
RATE_LIMIT_API_KEY_PREFIX: str = f"{RATE_LIMIT_KEY_PREFIX}apikey:"
RATE_LIMIT_LIMIT_HEADER: str = "X-RateLimit-Limit"
RATE_LIMIT_REMAINING_HEADER: str = "X-RateLimit-Remaining"
RATE_LIMIT_RESET_HEADER: str = "X-RateLimit-Reset"
RETRY_AFTER_HEADER: str = "Retry-After"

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
