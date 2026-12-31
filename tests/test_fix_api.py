from __future__ import annotations

from app import database
from app.fix_plans import FixPlan
from app.main import fix_plan_store, nemotron_service, settings, snapshot_store


def test_fix_plan_endpoint_returns_review_diff(signed_in, monkeypatch):
    client, user = signed_in["client"], signed_in["user"]
    monkeypatch.setattr(settings, "nvidia_api_key", "test-nvidia-key")
    files = {"app/example.py": "print('broken')\n"}
    snapshot_id = snapshot_store.put(
        "repo source context",
        {"full_name": "acme/demo", "html_url": "https://github.com/acme/demo", "default_branch": "main", "findings": []},
        files, "base-commit-sha", owner_id=user["id"], tree_paths=["app/example.py"],
    )

    async def fake_generate(messages):
        return {
            "summary": "Corrige a mensagem apresentada pelo exemplo.",
            "pull_request_title": "fix: correct example output",
            "pull_request_body": "Corrige a saída do exemplo e mantém o restante comportamento.",
            "changes": [{"path": "app/example.py", "reason": "A mensagem anterior estava incorreta.", "content": "print('fixed')\n"}],
        }

    monkeypatch.setattr(nemotron_service, "generate_fix_plan", fake_generate)
    response = client.post(
        "/api/fix/plan", json={"snapshot_id": snapshot_id, "instructions": "Corrija a mensagem apresentada pelo exemplo."},
        headers=signed_in["csrf"],
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["requires_human_approval"] is True
    assert payload["changes"][0]["path"] == "app/example.py"
    assert "-print('broken')" in payload["changes"][0]["diff"]
    assert payload["plan_id"]


def test_snapshot_and_plan_are_isolated_by_user(signed_in):
    client, user = signed_in["client"], signed_in["user"]
    plan = FixPlan.model_validate({
        "summary": "Ajuste seguro de comportamento para o exemplo.",
        "pull_request_title": "fix: correct example behavior",
        "pull_request_body": "Atualiza o código para corrigir o comportamento e manter a compatibilidade.",
        "changes": [{"path": "src/example.py", "reason": "O retorno estava errado.", "content": "def value():\n    return 42\n"}],
    })
    plan_id = fix_plan_store.put(plan, {"html_url": "https://github.com/acme/demo", "default_branch": "main"}, "base", owner_id=user["id"])
    client.post("/api/auth/logout", headers=signed_in["csrf"])
    from tests.conftest import register_user
    second_user = register_user(client)
    assert second_user["id"] != user["id"]
    assert fix_plan_store.get(plan_id, second_user["id"]) is None


def test_pull_request_uses_encrypted_per_user_github_token(signed_in, monkeypatch):
    client, user = signed_in["client"], signed_in["user"]
    plan = FixPlan.model_validate({
        "summary": "Corrige o retorno da função do exemplo.",
        "pull_request_title": "fix: correct example return",
        "pull_request_body": "Corrige o retorno da função e preserva o comportamento existente.",
        "changes": [{"path": "app/example.py", "reason": "O valor anterior estava incorreto.", "content": "def value():\n    return 42\n"}],
    })
    repository = {"full_name": "acme/demo", "html_url": "https://github.com/acme/demo", "default_branch": "main"}
    plan_id = fix_plan_store.put(plan, repository, "base-sha-test", owner_id=user["id"])
    token = "github_pat_" + "x" * 30
    database.save_github_credential(user["id"], token)
    captured = {}

    async def fake_create_pull_request(**kwargs):
        captured.update(kwargs)
        return {"number": 23, "html_url": "https://github.com/acme/demo/pull/23", "head_branch": "openbridge/fix/test", "changed_files": ["app/example.py"]}

    monkeypatch.setattr("app.main.github_service.create_pull_request", fake_create_pull_request)
    response = client.post("/api/fix/pull-request", json={"plan_id": plan_id}, headers=signed_in["csrf"])
    assert response.status_code == 200, response.text
    assert response.json()["number"] == 23
    assert captured["owner"] == "acme"
    assert captured["repo"] == "demo"
    assert captured["expected_base_sha"] == "base-sha-test"
    assert captured["token"] == token
    assert fix_plan_store.get(plan_id, user["id"]) is None
