"""
MCP-сервер Shortify: инструменты для ИИ-агентов и Streamable HTTP приложение.
"""

import uuid
from datetime import date, datetime
from typing import Any

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.types import ASGIApp

from app.core import AppError, AsyncSessionLocal, redis_client, settings
from app.models import Link
from app.schemas import AnalyticsResponse
from app.services import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    QR_DEFAULT_SIZE,
    LinkStatus,
    QrFormat,
    QrImage,
    create_link,
    get_owned_link,
    get_owned_link_by_code,
    get_qr_image,
)
from app.services import delete_link as remove_owned_link
from app.services import get_link_analytics as collect_link_analytics
from app.services import list_links as list_owned_links
from app.services import update_link as apply_link_changes

from .auth import McpAuthMiddleware, require_mcp_scope
from .metrics import McpToolMetricsMiddleware
from .utils import (
    build_short_url,
    build_update_changes,
    encode_qr_result,
    serialize_link,
    serialize_link_list,
)

mcp_server: MCPServer = MCPServer(
    name=settings.app_name,
    version="0.1.0",
    instructions="Shortify MCP: управление короткими ссылками, аналитикой и QR-кодами.",
)
mcp_server.middleware.append(McpToolMetricsMiddleware())


@mcp_server.tool()
async def shorten_url(
    ctx: Context[Any, Any],
    original_url: str,
    custom_alias: str | None = None,
    title: str | None = None,
    expires_at: datetime | None = None,
    password: str | None = None,
) -> dict[str, Any]:
    """
    Создаёт короткую ссылку для владельца API-ключа.

    Args:
        ctx: Контекст MCP-вызова (владелец и scopes API-ключа).
        original_url: Исходный URL (``http://`` или ``https://``).
        custom_alias: Необязательный пользовательский алиас.
        title: Необязательный заголовок или заметка.
        expires_at: Необязательный срок действия (ISO 8601, UTC).
        password: Необязательный пароль ссылки.

    Returns:
        dict[str, Any]: Объект созданной ссылки с ``short_url``.

    Raises:
        ToolError: Если у ключа нет scope ``links:write`` или данные
            некорректны (URL, алиас, конфликт алиаса).

    Notes:
        Ссылки, созданные через MCP, получают ``created_via="mcp"``. Пароль
        хэшируется Argon2id, в ответе возвращается только ``has_password``.
        Требуемый scope — ``links:write``.

    Examples:
        >>> result = await shorten_url(ctx, "https://example.com")
        >>> result["short_code"]
        'abc1234'
    """
    principal = require_mcp_scope(ctx, "links:write")

    try:
        async with AsyncSessionLocal() as session:
            link: Link = await create_link(
                session,
                owner_id=principal.owner_id,
                original_url=original_url,
                custom_alias=custom_alias,
                title=title,
                expires_at=expires_at,
                password=password,
                created_via="mcp",
            )
    except AppError as exc:
        raise ToolError(exc.message) from exc

    return serialize_link(link)


@mcp_server.tool()
async def list_links(
    ctx: Context[Any, Any],
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
    search: str | None = None,
    status: LinkStatus = "all",
) -> dict[str, Any]:
    """
    Возвращает постраничный список ссылок владельца API-ключа.

    Args:
        ctx: Контекст MCP-вызова.
        page: Номер страницы (с 1).
        page_size: Размер страницы (1–100).
        search: Необязательная строка поиска по коду, URL или заголовку.
        status: Фильтр статуса: ``all``, ``active``, ``inactive``, ``expired``.

    Returns:
        dict[str, Any]: Объект с ``items``, ``total``, ``page``,
        ``page_size`` и ``pages``.

    Raises:
        ToolError: Если у ключа нет scope ``links:read`` или пагинация
            некорректна.

    Notes:
        Возвращаются только ссылки владельца ключа. Требуемый scope —
        ``links:read``.

    Examples:
        >>> result = await list_links(ctx, page=1, page_size=20)
        >>> result["total"] >= 0
        True
    """
    principal = require_mcp_scope(ctx, "links:read")

    if page < 1:
        raise ToolError("page должен быть >= 1")

    if page_size < 1 or page_size > MAX_PAGE_SIZE:
        raise ToolError(f"page_size должен быть от 1 до {MAX_PAGE_SIZE}")

    try:
        async with AsyncSessionLocal() as session:
            links, total = await list_owned_links(
                session,
                owner_id=principal.owner_id,
                page=page,
                page_size=page_size,
                search=search,
                status=status,
                sort="created_at",
            )
    except AppError as exc:
        raise ToolError(exc.message) from exc

    return serialize_link_list(
        links,
        total=total,
        page=page,
        page_size=page_size,
    )


