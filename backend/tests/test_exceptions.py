"""
Тесты единого формата ошибок и обработчиков исключений.
"""

from typing import Any

from fastapi import FastAPI, status
from fastapi.testclient import TestClient

from app.core import InvalidURLError, register_exception_handlers


def _build_test_app() -> FastAPI:
    """
    Создаёт тестовое приложение с обработчиками ошибок и тестовыми маршрутами.
    """
    test_app: FastAPI = FastAPI()
    register_exception_handlers(test_app)

    @test_app.get("/domain-error")
    async def domain_error() -> None:
        raise InvalidURLError("Некорректный адрес")

    @test_app.get("/validate")
    async def validate(count: int) -> dict[str, int]:
        return {"count": count}

    @test_app.get("/crash")
    async def crash() -> None:
        raise RuntimeError("boom")

    return test_app


def test_domain_error_format() -> None:
    """
    Доменное исключение преобразуется в единый JSON-формат ошибки.
    """
    test_app: FastAPI = _build_test_app()

    with TestClient(test_app, raise_server_exceptions=False) as client:
        response: Any = client.get("/domain-error")

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert response.json() == {
        "error": {
            "code": "invalid_url",
            "message": "Некорректный адрес",
            "details": None,
        }
    }


def test_request_validation_error_format() -> None:
    """
    Ошибка валидации запроса возвращает 422 с деталями в едином формате.
    """
    test_app: FastAPI = _build_test_app()

    with TestClient(test_app) as client:
        response: Any = client.get("/validate", params={"count": "not-a-number"})

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    body: dict[str, Any] = response.json()
    error: dict[str, Any] = body["error"]
    assert error["code"] == "validation_error"
    assert error["message"] == "Ошибка валидации запроса"
    assert isinstance(error["details"], list)
    assert error["details"]


def test_http_exception_format() -> None:
    """
    Стандартный 404 возвращается в едином формате с кодом not_found.
    """
    test_app: FastAPI = _build_test_app()

    with TestClient(test_app) as client:
        response: Any = client.get("/missing-route")

    assert response.status_code == status.HTTP_404_NOT_FOUND
    body: dict[str, Any] = response.json()
    error: dict[str, Any] = body["error"]
    assert error["code"] == "not_found"
    assert error["message"] == "Ресурс не найден"
    assert error["details"] is None


def test_unhandled_exception_format() -> None:
    """
    Непредвиденное исключение возвращает 500 без утечки деталей.
    """
    test_app: FastAPI = _build_test_app()

    with TestClient(test_app, raise_server_exceptions=False) as client:
        response: Any = client.get("/crash")

    assert response.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
    assert response.json() == {
        "error": {
            "code": "internal_error",
            "message": "Внутренняя ошибка сервера",
            "details": None,
        }
    }


def test_main_app_uses_unified_404_format(client: TestClient) -> None:
    """
    Основное приложение FastAPI использует единый формат ошибок.
    """
    response: Any = client.get("/api/v1/unknown")

    assert response.status_code == status.HTTP_404_NOT_FOUND
    body: dict[str, Any] = response.json()
    error: dict[str, Any] = body["error"]
    assert error["code"] == "not_found"
    assert error["message"] == "Ресурс не найден"
