"""
Константы пакета сервисов Shortify.
"""

from datetime import date

BASE62_ALPHABET: str = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
MAX_CODE_GENERATION_ATTEMPTS: int = 10
LINK_CACHE_KEY_PREFIX: str = "link:"
DEFAULT_PAGE_SIZE: int = 20
MAX_PAGE_SIZE: int = 100

QR_CACHE_KEY_PREFIX: str = "qr:"
QR_MIN_SIZE: int = 128
QR_MAX_SIZE: int = 1024
QR_DEFAULT_SIZE: int = 256
QR_SVG_MEDIA_TYPE: str = "image/svg+xml"
QR_PNG_MEDIA_TYPE: str = "image/png"
QR_BORDER_MODULES: int = 4

ANALYTICS_TOP_LIMIT: int = 10
ANALYTICS_DEFAULT_RANGE_DAYS: int = 7
ANALYTICS_MAX_RANGE_DAYS: int = 366
ANALYTICS_MIN_DATE: date = date(1970, 1, 1)
UNKNOWN_GROUP_NAME: str = "Unknown"
DIRECT_REFERER_NAME: str = "Direct"

DEVICE_DESKTOP: str = "desktop"
DEVICE_MOBILE: str = "mobile"
DEVICE_TABLET: str = "tablet"
DEVICE_BOT: str = "bot"
DEVICE_OTHER: str = "other"
