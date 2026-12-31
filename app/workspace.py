"""Bounded workspace operations and safe GitHub PR publishing."""
from __future__ import annotations

import base64
import secrets
import time
from datetime import datetime, timezone
from pathlib import PurePosixPath
from typing import Literal
from urllib.parse import quote

import httpx
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .config import Settings
from .github_service import GitHubServiceError, parse_github_repository_url
from .scanner import redact_secrets

MAX_OPERATIONS = 8
MAX_CONTENT_CHARS = 50_000
MAX_FOLDER_DELETE_FILES = 20
ALLOWED_SUFFIXES = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".kt", ".kts",
    ".gradle", ".xml", ".json", ".toml", ".yaml", ".yml", ".md",
    ".properties", ".html", ".css", ".scss", ".sh", ".sql", ".go",
    ".rs", ".c", ".h", ".cpp", ".hpp", ".cs", ".php", ".rb",
    ".txt", ".cfg", ".ini", ".mjs", ".cjs", ".bat", ".ps1",
}
ALLOWED_FILENAMES = {"dockerfile", "makefile", "justfile", "gradlew", "mvnw", "readme", "license", ".gitignore", ".editorconfig"}
BLOCKED_PARTS = {
    ".git", ".github", ".env", "node_modules", "vendor", "dist", "build", "target",
    "secrets", "credentials", "credentials.json", "secrets.json", "service-account.json",
    "id_rsa", "id_ed25519", ".venv", "venv", "__pycache__",
}
PROTECTED_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".jks", ".keystore"}


class FileOperation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["create", "update", "delete", "mkdir", "rmdir"]
    path: str = Field(min_length=1, max_length=240)
    reason: str = Field(min_length=5, max_length=700)
    content: str | None = Field(default=None, max_length=MAX_CONTENT_CHARS)

    @field_validator("path")
    @classmethod
    def validate_path(cls, value: str) -> str:
        normalized = value.replace("\\", "/")
        path = PurePosixPath(normalized)
        parts = normalized.split("/")
        if (
            path.is_absolute() or normalized.startswith("/") or "\\" in value
            or any(part in {"", ".", ".."} for part in parts)
            or any(part.lower() in BLOCKED_PARTS or part.lower().startswith(".env.") for part in parts)
        ):
            raise ValueError("Caminho protegido ou inválido.")
        return normalized

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str | None) -> str | None:
        if value is not None and "\x00" in value:
            raise ValueError("O conteúdo contém bytes nulos.")
        return value


class WorkspacePlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: str = Field(min_length=10, max_length=1500)
    pull_request_title: str = Field(min_length=8, max_length=120)
    pull_request_body: str = Field(min_length=20, max_length=8000)
    operations: list[FileOperation] = Field(min_length=1, max_length=MAX_OPERATIONS)

    @field_validator("operations")
    @classmethod
    def unique_operations(cls, value: list[FileOperation]) -> list[FileOperation]:
        paths = [item.path.lower() for item in value]
        if len(paths) != len(set(paths)):
            raise ValueError("O plano contém mais de uma operação para o mesmo caminho.")
        return value


