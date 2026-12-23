"""
Пользовательские типы ядра приложения Shortify.
"""

from typing import Literal

TokenType = Literal["access", "refresh"]
ApiKeyScope = Literal[
    "links:read",
    "links:write",
    "links:delete",
    "analytics:read",
    "qr:read",
]
