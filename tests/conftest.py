from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.auth import _attempts


@pytest.fixture
def client():
    _attempts.clear()
    with TestClient(app) as test_client:
        yield test_client
    _attempts.clear()


def register_user(client: TestClient, email: str | None = None, password: str = "Correct-Horse-42!") -> dict:
    address = email or f"{uuid4().hex}@example.test"
    response = client.post("/api/auth/register", json={"email": address, "password": password})
    assert response.status_code == 201, response.text
    return response.json()["user"]


def csrf_headers(client: TestClient) -> dict[str, str]:
    token = client.cookies.get("openbridge_csrf")
    return {"X-CSRF-Token": token} if token else {}


@pytest.fixture
def signed_in(client):
    user = register_user(client)
    return {"client": client, "user": user, "csrf": csrf_headers(client)}
