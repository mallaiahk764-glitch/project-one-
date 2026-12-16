"""Crash/interrupt checkpointing & safe-resume inspection (never auto-resumes)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from localdesk.core.contracts import ProposedAction
from localdesk.storage.database import Database

INTERRUPTED_STATUSES = ("EXECUTING", "PAUSED", "AWAITING_APPROVAL", "VERIFYING", "RECOVERING")


class RecoveryCheckpointer:
    def __init__(self, db: Database) -> None:
        self._db = db

    def save(
        self,
        task_id: str,
        *,
        goal: str,
        next_step_index: int,
        remaining_steps: list[ProposedAction],
        active_window_title: str = "",
        reason: str = "step_boundary",
    ) -> None:
        payload = {
            "task_id": task_id,
            "goal": goal,
            "next_step_index": next_step_index,
            "remaining_steps": [s.model_dump() for s in remaining_steps],
            "active_window_title": active_window_title,
            "reason": reason,
        }
        self._db.execute(
            "INSERT INTO task_checkpoints (task_id, state_json, created_at) VALUES (?, ?, ?)",
            (task_id, json.dumps(payload, ensure_ascii=False), datetime.now(UTC).isoformat()),
        )

    def find_interrupted_tasks(self) -> list[dict[str, Any]]:
        placeholders = ",".join("?" for _ in INTERRUPTED_STATUSES)
        rows = self._db.fetchall(
            f"SELECT * FROM tasks WHERE status IN ({placeholders}) ORDER BY updated_at DESC",  # noqa: S608
            INTERRUPTED_STATUSES,
        )
        results: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            cp = self._db.fetchone(
                "SELECT state_json, created_at FROM task_checkpoints "
                "WHERE task_id = ? ORDER BY id DESC LIMIT 1",
                (item["task_id"],),
            )
            item["checkpoint"] = json.loads(str(cp["state_json"])) if cp else None
            results.append(item)
        return results

    def mark_discarded(self, task_id: str) -> None:
        self._db.execute(
            "UPDATE tasks SET status = 'CANCELLED', summary = 'Discarded by user after interrupt', "
            "updated_at = ? WHERE task_id = ?",
            (datetime.now(UTC).isoformat(), task_id),
        )
