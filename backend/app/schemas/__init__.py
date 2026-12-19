"""
Пакет схем данных Shortify.

Реэкспортирует схемы, используемые за пределами пакета ``app.schemas``.
"""

from .auth import AuthResponse, IssuedTokens, LoginRequest, RegisterRequest, TokenResponse
from .link import (
    CreateLinkRequest,
    GuestLinkCreateRequest,
    GuestLinkResponse,
    LinkListResponse,
    LinkResponse,
    UpdateLinkRequest,
)
from .user import UserResponse

__all__ = [
    "AuthResponse",
    "CreateLinkRequest",
    "GuestLinkCreateRequest",
    "GuestLinkResponse",
    "IssuedTokens",
    "LinkListResponse",
    "LinkResponse",
    "LoginRequest",
    "RegisterRequest",
    "TokenResponse",
    "UpdateLinkRequest",
    "UserResponse",
]
