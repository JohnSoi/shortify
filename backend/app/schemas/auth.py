"""
Схемы запросов и ответов аутентификации.
"""

from dataclasses import dataclass

from pydantic import BaseModel, Field, field_validator

from .consts import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH
from .user import UserResponse
from .utils import normalize_email


class RegisterRequest(BaseModel):
    """
    Схема запроса регистрации аккаунта.

    Attributes:
        email: Email пользователя (нормализуется в нижний регистр).
        password: Пароль длиной от 15 до 128 символов.
    """

    email: str = Field(max_length=255)
    password: str = Field(min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH)

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, value: str) -> str:
        """
        Нормализует и проверяет email.
        """
        return normalize_email(value)


class LoginRequest(BaseModel):
    """
    Схема запроса входа в аккаунт.

    Attributes:
        email: Email пользователя.
        password: Пароль в открытом виде.
    """

    email: str = Field(max_length=255)
    password: str = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, value: str) -> str:
        """
        Нормализует и проверяет email.
        """
        return normalize_email(value)


class TokenResponse(BaseModel):
    """
    Схема ответа с новым access-токеном.

    Attributes:
        access_token: JWT access-токен.
        token_type: Тип токена, всегда ``bearer``.
    """

    access_token: str
    token_type: str = "bearer"


class AuthResponse(TokenResponse):
    """
    Схема ответа регистрации и входа.

    Attributes:
        access_token: JWT access-токен.
        token_type: Тип токена, всегда ``bearer``.
        user: Публичные данные пользователя.
    """

    user: UserResponse


@dataclass(frozen=True, slots=True)
class IssuedTokens:
    """
    Пара выпущенных JWT-токенов для установки сессии.

    Attributes:
        access_token: JWT access-токен.
        refresh_token: JWT refresh-токен для httpOnly cookie.

    Notes:
        Используется сервисом аутентификации и роутами для установки cookie.
    """

    access_token: str
    refresh_token: str
