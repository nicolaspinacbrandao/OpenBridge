import asyncio
import json
from types import SimpleNamespace

import pytest

import app.github_service as github_module
from app.github_service import GitHubService, GitHubServiceError


class FakeResponse:
    def __init__(self, status_code, payload=None):
        self.status_code = status_code
        self._payload = payload or {}
        self.content = json.dumps(self._payload).encode("utf-8") if payload is not None else b""

    def json(self):
        return self._payload


class FakeAsyncClient:
    requests = []
    moved_base = False

    def __init__(self, **kwargs):
        self.headers = kwargs.get("headers", {})

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def request(self, method, url, json=None):
        self.requests.append((method, url, json))
        if url.endswith("git/ref/heads/main"):
            sha = "changed-sha" if self.moved_base else "base-sha"
            return FakeResponse(200, {"object": {"sha": sha}})
        if url.endswith("git/commits/base-sha"):
            return FakeResponse(200, {"tree": {"sha": "base-tree"}})
        if url.endswith("git/blobs"):
            return FakeResponse(201, {"sha": "blob-sha"})
        if url.endswith("git/trees"):
            return FakeResponse(201, {"sha": "new-tree"})
        if url.endswith("git/commits"):
            return FakeResponse(201, {"sha": "new-commit"})
        if url.endswith("git/refs"):
            return FakeResponse(201, {})
        if url.endswith("/pulls"):
            return FakeResponse(201, {
                "number": 17,
                "html_url": "https://github.com/acme/demo/pull/17",
                "title": "fix: demo",
            })
        if method == "DELETE":
            return FakeResponse(204)
        raise AssertionError(f"Unexpected request: {method} {url}")


def test_creates_branch_and_pull_request(monkeypatch):
    FakeAsyncClient.requests = []
    FakeAsyncClient.moved_base = False
    monkeypatch.setattr(github_module.httpx, "AsyncClient", FakeAsyncClient)
    service = GitHubService(SimpleNamespace(github_api_base="https://api.github.com"))

    result = asyncio.run(service.create_pull_request(
        owner="acme",
        repo="demo",
        base_branch="main",
        expected_base_sha="base-sha",
        title="fix: demo",
        body="Fixes the reported issue.",
        changes=[{"path": "app/example.py", "content": "print('fixed')\n"}],
        token="github_pat_" + "x" * 30,
    ))

    assert result["number"] == 17
    assert result["head_branch"].startswith("openbridge/fix/")
    assert result["changed_files"] == ["app/example.py"]
    assert any(item[0] == "POST" and item[1].endswith("/pulls") for item in FakeAsyncClient.requests)


def test_refuses_pull_request_if_default_branch_moved(monkeypatch):
    FakeAsyncClient.requests = []
    FakeAsyncClient.moved_base = True
    monkeypatch.setattr(github_module.httpx, "AsyncClient", FakeAsyncClient)
    service = GitHubService(SimpleNamespace(github_api_base="https://api.github.com"))

    with pytest.raises(GitHubServiceError, match="mudou desde a análise"):
        asyncio.run(service.create_pull_request(
            owner="acme",
            repo="demo",
            base_branch="main",
            expected_base_sha="base-sha",
            title="fix: demo",
            body="Fixes the reported issue.",
            changes=[{"path": "app/example.py", "content": "print('fixed')\n"}],
            token="github_pat_" + "x" * 30,
        ))
    assert len(FakeAsyncClient.requests) == 1
