"""
Схемы данных API-ключей пользователя.
"""

import uuid
from datetime import datetime
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core import ApiKeyScope

from .consts import API_KEY_NAME_MAX_LENGTH
from .utils import normalize_datetime


class ApiKeyCreateRequest(BaseModel):
    """
    Запрос создания API-ключа.

    Attributes:
        name: Человекочитаемое название ключа (1–100 символов).
        scopes: Непустой список разрешённых областей доступа.
        expires_at: Необязательный срок действия ключа (UTC).
    """

    name: str = Field(min_length=1, max_length=API_KEY_NAME_MAX_LENGTH)
    scopes: list[ApiKeyScope] = Field(min_length=1)
    expires_at: datetime | None = None

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        """
        Удаляет окружающие пробелы и запрещает пустое имя.
        """
        stripped: str = value.strip()

        if not stripped:
            raise ValueError("Название ключа не может быть пустым")

        return stripped

    @field_validator("expires_at")
    @classmethod
    def _normalize_expires_at(cls, value: datetime | None) -> datetime | None:
        """
        Приводит срок действия ключа к UTC.
        """
        if value is None:
            return None

        return normalize_datetime(value)


class ApiKeyResponse(BaseModel):
    """
    Публичное представление метаданных API-ключа.

    Attributes:
        id: Идентификатор ключа.
        name: Название ключа.
        prefix: Отображаемый префикс ключа (например, ``shrt_a1b2c3d4``).
        scopes: Список разрешённых областей доступа.
        expires_at: Срок действия ключа (UTC) или ``None``.
        last_used_at: Время последнего использования (UTC) или ``None``.
        is_revoked: Признак отзыва ключа.
        created_at: Время создания ключа (UTC).

    Notes:
        Полный секретный ключ и его SHA-256 хэш в ответах никогда не
        возвращаются.
    """

    model_config: ClassVar[ConfigDict] = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    prefix: str
    scopes: list[str]
    expires_at: datetime | None
    last_used_at: datetime | None
    is_revoked: bool
    created_at: datetime


class ApiKeyCreateResponse(ApiKeyResponse):
    """
    Ответ создания API-ключа с одноразово показанным секретом.

    Attributes:
        plain_key: Полный секретный API-ключ (возвращается только один раз
            при создании).
    """

    plain_key: str