@mcp_server.tool()
async def get_link(
    ctx: Context[Any, Any],
    link_id: uuid.UUID | None = None,
    short_code: str | None = None,
) -> dict[str, Any]:
    """
    Возвращает метаданные ссылки по ``link_id`` или ``short_code``.

    Args:
        ctx: Контекст MCP-вызова.
        link_id: Идентификатор ссылки (альтернатива ``short_code``).
        short_code: Короткий код или алиас (альтернатива ``link_id``).

    Returns:
        dict[str, Any]: Объект ссылки с ``short_url`` и ``has_password``.

    Raises:
        ToolError: Если не передан ни один идентификатор, ссылка не найдена
            или у ключа нет scope ``links:read``.

    Notes:
        Чужие ссылки неотличимы от несуществующих. Если переданы оба
        идентификатора, используется ``link_id``. Требуемый scope —
        ``links:read``.

    Examples:
        >>> result = await get_link(ctx, short_code="promo")
        >>> result["short_code"]
        'promo'
    """
    principal = require_mcp_scope(ctx, "links:read")
    link: Link

    try:
        async with AsyncSessionLocal() as session:
            if link_id is not None:
                link = await get_owned_link(
                    session,
                    link_id=link_id,
                    owner_id=principal.owner_id,
                )
            elif short_code is not None and short_code.strip():
                link = await get_owned_link_by_code(
                    session,
                    owner_id=principal.owner_id,
                    short_code=short_code.strip(),
                )
            else:
                raise ToolError("Укажите link_id или short_code")
    except AppError as exc:
        raise ToolError(exc.message) from exc

    return serialize_link(link)


@mcp_server.tool()
async def update_link(
    ctx: Context[Any, Any],
    link_id: uuid.UUID,
    original_url: str | None = None,
    title: str | None = None,
    is_active: bool | None = None,
    expires_at: datetime | None = None,
    password: str | None = None,
    remove_password: bool = False,
) -> dict[str, Any]:
    """
    Частично обновляет ссылку владельца API-ключа.

    Args:
        ctx: Контекст MCP-вызова.
        link_id: Идентификатор обновляемой ссылки.
        original_url: Новый исходный URL или ``None`` (не менять).
        title: Новый заголовок или ``None`` (не менять).
        is_active: Новый флаг активности или ``None`` (не менять).
        expires_at: Новый срок действия или ``None`` (не менять).
        password: Новый пароль ссылки или ``None`` (не менять).
        remove_password: Снять защиту паролем.

    Returns:
        dict[str, Any]: Обновлённый объект ссылки.

    Raises:
        ToolError: Если у ключа нет scope ``links:write``, ссылка не найдена,
            данные некорректны или одновременно переданы ``password`` и
            ``remove_password=True``.

    Notes:
        Передаются только непустые изменения. Кэш редиректа и QR-кодов
        инвалидируется сервисом ``update_link``. Требуемый scope —
        ``links:write``.

    Examples:
        >>> result = await update_link(ctx, link_id, title="Новое имя")
        >>> result["title"]
        'Новое имя'
    """
    principal = require_mcp_scope(ctx, "links:write")
    changes: dict[str, Any] = build_update_changes(
        original_url=original_url,
        title=title,
        is_active=is_active,
        expires_at=expires_at,
        password=password,
        remove_password=remove_password,
    )

    try:
        async with AsyncSessionLocal() as session:
            link: Link = await apply_link_changes(
                session,
                redis_client,
                link_id=link_id,
                owner_id=principal.owner_id,
                changes=changes,
            )
    except AppError as exc:
        raise ToolError(exc.message) from exc

    return serialize_link(link)


