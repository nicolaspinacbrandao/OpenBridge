"""Validation and short-lived storage for AI-generated source replacements."""
from __future__ import annotations

import secrets
import time
from pathlib import PurePosixPath

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .scanner import redact_secrets

MAX_CHANGES = 4
MAX_FILE_CHARS = 50_000
ALLOWED_SUFFIXES = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".kt", ".kts",
    ".gradle", ".xml", ".json", ".toml", ".yaml", ".yml", ".md",
    ".properties", ".html", ".css", ".scss", ".sh", ".sql", ".go",
    ".rs", ".c", ".h", ".cpp", ".hpp", ".cs", ".php", ".rb",
}
BLOCKED_PARTS = {
    ".git", ".github", ".env", "node_modules", "vendor", "dist", "build", "target",
    "secrets", "credentials", ".venv", "venv",
}
BLOCKED_PREFIXES = (".github/workflows/", ".github/actions/")


class ProposedChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(min_length=1, max_length=240)
    reason: str = Field(min_length=5, max_length=700)
    content: str = Field(min_length=1, max_length=MAX_FILE_CHARS)

    @field_validator("content")
    @classmethod
    def reject_null_bytes(cls, value: str) -> str:
        if "\x00" in value:
            raise ValueError("O conteúdo proposto contém bytes nulos.")
        return value

    @field_validator("path")
    @classmethod
    def validate_path_shape(cls, value: str) -> str:
        path = PurePosixPath(value)
        normalized = value.replace("\\", "/")
        parts = normalized.split("/")
        if (
            path.is_absolute() or normalized.startswith("/") or "\\" in value
            or any(part in {"", ".", ".."} for part in parts)
            or any(part.lower() in BLOCKED_PARTS or part.lower().startswith(".env.") for part in parts)
            or normalized.lower().startswith(BLOCKED_PREFIXES)
            or path.suffix.lower() not in ALLOWED_SUFFIXES
        ):
            raise ValueError("Caminho não permitido para correção automática.")
        return normalized


class FixPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: str = Field(min_length=10, max_length=1500)
    pull_request_title: str = Field(min_length=8, max_length=120)
    pull_request_body: str = Field(min_length=20, max_length=8000)
    changes: list[ProposedChange] = Field(min_length=1, max_length=MAX_CHANGES)

    @field_validator("pull_request_title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("O título do Pull Request não pode ficar vazio.")
        return value

    @field_validator("changes")
    @classmethod
    def unique_paths(cls, value: list[ProposedChange]) -> list[ProposedChange]:
        paths = [item.path for item in value]
        if len(paths) != len(set(paths)):
            raise ValueError("O plano contém caminhos duplicados.")
        return value


def validate_plan_against_snapshot(plan: FixPlan, files: dict[str, str]) -> FixPlan:
    for change in plan.changes:
        original = files.get(change.path)
        if original is None:
            raise ValueError(f"O arquivo {change.path} não fazia parte da análise atual.")
        if "[REDACTED" in original:
            raise ValueError(f"O arquivo {change.path} contém credenciais ocultadas e não pode ser alterado.")
        if change.content == original:
            raise ValueError(f"O modelo não propôs mudanças efetivas para {change.path}.")
        redacted, found_secret = redact_secrets(change.content)
        if found_secret:
            raise ValueError(f"A alteração proposta para {change.path} parece conter uma credencial.")
        change.content = redacted
    return plan


class FixPlanStore:
    """Temporary plans are isolated by account and never store GitHub tokens."""

    def __init__(self, ttl_seconds: int = 3600, max_items: int = 250):
        self.ttl_seconds = ttl_seconds
        self.max_items = max_items
        self._items: dict[str, dict] = {}

    def put(self, plan: FixPlan, repository: dict, base_sha: str, owner_id: str | None = None) -> str:
        self._purge()
        plan_id = secrets.token_urlsafe(24)
        self._items[plan_id] = {
            "created_at": time.time(), "owner_id": owner_id,
            "plan": plan, "repository": dict(repository), "base_sha": base_sha,
        }
        while len(self._items) > self.max_items:
            oldest = min(self._items, key=lambda key: self._items[key]["created_at"])
            self._items.pop(oldest, None)
        return plan_id

    def get(self, plan_id: str, owner_id: str | None = None) -> dict | None:
        self._purge()
        item = self._items.get(plan_id)
        if not item or (owner_id is not None and item.get("owner_id") != owner_id):
            return None
        return dict(item)

    def delete(self, plan_id: str) -> None:
        self._items.pop(plan_id, None)

    def _purge(self) -> None:
        now = time.time()
        for key in [k for k, v in self._items.items() if now - v["created_at"] > self.ttl_seconds]:
            self._items.pop(key, None)
