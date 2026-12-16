"""SQLite-backed ActionLedger preventing accidental duplicate step execution."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime

from localdesk.core.contracts import ProposedAction
from localdesk.storage.database import Database


def compute_idempotency_key(task_id: str, step_index: int, action: ProposedAction) -> str:
    canonical = json.dumps(
        {
            "task_id": task_id,
            "step_index": step_index,
            "action_type": action.action_type.strip().lower(),
            "target": action.target,
            "params": action.params,
        },
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class ActionLedger:
    """Tracks DISPATCHED -> EXECUTED -> VERIFIED / FAILED across restarts/crashes."""

    def __init__(self, db: Database) -> None:
        self._db = db

    def get_status(self, key: str) -> str | None:
        row = self._db.fetchone(
            "SELECT status FROM action_ledger WHERE idempotency_key = ?",
            (key,),
        )
        return str(row["status"]) if row else None

    def mark(
        self,
        key: str,
        *,
        task_id: str,
        step_index: int,
        action_type: str,
        status: str,
    ) -> None:
        now = datetime.now(UTC).isoformat()
        self._db.execute(
            "INSERT INTO action_ledger "
            "(idempotency_key, task_id, step_index, action_type, status, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(idempotency_key) DO UPDATE SET "
            "status=excluded.status, updated_at=excluded.updated_at",
            (key, task_id, step_index, action_type, status, now),
        )
