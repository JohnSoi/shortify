"""
Тесты доверия Uvicorn только к IP reverse proxy Nginx.
"""

from typing import Any, cast

from fastapi import FastAPI, Request
from httpx import ASGITransport, AsyncClient
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

TRUSTED_NGINX_IP: str = "172.31.250.10"
UNTRUSTED_CONTAINER_IP: str = "172.31.250.20"


def _build_proxy_app() -> Any:
    """
    Создаёт приложение с ProxyHeadersMiddleware, доверяющим только Nginx.
    """
    test_app: FastAPI = FastAPI()

    @test_app.get("/ip")
    async def get_client_ip(request: Request) -> dict[str, str]:
        host: str = request.client.host if request.client is not None else ""

        return {"host": host}

    return ProxyHeadersMiddleware(cast(Any, test_app), trusted_hosts=TRUSTED_NGINX_IP)


async def _request_client_host(*, client_ip: str, forwarded_for: str) -> str:
    """
    Выполняет запрос через ASGI-транспорт с заданным адресом клиента.
    """
    transport: ASGITransport = ASGITransport(app=_build_proxy_app(), client=(client_ip, 12345))

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/ip", headers={"X-Forwarded-For": forwarded_for})

    body: Any = response.json()

    return str(body["host"])


async def test_trusted_nginx_uses_rightmost_untrusted_address() -> None:
    """
    Поддельный префикс X-Forwarded-For не меняет IP клиента за доверенным Nginx.
    """
    host: str = await _request_client_host(
        client_ip=TRUSTED_NGINX_IP,
        forwarded_for="198.51.100.7, 203.0.113.24",
    )

    assert host == "203.0.113.24"


async def test_untrusted_container_header_is_ignored() -> None:
    """
    Запрос из другого контейнера не может подменить свой IP через X-Forwarded-For.
    """
    host: str = await _request_client_host(
        client_ip=UNTRUSTED_CONTAINER_IP,
        forwarded_for="203.0.113.24",
    )

    assert host == UNTRUSTED_CONTAINER_IP


async def test_trusted_nginx_single_client_address_is_used() -> None:
    """
    Обычный X-Forwarded-For от Nginx из одного адреса корректно определяет клиента.
    """
    host: str = await _request_client_host(
        client_ip=TRUSTED_NGINX_IP,
        forwarded_for="203.0.113.24",
    )

    assert host == "203.0.113.24"