@mcp_server.tool()
async def delete_link(
    ctx: Context[Any, Any],
    link_id: uuid.UUID,
) -> dict[str, bool]:
    """
    Удаляет ссылку владельца API-ключа.

    Args:
        ctx: Контекст MCP-вызова.
        link_id: Идентификатор удаляемой ссылки.

    Returns:
        dict[str, bool]: ``{"deleted": true}`` при успешном удалении.

    Raises:
        ToolError: Если у ключа нет scope ``links:delete`` или ссылка не
            найдена.

    Notes:
        Кэш редиректа и QR-кодов очищается сервисом ``delete_link``.
        Требуемый scope — ``links:delete``.

    Examples:
        >>> result = await delete_link(ctx, link_id)
        >>> result
        {'deleted': True}
    """
    principal = require_mcp_scope(ctx, "links:delete")

    try:
        async with AsyncSessionLocal() as session:
            await remove_owned_link(
                session,
                redis_client,
                link_id=link_id,
                owner_id=principal.owner_id,
            )
    except AppError as exc:
        raise ToolError(exc.message) from exc

    return {"deleted": True}


@mcp_server.tool()
async def get_link_analytics(
    ctx: Context[Any, Any],
    link_id: uuid.UUID,
    from_date: date | None = None,
    to_date: date | None = None,
) -> dict[str, Any]:
    """
    Возвращает analytics-сводку по ссылке владельца API-ключа.

    Args:
        ctx: Контекст MCP-вызова.
        link_id: Идентификатор ссылки.
        from_date: Начальная дата периода (включительно) или ``None``.
        to_date: Конечная дата периода (включительно) или ``None``.

    Returns:
        dict[str, Any]: Итоги, временной ряд и срезы аналитики.

    Raises:
        ToolError: Если у ключа нет scope ``analytics:read``, ссылка не
            найдена или период/часовой пояс некорректен.

    Notes:
        Период по умолчанию — последние 7 дней (UTC); срезы и уникальные
        клики считаются по ``visitor_hash``. Требуемый scope —
        ``analytics:read``.

    Examples:
        >>> result = await get_link_analytics(ctx, link_id)
        >>> result["total_clicks"] >= 0
        True
    """
    principal = require_mcp_scope(ctx, "analytics:read")

    try:
        async with AsyncSessionLocal() as session:
            await get_owned_link(
                session,
                link_id=link_id,
                owner_id=principal.owner_id,
            )
            analytics: AnalyticsResponse = await collect_link_analytics(
                session,
                link_id=link_id,
                from_date=from_date,
                to_date=to_date,
                tz_name="UTC",
            )
    except AppError as exc:
        raise ToolError(exc.message) from exc

    return analytics.model_dump(mode="json")


@mcp_server.tool()
async def get_link_qr(
    ctx: Context[Any, Any],
    link_id: uuid.UUID,
    format: QrFormat = "svg",
    size: int = QR_DEFAULT_SIZE,
) -> str:
    """
    Возвращает QR-код ссылки владельца API-ключа.

    Args:
        ctx: Контекст MCP-вызова.
        link_id: Идентификатор ссылки.
        format: Формат изображения: ``svg`` или ``png``.
        size: Размер стороны изображения в пикселях (128–1024).

    Returns:
        str: Для ``svg`` — строка SVG-разметки; для ``png`` — Base64-строка
        PNG-изображения.

    Raises:
        ToolError: Если у ключа нет scope ``qr:read``, ссылка не найдена или
            формат/размер некорректны.

    Notes:
        QR-код кодирует ``BASE_URL/{short_code}`` и кэшируется в Redis.
        Требуемый scope — ``qr:read``.

    Examples:
        >>> svg = await get_link_qr(ctx, link_id, format="svg", size=256)
        >>> svg.startswith("<?xml")
        True
    """
    principal = require_mcp_scope(ctx, "qr:read")
    image: QrImage

    try:
        async with AsyncSessionLocal() as session:
            link: Link = await get_owned_link(
                session,
                link_id=link_id,
                owner_id=principal.owner_id,
            )
            image = await get_qr_image(
                redis_client,
                short_code=link.short_code,
                url=build_short_url(link.short_code),
                fmt=format,
                size=size,
            )
    except AppError as exc:
        raise ToolError(exc.message) from exc
    except ValueError as exc:
        raise ToolError(str(exc)) from exc

    return encode_qr_result(image, format)


# Streamable HTTP приложение MCP с проверкой API-ключа на каждом запросе.
# DNS rebinding защита отключена, поскольку сервис работает за reverse proxy
# (Nginx), который сам формирует Host и заголовки клиента.
_mcp_starlette_app: Starlette = mcp_server.streamable_http_app(
    streamable_http_path="/mcp",
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)
mcp_http_app: ASGIApp = McpAuthMiddleware(_mcp_starlette_app)
