"""Task history query and one-click history/cache purge service."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from localdesk.security.privacy import PrivacyGuard
from localdesk.storage.database import Database
from localdesk.storage.repositories import MessageRepo, TaskRepo


class HistoryService:
    def __init__(self, db: Database, tasks: TaskRepo, messages: MessageRepo) -> None:
        self._db = db
        self._tasks = tasks
        self._messages = messages

    def recent_tasks(self, limit: int = 50) -> list[dict[str, Any]]:
        return self._tasks.list_recent(limit=limit)

    def recent_messages(self, limit: int = 100) -> list[dict[str, Any]]:
        return self._messages.list_recent(limit=limit)

    def purge_history_and_cache(self, cache_dir: Path, tmp_dir: Path) -> dict[str, int]:
        """Clear mutable task/message history and cached files while preserving audit chain."""
        with self._db.lock:
            cur_msg = self._db.execute("DELETE FROM messages")
            cur_tasks = self._db.execute("DELETE FROM tasks")
            deleted_msgs = int(cur_msg.rowcount or 0)
            deleted_tasks = int(cur_tasks.rowcount or 0)
        removed_cache = PrivacyGuard.wipe_directory(cache_dir)
        removed_tmp = PrivacyGuard.wipe_directory(tmp_dir)
        return {
            "messages_deleted": deleted_msgs,
            "tasks_deleted": deleted_tasks,
            "cache_entries_removed": removed_cache,
            "tmp_entries_removed": removed_tmp,
        }
