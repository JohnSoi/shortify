"""
Пакет встроенного MCP-сервера Shortify.

Реэкспортирует MCP-сервер и ASGI-приложение для монтирования в FastAPI.
"""

from .server import mcp_http_app, mcp_server

__all__ = ["mcp_http_app", "mcp_server"]
