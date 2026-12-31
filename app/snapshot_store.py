from __future__ import annotations

import secrets
import time


class SnapshotStore:
    """Short-lived in-memory repository context. GitHub credentials are never stored."""

    def __init__(self, ttl_seconds: int = 1800, max_items: int = 20):
        self.ttl_seconds = ttl_seconds
        self.max_items = max_items
        self._items: dict[str, dict] = {}

    def put(
        self,
        context: str,
        metadata: dict,
        files: dict[str, str] | None = None,
        base_sha: str | None = None,
    ) -> str:
        self._purge()
        snapshot_id = secrets.token_urlsafe(18)
        self._items[snapshot_id] = {
            "created_at": time.time(),
            "context": context,
            "metadata": metadata,
            "files": dict(files or {}),
            "base_sha": base_sha,
        }
        while len(self._items) > self.max_items:
            oldest = min(self._items, key=lambda key: self._items[key]["created_at"])
            self._items.pop(oldest, None)
        return snapshot_id

    def get(self, snapshot_id: str) -> tuple[str, dict] | None:
        details = self.get_details(snapshot_id)
        if details is None:
            return None
        return details["context"], details["metadata"]

    def get_details(self, snapshot_id: str) -> dict | None:
        self._purge()
        item = self._items.get(snapshot_id)
        if item is None:
            return None
        return {
            "context": item["context"],
            "metadata": item["metadata"],
            "files": dict(item["files"]),
            "base_sha": item["base_sha"],
        }

    def _purge(self) -> None:
        now = time.time()
        expired = [
            key for key, value in self._items.items()
            if now - value["created_at"] > self.ttl_seconds
        ]
        for key in expired:
            self._items.pop(key, None)
