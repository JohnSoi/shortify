"""
Пользовательские типы пакета сервисов Shortify.
"""

from typing import Literal

CreatedVia = Literal["guest", "web", "api_key", "mcp"]
LinkStatus = Literal["all", "active", "inactive", "expired"]
LinkSort = Literal["created_at", "clicks_count"]
