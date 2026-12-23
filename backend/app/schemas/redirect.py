"""
Схемы данных редиректов и проверки пароля коротких ссылок.
"""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from .consts import PASSWORD_MAX_LENGTH


class CachedLink(BaseModel):
    """
    Данные короткой ссылки, хранимые в кэше Redis для редиректов.

    Attributes:
        id: Идентификатор ссылки.
        original_url: Исходный URL для перенаправления.
        expires_at: Срок действия ссылки (UTC) или ``None``.
        is_active: Флаг активности ссылки.
        has_password: Признак защиты ссылки паролем.
        owner_id: Идентификатор владельца или ``None`` для гостевой ссылки.

    Notes:
        Хэш пароля в кэш не попадает: для проверки пароля используется
        актуальная запись из PostgreSQL. Сериализуется в JSON для ключа
        ``link:{code_lower}``.
    """

    id: uuid.UUID
    original_url: str
    expires_at: datetime | None
    is_active: bool
    has_password: bool
    owner_id: uuid.UUID | None


class PasswordVerifyRequest(BaseModel):
    """
    Запрос проверки пароля защищённой короткой ссылки.

    Attributes:
        password: Пароль в открытом виде.
    """

    password: str = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)


class PasswordVerifyResponse(BaseModel):
    """
    Ответ успешной проверки пароля короткой ссылки.

    Attributes:
        original_url: Исходный URL, на который нужно перенаправить клиента.
    """

    original_url: str