def validate_workspace_plan(
    plan: WorkspacePlan,
    files: dict[str, str],
    tree_paths: list[str],
    tree_truncated: bool = False,
) -> WorkspacePlan:
    known = set(tree_paths)
    folder_removals = [op.path.rstrip("/") for op in plan.operations if op.action == "rmdir"]
    for removed_folder in folder_removals:
        for other in plan.operations:
            if other.path != removed_folder and other.path.startswith(removed_folder + "/"):
                raise ValueError(
                    f"O plano tenta remover {removed_folder} e também alterar {other.path}; divida essas operações em propostas separadas."
                )
    for operation in plan.operations:
        path = operation.path
        suffix = PurePosixPath(path).suffix.lower()
        basename = PurePosixPath(path).name.lower()
        if operation.action in {"create", "update"} and suffix not in ALLOWED_SUFFIXES and basename not in ALLOWED_FILENAMES:
            raise ValueError(f"Tipo de arquivo não permitido para criação/edição: {path}")
        if operation.action in {"mkdir", "rmdir"} and len(path.split("/")) < 2:
            raise ValueError("Pastas devem ficar dentro do projeto; a raiz não pode ser removida.")
        if operation.action not in {"create", "update"} and operation.content is not None:
            raise ValueError(f"A operação {operation.action} não deve incluir conteúdo de arquivo.")
        if tree_truncated and operation.action in {"create", "mkdir", "rmdir"}:
            raise ValueError(
                f"A árvore do repositório foi truncada; não é seguro confirmar a existência ou remover todo o conteúdo de {path}. Faça a análise com uma árvore completa."
            )
        if operation.action == "create":
            if path in known:
                raise ValueError(f"O arquivo {path} já existe. Use update para alterá-lo.")
            if not operation.content:
                raise ValueError(f"A criação de {path} precisa incluir conteúdo.")
        elif operation.action == "update":
            if path not in files:
                raise ValueError(f"{path} não foi carregado na análise. Faça uma análise atualizada antes de editá-lo.")
            if "[REDACTED" in files[path]:
                raise ValueError(f"{path} contém um valor sensível ocultado e não pode ser substituído automaticamente.")
            if not operation.content:
                raise ValueError(f"A atualização de {path} precisa incluir conteúdo.")
            if operation.content == files[path]:
                raise ValueError(f"A operação para {path} não altera o conteúdo.")
        elif operation.action == "delete":
            if path not in known:
                raise ValueError(f"O arquivo {path} não existe na árvore analisada.")
        elif operation.action == "mkdir":
            if any(item == path or item.startswith(path + "/") for item in known):
                raise ValueError(f"A pasta {path} já existe.")
        elif operation.action == "rmdir":
            matches = [item for item in known if item.startswith(path + "/")]
            if not matches:
                raise ValueError(f"A pasta {path} não existe ou está vazia.")
            if len(matches) > MAX_FOLDER_DELETE_FILES:
                raise ValueError(
                    f"A pasta {path} contém {len(matches)} arquivos; o limite seguro por operação é {MAX_FOLDER_DELETE_FILES}."
                )
            protected_names = {
                ".git", ".github", ".env", ".env.local", ".env.production",
                "secrets", "credentials", "id_rsa", "id_ed25519",
                "node_modules", "vendor", "build", "dist", "target", ".venv", "venv",
            }
            for existing in matches:
                parts = [part.lower() for part in existing.split("/")]
                if any(part in protected_names or part.startswith(".env.") for part in parts) or PurePosixPath(existing).suffix.lower() in PROTECTED_SUFFIXES:
                    raise ValueError(
                        f"A pasta {path} contém arquivos ou diretórios protegidos; a remoção foi bloqueada."
                    )
        if operation.content:
            redacted, has_secret = redact_secrets(operation.content)
            if has_secret:
                raise ValueError(f"O conteúdo proposto para {path} parece conter uma credencial e foi bloqueado.")
            operation.content = redacted
    return plan


class WorkspacePlanStore:
    def __init__(self, ttl_seconds: int = 3600, max_items: int = 250):
        self.ttl_seconds = ttl_seconds
        self.max_items = max_items
        self._items: dict[str, dict] = {}

    def put(self, plan: WorkspacePlan, repository: dict, base_sha: str, tree_paths: list[str], owner_id: str) -> str:
        self._purge()
        plan_id = secrets.token_urlsafe(24)
        self._items[plan_id] = {
            "created_at": time.time(), "owner_id": owner_id, "plan": plan,
            "repository": dict(repository), "base_sha": base_sha, "tree_paths": list(tree_paths),
        }
        while len(self._items) > self.max_items:
            oldest = min(self._items, key=lambda key: self._items[key]["created_at"])
            self._items.pop(oldest, None)
        return plan_id

    def get(self, plan_id: str, owner_id: str) -> dict | None:
        self._purge()
        item = self._items.get(plan_id)
        if not item or item["owner_id"] != owner_id:
            return None
        return dict(item)

    def delete(self, plan_id: str) -> None:
        self._items.pop(plan_id, None)

    def _purge(self) -> None:
        now = time.time()
        for key in [k for k, v in self._items.items() if now - v["created_at"] > self.ttl_seconds]:
            self._items.pop(key, None)


