"""
Общие фикстуры pytest для тестов бэкенда.
"""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client() -> Iterator[TestClient]:
    """
    Тестовый клиент FastAPI с корректным запуском lifespan.
    """
    with TestClient(app) as test_client:
        yield test_client
