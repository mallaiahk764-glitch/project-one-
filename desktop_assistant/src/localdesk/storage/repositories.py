"""Parameterized SQLite repositories with secret scrubbing & audit hash chaining."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from localdesk.core.logging import scrub_obj, scrub_secrets
from localdesk.storage.database import Database

GENESIS_HASH = "0" * 64


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def compute_audit_hash(
    prev_hash: str,
    ts_utc: str,
    event_type: str,
    actor: str,
    payload_json: str,
) -> str:
    digest = hashlib.sha256()
    digest.update(f"{prev_hash}|{ts_utc}|{event_type}|{actor}|{payload_json}".encode())
    return digest.hexdigest()


class SettingsRepo:
    def __init__(self, db: Database) -> None:
        self._db = db

    def get(self, key: str, default: Any = None) -> Any:
        row = self._db.fetchone("SELECT value_json FROM settings WHERE key = ?", (key,))
        if row is None:
            return default
        return json.loads(str(row["value_json"]))

    def set(self, key: str, value: Any, *, schema_version: int = 1) -> None:
        serialized = json.dumps(scrub_obj(value), ensure_ascii=False, sort_keys=True)
        self._db.execute(
            "INSERT INTO settings (key, value_json, schema_version, updated_at) "
            "VALUES (?, ?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, "
            "schema_version=excluded.schema_version, updated_at=excluded.updated_at",
            (key, serialized, schema_version, _now_iso()),
        )

    def all_items(self) -> dict[str, Any]:
        rows = self._db.fetchall("SELECT key, value_json FROM settings ORDER BY key ASC")
        return {str(r["key"]): json.loads(str(r["value_json"])) for r in rows}


class TaskRepo:
    def __init__(self, db: Database) -> None:
        self._db = db

    def create(self, goal: str, *, status: str = "PENDING", task_id: str | None = None) -> str:
        tid = task_id or uuid4().hex
        now = _now_iso()
        self._db.execute(
            "INSERT INTO tasks (task_id, goal, status, summary, created_at, updated_at) "
            "VALUES (?, ?, ?, '', ?, ?)",
            (tid, scrub_secrets(goal), status, now, now),
        )
        return tid

    def update_status(self, task_id: str, status: str, summary: str | None = None) -> None:
        now = _now_iso()
        if summary is None:
            self._db.execute(
                "UPDATE tasks SET status = ?, updated_at = ? WHERE task_id = ?",
                (status, now, task_id),
            )
        else:
            self._db.execute(
                "UPDATE tasks SET status = ?, summary = ?, updated_at = ? WHERE task_id = ?",
                (status, scrub_secrets(summary), now, task_id),
            )

    def get(self, task_id: str) -> dict[str, Any] | None:
        row = self._db.fetchone("SELECT * FROM tasks WHERE task_id = ?", (task_id,))
        return dict(row) if row else None

    def list_recent(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self._db.fetchall(
            "SELECT * FROM tasks ORDER BY updated_at DESC LIMIT ?",
            (int(limit),),
        )
        return [dict(r) for r in rows]


class AuditRepo:
    """Append-only SHA-256 hash-chained audit trail."""

    def __init__(self, db: Database) -> None:
        self._db = db

    def append(self, event_type: str, actor: str, payload: dict[str, Any]) -> str:
        ts_utc = _now_iso()
        payload_json = json.dumps(scrub_obj(payload), ensure_ascii=False, sort_keys=True)
        with self._db.lock:
            prev_row = self._db.fetchone(
                "SELECT row_hash FROM audit_events ORDER BY id DESC LIMIT 1"
            )
            prev_hash = str(prev_row["row_hash"]) if prev_row else GENESIS_HASH
            row_hash = compute_audit_hash(prev_hash, ts_utc, event_type, actor, payload_json)
            self._db.execute(
                "INSERT INTO audit_events "
                "(ts_utc, event_type, actor, payload_json, prev_hash, row_hash) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (ts_utc, event_type, actor, payload_json, prev_hash, row_hash),
            )
            return row_hash

    def list_recent(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self._db.fetchall(
            "SELECT * FROM audit_events ORDER BY id DESC LIMIT ?",
            (int(limit),),
        )
        return [dict(r) for r in rows]

    def verify_chain(self) -> tuple[bool, int, str | None]:
        """Recompute the full audit hash chain to detect tampering or row deletion."""
        rows = self._db.fetchall("SELECT * FROM audit_events ORDER BY id ASC")
        expected_prev = GENESIS_HASH
        for row in rows:
            actual_prev = str(row["prev_hash"])
            if actual_prev != expected_prev:
                return False, len(rows), f"prev_hash mismatch at audit_events.id={row['id']}"
            recomputed = compute_audit_hash(
                actual_prev,
                str(row["ts_utc"]),
                str(row["event_type"]),
                str(row["actor"]),
                str(row["payload_json"]),
            )
            if recomputed != str(row["row_hash"]):
                return False, len(rows), f"row_hash mismatch at audit_events.id={row['id']}"
            expected_prev = recomputed
        return True, len(rows), None


class MessageRepo:
    def __init__(self, db: Database) -> None:
        self._db = db

    def append(self, role: str, content: str, task_id: str | None = None) -> int:
        cur = self._db.execute(
            "INSERT INTO messages (task_id, role, content, created_at) VALUES (?, ?, ?, ?)",
            (task_id, role, scrub_secrets(content), _now_iso()),
        )
        return int(cur.lastrowid or 0)

    def list_recent(self, limit: int = 100) -> list[dict[str, Any]]:
        rows = self._db.fetchall(
            "SELECT * FROM messages ORDER BY id ASC LIMIT ?",
            (int(limit),),
        )
        return [dict(r) for r in rows]


class PreferenceRepo:
    """Stores explicitly user-approved preferences only."""

    def __init__(self, db: Database) -> None:
        self._db = db

    def set_approved(self, key: str, value: Any) -> None:
        serialized = json.dumps(scrub_obj(value), ensure_ascii=False, sort_keys=True)
        self._db.execute(
            "INSERT INTO preferences (key, value_json, source, updated_at) "
            "VALUES (?, ?, 'user_approved', ?) "
            "ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, "
            "updated_at=excluded.updated_at",
            (key, serialized, _now_iso()),
        )

    def get(self, key: str, default: Any = None) -> Any:
        row = self._db.fetchone("SELECT value_json FROM preferences WHERE key = ?", (key,))
        if row is None:
            return default
        return json.loads(str(row["value_json"]))
