"""
Схемы данных пользователя.
"""

import uuid
from datetime import datetime
from typing import ClassVar

from pydantic import BaseModel, ConfigDict


class UserResponse(BaseModel):
    """
    Публичное представление пользователя в ответах API.

    Attributes:
        id: Идентификатор пользователя.
        email: Email пользователя в нижнем регистре.
        is_active: Флаг активности аккаунта.
        created_at: Время создания аккаунта (UTC).

    Notes:
        Поле ``is_admin`` и хэш пароля намеренно не раскрываются клиенту.
    """

    model_config: ClassVar[ConfigDict] = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    is_active: bool
    created_at: datetime
