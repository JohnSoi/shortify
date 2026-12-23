"""
Вспомогательные функции MCP-сервера: сериализация результатов и разбор аргументов.
"""

import base64
from datetime import datetime
from typing import Any

from mcp.server.mcpserver.exceptions import ToolError

from app.core import settings
from app.models import Link
from app.schemas import LinkResponse
from app.services import QrFormat, QrImage


def build_short_url(short_code: str) -> str:
    """
    Собирает полный короткий URL для MCP-ответа на основе ``BASE_URL``.

    Args:
        short_code: Короткий код или алиас ссылки.

    Returns:
        str: URL вида ``{BASE_URL}/{short_code}`` без двойных слэшей.

    Notes:
        Дублирует презентационную логику API, чтобы MCP-слой не зависел от
        пакета ``app.api``.

    Examples:
        >>> build_short_url("abc1234")
        'http://localhost:8080/abc1234'
    """
    base_url: str = settings.base_url.rstrip("/")

    return f"{base_url}/{short_code}"


def serialize_link(link: Link) -> dict[str, Any]:
    """
    Преобразует ORM-модель ссылки в JSON-совместимый словарь для MCP.

    Args:
        link: ORM-модель ``Link``.

    Returns:
        dict[str, Any]: Объект ссылки с ``short_url``, флагом ``has_password``
        и ISO-строками дат; хэш пароля не раскрывается.

    Notes:
        Использует схему ``LinkResponse`` и сериализует её в JSON-режиме,
        чтобы результат был готов к текстовому блоку MCP.

    Examples:
        >>> payload = serialize_link(link)  # doctest: +SKIP
        >>> payload["short_code"]
        'promo'
    """
    link_response: LinkResponse = LinkResponse(
        id=link.id,
        short_code=link.short_code,
        short_url=build_short_url(link.short_code),
        original_url=link.original_url,
        is_custom_alias=link.is_custom_alias,
        title=link.title,
        has_password=link.password_hash is not None,
        expires_at=link.expires_at,
        is_active=link.is_active,
        clicks_count=link.clicks_count,
        created_via=link.created_via,
        created_at=link.created_at,
        updated_at=link.updated_at,
    )

    return link_response.model_dump(mode="json")


def serialize_link_list(
    links: list[Link],
    *,
    total: int,
    page: int,
    page_size: int,
) -> dict[str, Any]:
    """
    Формирует ответ списка ссылок с пагинацией для MCP.

    Args:
        links: Ссылки текущей страницы.
        total: Общее число ссылок по фильтру.
        page: Номер текущей страницы.
        page_size: Размер страницы.

    Returns:
        dict[str, Any]: Словарь с ``items``, ``total``, ``page``,
        ``page_size`` и ``pages``.

    Notes:
        Формат совпадает с REST-ответом ``LinkListResponse``.

    Examples:
        >>> payload = serialize_link_list([], total=0, page=1, page_size=20)
        >>> payload["pages"]
        0
    """
    pages: int = (total + page_size - 1) // page_size if total > 0 else 0

    return {
        "items": [serialize_link(link) for link in links],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
    }


def build_update_changes(
    *,
    original_url: str | None = None,
    title: str | None = None,
    is_active: bool | None = None,
    expires_at: datetime | None = None,
    password: str | None = None,
    remove_password: bool = False,
) -> dict[str, Any]:
    """
    Собирает словарь изменений для ``update_link`` из аргументов MCP-инструмента.

    Args:
        original_url: Новый исходный URL или ``None``.
        title: Новый заголовок или ``None``.
        is_active: Новый флаг активности или ``None``.
        expires_at: Новый срок действия или ``None``.
        password: Новый пароль или ``None``.
        remove_password: Признак снятия пароля.

    Returns:
        dict[str, Any]: Словарь только переданных изменений для сервиса
        ``update_link``.

    Raises:
        ToolError: Если одновременно переданы ``password`` и
            ``remove_password=True``.

    Notes:
        Поля со значением ``None`` считаются не переданными и не меняются.

    Examples:
        >>> build_update_changes(title="Новое имя")
        {'title': 'Новое имя'}
    """
    if password is not None and remove_password:
        raise ToolError("Нельзя одновременно передать password и remove_password")

    changes: dict[str, Any] = {}

    if original_url is not None:
        changes["original_url"] = original_url

    if title is not None:
        changes["title"] = title

    if is_active is not None:
        changes["is_active"] = is_active

    if expires_at is not None:
        changes["expires_at"] = expires_at

    if remove_password:
        changes["password"] = None
    elif password is not None:
        changes["password"] = password

    return changes


def encode_qr_result(image: QrImage, qr_format: QrFormat) -> str:
    """
    Кодирует QR-изображение в строку для MCP-ответа.

    Args:
        image: Сгенерированное изображение QR-кода.
        qr_format: Формат изображения (``svg`` или ``png``).

    Returns:
        str: Для SVG — текст разметки; для PNG — base64-строка изображения.

    Notes:
        Соответствует контракту MCP-инструмента ``get_link_qr``: строка SVG
        или Base64 PNG.

    Examples:
        >>> encode_qr_result(svg_image, "svg").startswith("<?xml")
        True
    """
    if qr_format == "svg":
        return image.content.decode("utf-8")

    return base64.b64encode(image.content).decode("ascii")