async def publish_workspace_pr(
    settings: Settings,
    repository: dict,
    expected_base_sha: str,
    plan: WorkspacePlan,
    tree_paths: list[str],
    token: str,
) -> dict:
    if not token or len(token.strip()) < 20:
        raise GitHubServiceError("Conecte sua conta GitHub com um token Fine-grained de escrita.")
    owner, repo = parse_github_repository_url(repository["html_url"])
    api_repo = f"{settings.github_api_base}/repos/{quote(owner, safe='')}/{quote(repo, safe='')}"
    headers = {
        "Accept": "application/vnd.github+json", "Authorization": f"Bearer {token.strip()}",
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "OpenBridge/0.4.0",
    }
    async with httpx.AsyncClient(timeout=httpx.Timeout(60, connect=12), headers=headers) as client:
        async def call(method: str, path: str, payload: dict | None = None) -> dict:
            response = await client.request(method, f"{api_repo}/{path.lstrip('/')}", json=payload)
            if response.status_code >= 400:
                if response.status_code in (401, 403):
                    raise GitHubServiceError("GitHub recusou o token ou as permissões. Verifique Contents e Pull requests.")
                if response.status_code == 404:
                    raise GitHubServiceError("Repositório ou branch não encontrado, ou sem acesso do token.")
                raise GitHubServiceError(f"GitHub retornou HTTP {response.status_code} durante a publicação.")
            return response.json() if response.content else {}

        base_branch = repository["default_branch"]
        ref = await call("GET", f"git/ref/heads/{quote(base_branch, safe='')}")
        if ref.get("object", {}).get("sha") != expected_base_sha:
            raise GitHubServiceError("A branch principal mudou desde a análise. Analise novamente antes de publicar.")
        commit = await call("GET", f"git/commits/{quote(expected_base_sha, safe='')}")
        base_tree = commit.get("tree", {}).get("sha")
        if not base_tree:
            raise GitHubServiceError("Não foi possível identificar a árvore do commit-base.")

        entries: dict[str, dict] = {}
        known_paths = set(tree_paths)
        for operation in plan.operations:
            action, path = operation.action, operation.path
            if action in {"create", "update"}:
                content = (operation.content or "").encode("utf-8")
                blob = await call("POST", "git/blobs", {
                    "content": base64.b64encode(content).decode("ascii"), "encoding": "base64",
                })
                entries[path] = {"path": path, "mode": "100644", "type": "blob", "sha": blob["sha"]}
            elif action == "mkdir":
                marker_path = path.rstrip("/") + "/.gitkeep"
                blob = await call("POST", "git/blobs", {
                    "content": "Diretório criado pelo OpenBridge.\n", "encoding": "utf-8",
                })
                entries[marker_path] = {"path": marker_path, "mode": "100644", "type": "blob", "sha": blob["sha"]}
            elif action == "delete":
                entries[path] = {"path": path, "mode": "100644", "type": "blob", "sha": None}
            elif action == "rmdir":
                for existing in known_paths:
                    if existing.startswith(path.rstrip("/") + "/"):
                        entries[existing] = {"path": existing, "mode": "100644", "type": "blob", "sha": None}
                marker = path.rstrip("/") + "/.gitkeep"
                if marker in known_paths:
                    entries[marker] = {"path": marker, "mode": "100644", "type": "blob", "sha": None}

        tree_response = await call("POST", "git/trees", {
            "base_tree": base_tree, "tree": list(entries.values()),
        })
        new_commit = await call("POST", "git/commits", {
            "message": "chore: apply supervised OpenBridge workspace operations",
            "tree": tree_response["sha"], "parents": [expected_base_sha],
        })
        branch_name = "openbridge/workspace/" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(3)
        await call("POST", "git/refs", {"ref": f"refs/heads/{branch_name}", "sha": new_commit["sha"]})
        try:
            latest = await call("GET", f"git/ref/heads/{quote(base_branch, safe='')}")
            if latest.get("object", {}).get("sha") != expected_base_sha:
                raise GitHubServiceError("A branch principal mudou durante a publicação; a branch temporária foi removida.")
            pr_body = plan.pull_request_body.rstrip() + (
                "\n\n---\nOperações propostas pelo OpenBridge e geradas por IA. "
                "Revise todos os arquivos e os checks antes de fazer merge."
            )
            pull = await call("POST", "pulls", {
                "title": plan.pull_request_title[:120], "head": branch_name,
                "base": base_branch, "body": pr_body[:8000], "draft": False,
            })
        except Exception:
            try:
                await client.delete(f"{api_repo}/git/refs/heads/{quote(branch_name, safe='')}")
            except Exception:
                pass
            raise
        return {
            "number": pull.get("number"), "html_url": pull.get("html_url"),
            "title": pull.get("title", plan.pull_request_title), "head_branch": branch_name,
            "base_branch": base_branch, "commit_sha": new_commit["sha"],
            "operations": [{"action": x.action, "path": x.path} for x in plan.operations],
        }
