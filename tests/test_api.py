from fastapi.testclient import TestClient

from app.main import app, settings


def test_health_and_frontend_routes():
    client = TestClient(app)
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["model"] == "nvidia/nemotron-3-ultra-550b-a55b"
    assert client.get("/").status_code == 200
    assert client.get("/static/app.js").status_code == 200


def test_api_access_token_gate(monkeypatch):
    monkeypatch.setattr(settings, "openbridge_access_token", "unit-test-access")
    monkeypatch.setattr(settings, "nvidia_api_key", "")
    client = TestClient(app)
    payload = {"repository_url": "https://github.com/octocat/Hello-World"}
    assert client.post("/api/analyze", json=payload).status_code == 401
    authorized = client.post(
        "/api/analyze",
        json=payload,
        headers={"X-OpenBridge-Token": "unit-test-access"},
    )
    assert authorized.status_code == 503
    assert authorized.json()["detail"] == "NVIDIA_API_KEY não configurada no servidor."
