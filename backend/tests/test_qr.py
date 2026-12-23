"""
Интеграционные тесты генерации и кэширования QR-кодов ссылок.
"""

from typing import Any
from uuid import uuid4

import pytest
from fastapi import status
from httpx import AsyncClient, Response

from app.core import redis_client, settings
from app.services import qr_service as qr_service_module

TEST_PASSWORD: str = "strong-password-123"


def _unique_email() -> str:
    """
    Генерирует уникальный тестовый email.
    """
    return f"test-{uuid4().hex}@example.com"


def _auth_headers(token: str) -> dict[str, str]:
    """
    Формирует заголовок Authorization с Bearer-токеном.
    """
    return {"Authorization": f"Bearer {token}"}


async def _register_user(api_client: AsyncClient) -> str:
    """
    Регистрирует тестового пользователя и возвращает access-токен.
    """
    response: Response = await api_client.post(
        "/api/v1/auth/register",
        json={"email": _unique_email(), "password": TEST_PASSWORD},
    )
    assert response.status_code == status.HTTP_201_CREATED

    return str(response.json()["access_token"])


async def _create_link(api_client: AsyncClient, *, token: str, alias: str) -> str:
    """
    Создаёт ссылку владельца и возвращает её идентификатор.
    """
    response: Response = await api_client.post(
        "/api/v1/links",
        headers=_auth_headers(token),
        json={
            "original_url": "https://example.com/qr-target",
            "custom_alias": alias,
        },
    )
    assert response.status_code == status.HTTP_201_CREATED

    return str(response.json()["id"])


async def test_qr_svg_png_generation_and_cache_hit(
    api_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    QR-эндпоинт отдаёт валидные SVG/PNG и использует кэш Redis при повторе.
    """
    token: str = await _register_user(api_client)
    link_id: str = await _create_link(api_client, token=token, alias="qr-link")
    headers: dict[str, str] = _auth_headers(token)

    svg_response: Response = await api_client.get(
        f"/api/v1/links/{link_id}/qr",
        headers=headers,
        params={"format": "svg", "size": 256},
    )

    assert svg_response.status_code == status.HTTP_200_OK
    assert svg_response.headers["content-type"].startswith("image/svg+xml")
    assert svg_response.headers["cache-control"] == f"public, max-age={settings.qr_cache_ttl_seconds}"
    assert b"<svg" in svg_response.content
    svg_key: str = "qr:qr-link:svg:256"
    cached_svg: Any = await redis_client.get(svg_key)
    assert cached_svg is not None
    ttl: int = int(await redis_client.ttl(svg_key))
    assert 0 < ttl <= settings.qr_cache_ttl_seconds

    def fail_render(*_args: Any, **_kwargs: Any) -> Any:
        """
        Имитирует ошибку генерации, чтобы подтвердить чтение из кэша.
        """
        raise AssertionError("QR должен браться из кэша Redis")

    monkeypatch.setattr(qr_service_module, "render_qr_image", fail_render)
    cached_response: Response = await api_client.get(
        f"/api/v1/links/{link_id}/qr",
        headers=headers,
        params={"format": "svg", "size": 256},
    )

    assert cached_response.status_code == status.HTTP_200_OK
    assert cached_response.content == svg_response.content
    monkeypatch.undo()

    png_response: Response = await api_client.get(
        f"/api/v1/links/{link_id}/qr",
        headers=headers,
        params={"format": "png", "size": 128},
    )

    assert png_response.status_code == status.HTTP_200_OK
    assert png_response.headers["content-type"].startswith("image/png")
    assert png_response.content.startswith(b"\x89PNG\r\n\x1a\n")
    assert await redis_client.get("qr:qr-link:png:128") is not None

    default_response: Response = await api_client.get(
        f"/api/v1/links/{link_id}/qr",
        headers=headers,
    )

    assert default_response.status_code == status.HTTP_200_OK
    assert default_response.headers["content-type"].startswith("image/svg+xml")
    assert await redis_client.get("qr:qr-link:svg:256") is not None


async def test_qr_validation_size_format_and_access(api_client: AsyncClient) -> None:
    """
    Проверяет валидацию формата/размера, авторизацию и доступ к чужой ссылке.
    """
    token: str = await _register_user(api_client)
    link_id: str = await _create_link(api_client, token=token, alias="qr-validation")
    headers: dict[str, str] = _auth_headers(token)

    bad_format_response: Response = await api_client.get(
        f"/api/v1/links/{link_id}/qr",
        headers=headers,
        params={"format": "bmp"},
    )
    too_small_response: Response = await api_client.get(
        f"/api/v1/links/{link_id}/qr",
        headers=headers,
        params={"size": 127},
    )
    too_large_response: Response = await api_client.get(
        f"/api/v1/links/{link_id}/qr",
        headers=headers,
        params={"size": 1025},
    )
    min_size_response: Response = await api_client.get(
        f"/api/v1/links/{link_id}/qr",
        headers=headers,
        params={"size": 128},
    )
    max_size_response: Response = await api_client.get(
        f"/api/v1/links/{link_id}/qr",
        headers=headers,
        params={"size": 1024},
    )
    no_auth_response: Response = await api_client.get(f"/api/v1/links/{link_id}/qr")
    other_token: str = await _register_user(api_client)
    foreign_response: Response = await api_client.get(
        f"/api/v1/links/{link_id}/qr",
        headers=_auth_headers(other_token),
    )
    missing_response: Response = await api_client.get(
        f"/api/v1/links/{uuid4()}/qr",
        headers=headers,
    )

    assert bad_format_response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert too_small_response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert too_large_response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert min_size_response.status_code == status.HTTP_200_OK
    assert max_size_response.status_code == status.HTTP_200_OK
    assert no_auth_response.status_code == status.HTTP_401_UNAUTHORIZED
    assert foreign_response.status_code == status.HTTP_404_NOT_FOUND
    assert missing_response.status_code == status.HTTP_404_NOT_FOUND


async def test_qr_cache_invalidated_on_delete_and_corrupt_regenerated(
    api_client: AsyncClient,
) -> None:
    """
    Удаление ссылки очищает кэш QR, а повреждённое значение кэша
    восстанавливается.
    """
    token: str = await _register_user(api_client)
    link_id: str = await _create_link(api_client, token=token, alias="qr-delete")
    headers: dict[str, str] = _auth_headers(token)

    await api_client.get(
        f"/api/v1/links/{link_id}/qr",
        headers=headers,
        params={"format": "svg", "size": 200},
    )
    await api_client.get(
        f"/api/v1/links/{link_id}/qr",
        headers=headers,
        params={"format": "png", "size": 300},
    )
    assert await redis_client.get("qr:qr-delete:svg:200") is not None
    assert await redis_client.get("qr:qr-delete:png:300") is not None

    await redis_client.set("qr:qr-delete:svg:200", "!!!not-base64!!!")
    regenerated_response: Response = await api_client.get(
        f"/api/v1/links/{link_id}/qr",
        headers=headers,
        params={"format": "svg", "size": 200},
    )

    assert regenerated_response.status_code == status.HTTP_200_OK
    assert b"<svg" in regenerated_response.content
    repaired: Any = await redis_client.get("qr:qr-delete:svg:200")
    assert repaired != "!!!not-base64!!!"

    delete_response: Response = await api_client.delete(
        f"/api/v1/links/{link_id}",
        headers=headers,
    )

    assert delete_response.status_code == status.HTTP_204_NO_CONTENT
    assert await redis_client.get("qr:qr-delete:svg:200") is None
    assert await redis_client.get("qr:qr-delete:png:300") is None
