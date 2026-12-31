from __future__ import annotations

import asyncio
import json
import pytest

from app.project_factory import (
    FactoryRequest,
    GitHubProjectPublisher,
    build_project_files,
    build_prompt,
    safe_project_slug,
)
from app.github_service import GitHubServiceError
import app.project_factory as factory_module


def make_request(platform: str = "paper", **overrides):
    values = {
        "name": "SkyTools",
        "description": "Um projeto de teste para Minecraft com recursos configuráveis.",
        "platform": platform,
        "minecraft_version": "1.21.11",
        "java_version": 21,
        "visibility": "private",
    }
    values.update(overrides)
    return FactoryRequest.model_validate(values)


def make_payload(platform: str = "paper", name: str = "SkyTools"):
    package = f"com.openbridge.{safe_project_slug(name)}"
    main_class = "OpenBridgePlugin" if platform == "paper" else "OpenBridgeMod"
    suffix = "org.bukkit.plugin.java.JavaPlugin" if platform == "paper" else "net.fabricmc.api.ModInitializer"
    class_decl = (
        f"public final class {main_class} extends JavaPlugin {{\n"
        "    @Override public void onEnable() { getLogger().info(\"Enabled\"); }\n"
        "}\n"
        if platform == "paper"
        else f"public final class {main_class} implements ModInitializer {{\n"
        "    @Override public void onInitialize() { System.out.println(\"Enabled\"); }\n"
        "}\n"
    )
    return {
        "summary": "Projeto inicial com classe de entrada e estrutura básica.",
        "files": [{
            "path": f"src/main/java/{package.replace('.', '/')}/{main_class}.java",
            "content": f"package {package};\n\nimport {suffix};\n\n{class_decl}",
        }],
    }


def test_paper_project_contains_build_workflow_and_descriptor():
    request = make_request()
    files = build_project_files(request, make_payload())
    assert "build.gradle.kts" in files
    assert "src/main/resources/plugin.yml" in files
    assert ".github/workflows/build.yml" in files
    assert "paper-api:1.21.11-R0.1-SNAPSHOT" in files["build.gradle.kts"]
    assert "tasks.test" in files["build.gradle.kts"]
    assert "junit-jupiter" in files["build.gradle.kts"]
    assert "README.md" in files and ".gitignore" in files
    assert "actions/upload-artifact@v4" in files[".github/workflows/build.yml"]
    assert "gradle-version: '9.9.4'" in files[".github/workflows/build.yml"]
    assert "com.openbridge.skytools.OpenBridgePlugin" in files["src/main/resources/plugin.yml"]


def test_fabric_project_uses_live_recommendations_and_mod_metadata():
    request = make_request(platform="fabric")
    versions = {"loader": "0.20.1", "loom": "1.20", "fabric_api": "0.170.1+1.21.11", "yarn": "1.21.11+build.1"}
    files = build_project_files(request, make_payload(platform="fabric"), versions)
    metadata = json.loads(files["src/main/resources/fabric.mod.json"])
    assert metadata["id"] == "skytools"
    assert metadata["entrypoints"]["main"] == ["com.openbridge.skytools.OpenBridgeMod"]
    assert "net.fabricmc:yarn" in files["build.gradle.kts"]
    assert "loader_version=0.20.1" in files["gradle.properties"]
    assert ".github/workflows/build.yml" in files
    assert "tasks.test" in files["build.gradle.kts"]
    assert "README.md" in files and ".gitignore" in files


def test_fabric_supports_text_assets_and_java_unit_tests():
    request = make_request(platform="fabric")
    payload = make_payload(platform="fabric")
    f"com.openbridge.{safe_project_slug('SkyTools')}"
    payload["files"].extend([
        {"path": "src/main/resources/assets/skytools/lang/en_us.json", "content": '{"item.skytools.test":"Teste"}'},
        {"path": "src/test/java/ExampleTest.java", "content": "class ExampleTest {}"},
    ])
    versions = {"loader": "0.20.1", "loom": "1.20", "fabric_api": "0.170.1+1.21.11", "yarn": "1.21.11+build.1"}
    files = build_project_files(request, payload, versions)
    assert "src/main/resources/assets/skytools/lang/en_us.json" in files
    assert "src/test/java/ExampleTest.java" in files


def test_paper_26_api_uses_current_build_coordinate():
    request = make_request(minecraft_version="26.4.1", java_version=25)
    files = build_project_files(request, make_payload())
    assert "paper-api:26.4.1.build.+" in files["build.gradle.kts"]
    assert "JavaLanguageVersion.of(25)" in files["build.gradle.kts"]


def test_modern_fabric_project_omits_legacy_yarn_mappings():
    request = make_request(platform="fabric", minecraft_version="26.1.2", java_version=25)
    versions = {"loader": "0.20.1", "loom": "1.20", "fabric_api": "0.170.1+26.1.2"}
    files = build_project_files(request, make_payload(platform="fabric"), versions)
    assert "yarn_mappings" not in files["gradle.properties"]
    assert "mappings(\"net.fabricmc:yarn" not in files["build.gradle.kts"]
    assert 'id("net.fabricmc.fabric-loom")' in files["build.gradle.kts"]


def test_factory_rejects_path_traversal_and_secret_content():
    request = make_request()
    payload = make_payload()
    payload["files"][0]["path"] = "src/main/java/../../.env"
    with pytest.raises(ValueError, match="Caminho ou conteúdo inválido"):
        build_project_files(request, payload)

    payload = make_payload()
    payload["files"][0]["content"] += '\nString key = "github_pat_abcdefghijklmnopqrstuvwxyz123456";\n'
    with pytest.raises(ValueError, match="credencial"):
        build_project_files(request, payload)


