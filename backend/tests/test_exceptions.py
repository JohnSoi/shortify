from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.exceptions import InvalidURLError, register_exception_handlers


def _build_test_app() -> FastAPI:
    """
    Создаёт тестовое приложение с обработчиками ошибок и тестовыми маршрутами.
    """
    test_app = FastAPI()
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
    test_app = _build_test_app()

    with TestClient(test_app, raise_server_exceptions=False) as client:
        response = client.get("/domain-error")

    assert response.status_code == 422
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
    test_app = _build_test_app()

    with TestClient(test_app) as client:
        response = client.get("/validate", params={"count": "not-a-number"})

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    assert body["error"]["message"] == "Ошибка валидации запроса"
    assert isinstance(body["error"]["details"], list)
    assert body["error"]["details"]


def test_http_exception_format() -> None:
    """
    Стандартный 404 возвращается в едином формате с кодом not_found.
    """
    test_app = _build_test_app()

    with TestClient(test_app) as client:
        response = client.get("/missing-route")

    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "not_found"
    assert body["error"]["message"] == "Ресурс не найден"
    assert body["error"]["details"] is None


def test_unhandled_exception_format() -> None:
    """
    Непредвиденное исключение возвращает 500 без утечки деталей.
    """
    test_app = _build_test_app()

    with TestClient(test_app, raise_server_exceptions=False) as client:
        response = client.get("/crash")

    assert response.status_code == 500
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
    response = client.get("/api/v1/unknown")

    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "not_found"
    assert body["error"]["message"] == "Ресурс не найден"
