"""
Пакет сервисов бизнес-логики Shortify.

Реэкспортирует функции сервисов, используемые за пределами пакета.
"""

from .analytics_service import get_link_analytics, record_click
from .api_key_service import (
    authenticate_api_key,
    create_api_key,
    get_owned_api_key,
    list_api_keys,
    revoke_api_key,
)
from .auth_service import (
    authenticate_user,
    get_user_by_id,
    issue_tokens,
    register_user,
    revoke_refresh_token,
    rotate_refresh_token,
)
from .consts import (
    ANALYTICS_MAX_RANGE_DAYS,
    ANALYTICS_MIN_DATE,
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    QR_DEFAULT_SIZE,
    QR_MAX_SIZE,
    QR_MIN_SIZE,
)
from .geoip_service import (
    close_geoip_reader,
    get_geoip_reader,
    lookup_ip_location,
)
from .link_service import (
    create_guest_link,
    create_link,
    delete_link,
    get_owned_link,
    get_owned_link_by_code,
    list_links,
    update_link,
)
from .qr_service import get_qr_image, render_qr_image
from .redirect_service import (
    build_cached_link,
    find_link_by_code,
    is_cached_link_expired,
    resolve_link_for_redirect,
    verify_link_password,
)
from .types import (
    AnalyticsPeriod,
    CreatedVia,
    GeoLocation,
    LinkSort,
    LinkStatus,
    QrFormat,
    QrImage,
    UserAgentInfo,
)
from .utils import (
    build_link_cache_key,
    build_qr_cache_key,
    generate_short_code,
    invalidate_link_cache,
    invalidate_qr_cache,
)

__all__ = [
    "ANALYTICS_MAX_RANGE_DAYS",
    "ANALYTICS_MIN_DATE",
    "DEFAULT_PAGE_SIZE",
    "MAX_PAGE_SIZE",
    "QR_DEFAULT_SIZE",
    "QR_MAX_SIZE",
    "QR_MIN_SIZE",
    "AnalyticsPeriod",
    "CreatedVia",
    "GeoLocation",
    "LinkSort",
    "LinkStatus",
    "QrFormat",
    "QrImage",
    "UserAgentInfo",
    "authenticate_api_key",
    "authenticate_user",
    "build_cached_link",
    "build_link_cache_key",
    "build_qr_cache_key",
    "close_geoip_reader",
    "create_api_key",
    "create_guest_link",
    "create_link",
    "delete_link",
    "find_link_by_code",
    "generate_short_code",
    "get_geoip_reader",
    "get_link_analytics",
    "get_owned_api_key",
    "get_owned_link",
    "get_owned_link_by_code",
    "get_qr_image",
    "get_user_by_id",
    "invalidate_link_cache",
    "invalidate_qr_cache",
    "is_cached_link_expired",
    "issue_tokens",
    "list_api_keys",
    "list_links",
    "lookup_ip_location",
    "record_click",
    "register_user",
    "render_qr_image",
    "resolve_link_for_redirect",
    "revoke_api_key",
    "revoke_refresh_token",
    "rotate_refresh_token",
    "update_link",
    "verify_link_password",
]