def test_factory_requires_the_main_entrypoint_and_expected_package():
    request = make_request()
    payload = make_payload()
    payload["files"][0]["content"] = "public class Other {}"
    with pytest.raises(ValueError, match="package obrigatório"):
        build_project_files(request, payload)

    payload = make_payload()
    payload["files"] = []
    with pytest.raises(ValueError, match="entre 1 e"):
        build_project_files(request, payload)


def test_factory_validates_java_for_modern_minecraft():
    request = make_request(minecraft_version="26.1.2", java_version=21)
    with pytest.raises(ValueError, match="Java 25"):
        build_project_files(request, make_payload())


def test_factory_prompt_identifies_selected_platform_and_required_class():
    messages = build_prompt(make_request(platform="fabric"))
    prompt = "\n".join(message["content"] for message in messages)
    assert "ModInitializer" in prompt
    assert "OpenBridgeMod.java" in prompt


class FakeResponse:
    def __init__(self, status_code: int, payload: dict | None = None):
        self.status_code = status_code
        self._payload = payload or {}
        self.content = json.dumps(self._payload).encode() if payload is not None else b""

    def json(self):
        return self._payload


class FakeAsyncClient:
    requests = []

    def __init__(self, **kwargs):
        self.headers = kwargs.get("headers", {})

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, url, json=None):
        self.requests.append(("POST", url, json))
        return FakeResponse(201, {
            "name": "SkyTools", "html_url": "https://github.com/tester/SkyTools",
            "default_branch": "main", "owner": {"login": "tester"},
        })

    async def request(self, method, url, json=None):
        self.requests.append((method, url, json))
        if url.endswith("git/ref/heads/main"):
            return FakeResponse(200, {"object": {"sha": "base-sha"}})
        if url.endswith("git/commits/base-sha"):
            return FakeResponse(200, {"tree": {"sha": "base-tree"}})
        if url.endswith("git/blobs"):
            return FakeResponse(201, {"sha": f"blob-{len(self.requests)}"})
        if url.endswith("git/trees"):
            return FakeResponse(201, {"sha": "new-tree"})
        if url.endswith("git/commits"):
            return FakeResponse(201, {"sha": "new-commit"})
        if url.endswith("git/refs/heads/main") and method == "PATCH":
            return FakeResponse(200, {})
        raise AssertionError(f"Unexpected request {method} {url}")


def test_publisher_creates_repo_and_commits_all_files(monkeypatch):
    FakeAsyncClient.requests = []
    monkeypatch.setattr(factory_module.httpx, "AsyncClient", FakeAsyncClient)
    request = make_request()
    files = {"README.md": "# Project\n", ".github/workflows/build.yml": "name: build\n"}
    result = asyncio.run(GitHubProjectPublisher().create("github_pat_" + "x" * 40, request, files))
    assert result["repository"] == "tester/SkyTools"
    assert result["actions_url"].endswith("/actions")
    assert result["files_created"] == 2
    assert any(method == "PATCH" and url.endswith("git/refs/heads/main") for method, url, _ in FakeAsyncClient.requests)
    posted = next(payload for method, url, payload in FakeAsyncClient.requests if method == "POST" and url.endswith("/user/repos"))
    assert posted["private"] is True


def test_publisher_explains_missing_github_permissions(monkeypatch):
    class DeniedClient(FakeAsyncClient):
        async def post(self, url, json=None):
            return FakeResponse(403, {"message": "forbidden"})

    monkeypatch.setattr(factory_module.httpx, "AsyncClient", DeniedClient)
    with pytest.raises(GitHubServiceError, match="Repository creation"):
        asyncio.run(GitHubProjectPublisher().create("github_pat_" + "x" * 40, make_request(), {"a": "b"}))


def test_factory_api_creates_private_repository_for_signed_in_user(signed_in, monkeypatch):
    import app.main as main_module
    from app import database

    client = signed_in["client"]
    user = signed_in["user"]
    database.save_github_credential(user["id"], "github_pat_" + "z" * 40)
    monkeypatch.setattr(main_module.settings, "nvidia_api_key", "test-nvidia-key")

    async def fake_generate(messages):
        return make_payload(name="FactoryAPI")

    async def fake_create(token, request, files):
        assert token.startswith("github_pat_")
        assert "build.gradle.kts" in files
        assert ".github/workflows/build.yml" in files
        return {
            "repository": "tester/FactoryAPI",
            "html_url": "https://github.com/tester/FactoryAPI",
            "default_branch": "main",
            "private": True,
            "actions_url": "https://github.com/tester/FactoryAPI/actions",
            "files_created": len(files),
            "build_workflow": ".github/workflows/build.yml",
        }

    monkeypatch.setattr(main_module.nemotron_service, "generate_fix_plan", fake_generate)
    monkeypatch.setattr(main_module.project_factory_publisher, "create", fake_create)
    response = client.post("/api/factory/create", headers=signed_in["csrf"], json={
        "name": "FactoryAPI",
        "description": "Cria um plugin Paper de exemplo para validar a rota.",
        "platform": "paper",
        "minecraft_version": "1.21.11",
        "java_version": 21,
        "visibility": "private",
    })
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["repository"] == "tester/FactoryAPI"
    assert data["actions_url"].endswith("/actions")
    assert data["visibility"] == "Privado"
