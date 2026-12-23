"""
Пакет схем данных Shortify.

Реэкспортирует схемы, используемые за пределами пакета ``app.schemas``.
"""

from .analytics import (
    AnalyticsResponse,
    CityCount,
    CountryCount,
    NamedCount,
    TimeseriesPoint,
)
from .auth import AuthResponse, IssuedTokens, LoginRequest, RegisterRequest, TokenResponse
from .link import (
    CreateLinkRequest,
    GuestLinkCreateRequest,
    GuestLinkResponse,
    LinkListResponse,
    LinkResponse,
    UpdateLinkRequest,
)
from .redirect import CachedLink, PasswordVerifyRequest, PasswordVerifyResponse
from .user import UserResponse

__all__ = [
    "AnalyticsResponse",
    "AuthResponse",
    "CachedLink",
    "CityCount",
    "CountryCount",
    "CreateLinkRequest",
    "GuestLinkCreateRequest",
    "GuestLinkResponse",
    "IssuedTokens",
    "LinkListResponse",
    "LinkResponse",
    "LoginRequest",
    "NamedCount",
    "PasswordVerifyRequest",
    "PasswordVerifyResponse",
    "RegisterRequest",
    "TimeseriesPoint",
    "TokenResponse",
    "UpdateLinkRequest",
    "UserResponse",
]
