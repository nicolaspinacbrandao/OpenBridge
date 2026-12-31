from __future__ import annotations

from uuid import uuid4

from app import database
from app.main import settings
from tests.conftest import csrf_headers, register_user


def test_health_frontend_and_pwa(client):
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["version"] == "0.4.0"
    assert health.json()["accounts_enabled"] is True
    assert client.get("/").status_code == 200
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/manifest.webmanifest").status_code == 200
    assert client.get("/static/service-worker.js").status_code == 200


def test_account_register_login_logout_and_password_security(client):
    email = f"{uuid4().hex}@example.test"
    password = "a-long-password-that-is-not-stored"
    created = client.post("/api/auth/register", json={"email": email, "password": password})
    assert created.status_code == 201
    assert client.get("/api/auth/me").status_code == 200
    session = client.cookies.get("openbridge_session")
    assert session
    assert len(session) > 40

    duplicate = client.post("/api/auth/register", json={"email": email, "password": password}, headers=csrf_headers(client))
    assert duplicate.status_code == 409

    client.post("/api/auth/logout", headers=csrf_headers(client))
    assert client.get("/api/auth/me").status_code == 401
    login = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    assert client.get("/api/auth/me").status_code == 200


def test_authentication_is_required_and_csrf_is_checked(client):
    assert client.get("/api/projects").status_code == 401
    register_user(client)
    assert client.post("/api/auth/logout").status_code == 403
    assert client.get("/api/projects").status_code == 200


def test_projects_are_isolated_between_accounts(client):
    first = register_user(client)
    database.save_project(
        first["id"], "https://github.com/acme/hidden", {
            "full_name": "acme/hidden", "description": "private to one account",
            "default_branch": "main", "language": "Python", "stars": 1,
            "private": True, "files_analyzed": 2, "tree_files": 3, "findings": [],
        }, "snapshot-first",
    )
    assert len(client.get("/api/projects").json()["projects"]) == 1

    client.post("/api/auth/logout", headers=csrf_headers(client))
    second = register_user(client)
    assert second["id"] != first["id"]
    assert client.get("/api/projects").json()["projects"] == []


def test_analyze_reports_missing_server_key_after_auth(signed_in, monkeypatch):
    monkeypatch.setattr(settings, "nvidia_api_key", "")
    client = signed_in["client"]
    response = client.post(
        "/api/analyze",
        json={"repository_url": "https://github.com/octocat/Hello-World"},
        headers=signed_in["csrf"],
    )
    assert response.status_code == 503
    assert "NVIDIA_API_KEY" in response.json()["detail"]


def test_cross_origin_registration_is_rejected_even_without_session(client):
    response = client.post(
        "/api/auth/register",
        json={"email": "cross-origin@example.test", "password": "a-long-password-123"},
        headers={"Origin": "https://attacker.example"},
    )
    assert response.status_code == 403
    assert response.text == "Origem da solicitação não permitida."
