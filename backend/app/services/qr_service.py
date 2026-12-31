"""
Сервис генерации и кэширования QR-кодов коротких ссылок (SVG/PNG).
"""

import base64
import binascii
import io
from typing import Any

import segno

from app.core import (
    CACHE_NAME_QR,
    CACHE_RESULT_HIT,
    CACHE_RESULT_MISS,
    record_cache_request,
    settings,
)

from .consts import (
    QR_BORDER_MODULES,
    QR_MAX_SIZE,
    QR_MIN_SIZE,
    QR_PNG_MEDIA_TYPE,
    QR_SVG_MEDIA_TYPE,
)
from .types import QrFormat, QrImage
from .utils import build_qr_cache_key


def render_qr_image(url: str, *, fmt: QrFormat, size: int) -> QrImage:
    """
    Генерирует QR-код для URL в формате SVG или PNG.

    Args:
        url: URL, закодированный в QR-код (обычно короткая ссылка).
        fmt: Формат изображения: ``svg`` или ``png``.
        size: Желаемый размер стороны изображения в пикселях
            (от 128 до 1024).

    Returns:
        QrImage: Бинарное содержимое изображения и его MIME-тип.

    Raises:
        ValueError: Если формат не поддерживается или размер вне диапазона
            ``128..1024``.

    Notes:
        Масштаб подбирается как целое число модулей, ближайшее к запрошенному
        размеру (с учётом поля в 4 модуля). SVG и PNG генерируются
        библиотекой ``segno`` без внешних C-зависимостей.

    Examples:
        >>> image = render_qr_image("https://example.com/abc", fmt="svg", size=256)
        >>> image.media_type
        'image/svg+xml'
    """

    if fmt not in ("svg", "png"):
        raise ValueError("Поддерживаются только форматы svg и png")

    if size < QR_MIN_SIZE or size > QR_MAX_SIZE:
        raise ValueError(f"Размер QR-кода должен быть от {QR_MIN_SIZE} до {QR_MAX_SIZE} пикселей")

    qr = segno.make_qr(url)
    symbol_width: int = int(qr.symbol_size(scale=1, border=QR_BORDER_MODULES)[0])
    scale: int = max(1, size // symbol_width)
    buffer = io.BytesIO()
    media_type: str

    if fmt == "svg":
        qr.save(buffer, kind="svg", scale=scale, border=QR_BORDER_MODULES)
        media_type = QR_SVG_MEDIA_TYPE
    else:
        qr.save(buffer, kind="png", scale=scale, border=QR_BORDER_MODULES)
        media_type = QR_PNG_MEDIA_TYPE

    image: QrImage = QrImage(content=buffer.getvalue(), media_type=media_type)

    return image


async def get_qr_image(
    redis: Any,
    *,
    short_code: str,
    url: str,
    fmt: QrFormat,
    size: int,
) -> QrImage:
    """
    Возвращает QR-код из кэша Redis или генерирует и кэширует новый.

    Args:
        redis: Асинхронный клиент Redis.
        short_code: Короткий код ссылки (для ключа кэша).
        url: URL, закодированный в QR-код.
        fmt: Формат изображения (``svg`` или ``png``).
        size: Размер стороны изображения в пикселях.

    Returns:
        QrImage: Содержимое изображения и MIME-тип.

    Notes:
        Ключ кэша — ``qr:{code_lower}:{fmt}:{size}`` с TTL
        ``QR_CACHE_TTL_SECONDS``. Поскольку общий клиент Redis работает с
        текстовыми ответами, бинарное изображение в кэше хранится в base64;
        повреждённое значение удаляется и генерируется заново.

    Examples:
        >>> image = await get_qr_image(
        ...     redis,
        ...     short_code="abc1234",
        ...     url="https://example.com/abc1234",
        ...     fmt="png",
        ...     size=256,
        ... )
        >>> image.content.startswith(b"\\x89PNG")
        True
    """
    key: str = build_qr_cache_key(short_code, fmt, size)
    cached: Any = await redis.get(key)
    media_type: str = QR_SVG_MEDIA_TYPE if fmt == "svg" else QR_PNG_MEDIA_TYPE

    if cached is not None:
        try:
            raw_text: str = cached.decode("ascii") if isinstance(cached, bytes) else str(cached)
            content: bytes = base64.b64decode(raw_text, validate=True)
            cached_image: QrImage = QrImage(content=content, media_type=media_type)
            record_cache_request(cache=CACHE_NAME_QR, result=CACHE_RESULT_HIT)

            return cached_image
        except (binascii.Error, ValueError, UnicodeDecodeError):
            await redis.delete(key)

    record_cache_request(cache=CACHE_NAME_QR, result=CACHE_RESULT_MISS)
    image: QrImage = render_qr_image(url, fmt=fmt, size=size)
    encoded: str = base64.b64encode(image.content).decode("ascii")
    await redis.set(key, encoded, ex=settings.qr_cache_ttl_seconds)

    return image
