from fastapi.testclient import TestClient

import app.main as main_module


def test_fix_plan_endpoint_returns_review_diff(monkeypatch):
    monkeypatch.setattr(main_module.settings, "nvidia_api_key", "test-nvidia-key")
    files = {"app/example.py": "print('broken')\n"}
    snapshot_id = main_module.snapshot_store.put(
        "repo source context",
        {
            "full_name": "acme/demo",
            "html_url": "https://github.com/acme/demo",
            "default_branch": "main",
            "findings": [],
        },
        files,
        "base-commit-sha",
    )

    async def fake_generate(messages):
        return {
            "summary": "Corrige a mensagem apresentada pelo exemplo.",
            "pull_request_title": "fix: correct example output",
            "pull_request_body": "Corrige a saída do exemplo e mantém o restante comportamento.",
            "changes": [{
                "path": "app/example.py",
                "reason": "A mensagem anterior estava incorreta.",
                "content": "print('fixed')\n",
            }],
        }

    monkeypatch.setattr(main_module.nemotron_service, "generate_fix_plan", fake_generate)
    client = TestClient(main_module.app)
    response = client.post("/api/fix/plan", json={
        "snapshot_id": snapshot_id,
        "instructions": "Corrija a mensagem apresentada pelo exemplo.",
    })
    assert response.status_code == 200
    payload = response.json()
    assert payload["requires_human_approval"] is True
    assert payload["changes"][0]["path"] == "app/example.py"
    assert "-print('broken')" in payload["changes"][0]["diff"]
    assert payload["plan_id"]


def test_fix_plan_requires_valid_snapshot():
    client = TestClient(main_module.app)
    response = client.post("/api/fix/plan", json={
        "snapshot_id": "missing-snapshot-id",
        "instructions": "Fix this source file please",
    })
    assert response.status_code == 503 or response.status_code == 404


def test_pull_request_endpoint_uses_stored_plan_and_token(monkeypatch):
    from app.fix_plans import FixPlan

    plan = FixPlan.model_validate({
        "summary": "Corrige o retorno da função do exemplo.",
        "pull_request_title": "fix: correct example return",
        "pull_request_body": "Corrige o retorno da função e preserva o comportamento existente.",
        "changes": [{
            "path": "app/example.py",
            "reason": "O valor anterior estava incorreto.",
            "content": "def value():\n    return 42\n",
        }],
    })
    repository = {
        "full_name": "acme/demo",
        "html_url": "https://github.com/acme/demo",
        "default_branch": "main",
    }
    plan_id = main_module.fix_plan_store.put(plan, repository, "base-sha-test")
    captured = {}

    async def fake_create_pull_request(**kwargs):
        captured.update(kwargs)
        return {
            "number": 23,
            "html_url": "https://github.com/acme/demo/pull/23",
            "head_branch": "openbridge/fix/test",
            "changed_files": ["app/example.py"],
        }

    monkeypatch.setattr(main_module.github_service, "create_pull_request", fake_create_pull_request)
    client = TestClient(main_module.app)
    response = client.post("/api/fix/pull-request", json={
        "plan_id": plan_id,
        "github_token": "github_pat_" + "x" * 30,
    })
    assert response.status_code == 200
    assert response.json()["number"] == 23
    assert captured["owner"] == "acme"
    assert captured["repo"] == "demo"
    assert captured["expected_base_sha"] == "base-sha-test"
    assert captured["token"].startswith("github_pat_")
    assert main_module.fix_plan_store.get(plan_id) is None
