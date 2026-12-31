from __future__ import annotations

import secrets
import time


class SnapshotStore:
    """Short-lived, user-scoped repository context. GitHub credentials are never stored."""

    def __init__(self, ttl_seconds: int = 3600, max_items: int = 250):
        self.ttl_seconds = ttl_seconds
        self.max_items = max_items
        self._items: dict[str, dict] = {}

    def put(
        self,
        context: str,
        metadata: dict,
        files: dict[str, str] | None = None,
        base_sha: str | None = None,
        owner_id: str | None = None,
        tree_paths: list[str] | None = None,
    ) -> str:
        self._purge()
        snapshot_id = secrets.token_urlsafe(24)
        self._items[snapshot_id] = {
            "created_at": time.time(), "owner_id": owner_id,
            "context": context, "metadata": metadata,
            "files": dict(files or {}), "base_sha": base_sha,
            "tree_paths": list(tree_paths or []),
        }
        while len(self._items) > self.max_items:
            oldest = min(self._items, key=lambda key: self._items[key]["created_at"])
            self._items.pop(oldest, None)
        return snapshot_id

    def get(self, snapshot_id: str, owner_id: str | None = None) -> tuple[str, dict] | None:
        details = self.get_details(snapshot_id, owner_id)
        if details is None:
            return None
        return details["context"], details["metadata"]

    def get_details(self, snapshot_id: str, owner_id: str | None = None) -> dict | None:
        self._purge()
        item = self._items.get(snapshot_id)
        if item is None or (owner_id is not None and item.get("owner_id") != owner_id):
            return None
        return {
            "context": item["context"], "metadata": item["metadata"],
            "files": dict(item["files"]), "base_sha": item["base_sha"],
            "tree_paths": list(item.get("tree_paths", [])),
            "owner_id": item.get("owner_id"),
        }

    def _purge(self) -> None:
        now = time.time()
        expired = [key for key, value in self._items.items() if now - value["created_at"] > self.ttl_seconds]
        for key in expired:
            self._items.pop(key, None)
