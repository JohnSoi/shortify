"""
Схемы данных коротких ссылок.
"""

import uuid
from datetime import datetime
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core import MAX_URL_LENGTH

from .consts import LINK_PASSWORD_MIN_LENGTH, PASSWORD_MAX_LENGTH, TITLE_MAX_LENGTH
from .utils import normalize_datetime


class GuestLinkCreateRequest(BaseModel):
    """
    Строгий запрос гостевого создания короткой ссылки.

    Attributes:
        original_url: Исходный URL для сокращения.

    Notes:
        Принимает только поле ``original_url``: любые дополнительные поля
        (``custom_alias``, ``password``, ``expires_at`` и др.) отклоняются с
        ``422`` благодаря ``extra="forbid"``.
    """

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid")

    original_url: str = Field(min_length=1, max_length=MAX_URL_LENGTH)


class GuestLinkResponse(BaseModel):
    """
    Ответ гостевого создания короткой ссылки.

    Attributes:
        short_code: Сгенерированный короткий код.
        short_url: Полная короткая ссылка на базе ``BASE_URL``.
        expires_at: Дата и время истечения ссылки (UTC).
        quota_remaining: Оставшееся число гостевых созданий за сутки UTC.
        quota_limit: Суточный лимит гостевых созданий.
    """

    short_code: str
    short_url: str
    expires_at: datetime
    quota_remaining: int
    quota_limit: int


class CreateLinkRequest(BaseModel):
    """
    Запрос создания ссылки авторизованным пользователем.

    Attributes:
        original_url: Исходный URL для сокращения.
        custom_alias: Необязательный пользовательский алиас.
        title: Необязательная заметка или заголовок ссылки.
        expires_at: Необязательный срок действия (UTC), не ранее чем через
            ``LINK_MIN_TTL_MINUTES`` минут от текущего момента.
        password: Необязательный пароль ссылки (от 12 до 128 символов).
    """

    original_url: str = Field(min_length=1, max_length=MAX_URL_LENGTH)
    custom_alias: str | None = None
    title: str | None = Field(default=None, max_length=TITLE_MAX_LENGTH)
    expires_at: datetime | None = None
    password: str | None = Field(
        default=None,
        min_length=LINK_PASSWORD_MIN_LENGTH,
        max_length=PASSWORD_MAX_LENGTH,
    )

    @field_validator("expires_at")
    @classmethod
    def _normalize_expires_at(cls, value: datetime | None) -> datetime | None:
        """
        Приводит срок действия к UTC.
        """
        if value is None:
            return None

        return normalize_datetime(value)


class UpdateLinkRequest(BaseModel):
    """
    Запрос частичного обновления ссылки владельцем.

    Attributes:
        original_url: Новый исходный URL.
        title: Новый заголовок или ``None`` для очистки.
        is_active: Новый флаг активности.
        expires_at: Новый срок действия или ``None`` для снятия ограничения;
        значение должно быть не ранее чем через ``LINK_MIN_TTL_MINUTES``
        минут от текущего момента.
        password: Новый пароль ссылки.
        remove_password: Если ``True``, снимает защиту паролем.
    """

    original_url: str | None = Field(default=None, min_length=1, max_length=MAX_URL_LENGTH)
    title: str | None = Field(default=None, max_length=TITLE_MAX_LENGTH)
    is_active: bool | None = None
    expires_at: datetime | None = None
    password: str | None = Field(
        default=None,
        min_length=LINK_PASSWORD_MIN_LENGTH,
        max_length=PASSWORD_MAX_LENGTH,
    )
    remove_password: bool = False

    @field_validator("expires_at")
    @classmethod
    def _normalize_expires_at(cls, value: datetime | None) -> datetime | None:
        """
        Приводит срок действия к UTC.
        """
        if value is None:
            return None

        return normalize_datetime(value)

    @model_validator(mode="after")
    def _check_password_conflict(self) -> "UpdateLinkRequest":
        """
        Запрещает одновременную установку и удаление пароля.
        """
        if self.password is not None and self.remove_password:
            raise ValueError("Нельзя одновременно передать password и remove_password")

        return self


class LinkResponse(BaseModel):
    """
    Публичное представление короткой ссылки.

    Attributes:
        id: Идентификатор ссылки.
        short_code: Короткий код или алиас (с исходным регистром).
        short_url: Полная короткая ссылка на базе ``BASE_URL``.
        original_url: Исходный URL.
        is_custom_alias: Признак пользовательского алиаса.
        title: Заголовок или заметка владельца.
        has_password: Признак наличия пароля (сам хэш не раскрывается).
        expires_at: Срок действия ссылки (UTC) или ``None``.
        is_active: Флаг активности ссылки.
        clicks_count: Количество кликов.
        created_via: Источник создания ссылки.
        created_at: Время создания (UTC).
        updated_at: Время последнего обновления (UTC).
    """

    id: uuid.UUID
    short_code: str
    short_url: str
    original_url: str
    is_custom_alias: bool
    title: str | None
    has_password: bool
    expires_at: datetime | None
    is_active: bool
    clicks_count: int
    created_via: str
    created_at: datetime
    updated_at: datetime


class LinkListResponse(BaseModel):
    """
    Ответ постраничного списка ссылок владельца.

    Attributes:
        items: Ссылки текущей страницы.
        total: Общее число ссылок по фильтру.
        page: Номер текущей страницы (с 1).
        page_size: Размер страницы.
        pages: Общее число страниц.
    """

    items: list[LinkResponse]
    total: int
    page: int
    page_size: int
    pages: int
