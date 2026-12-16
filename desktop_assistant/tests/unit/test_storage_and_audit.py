"""Unit tests for SQLite WAL database, migrations, repositories & audit hash chain."""

from __future__ import annotations

from pathlib import Path

from localdesk.storage.database import Database
from localdesk.storage.repositories import (
    AuditRepo,
    MessageRepo,
    PreferenceRepo,
    SettingsRepo,
    TaskRepo,
)


def test_database_wal_migrations_and_persistence(tmp_path: Path) -> None:
    db_path = tmp_path / "data" / "localdesk.db"
    db = Database(db_path)
    db.initialize()
    ok, detail = db.integrity_check()
    assert ok is True
    assert detail.lower() == "ok"

    mode_row = db.fetchone("PRAGMA journal_mode;")
    assert mode_row is not None and str(mode_row[0]).lower() == "wal"

    settings = SettingsRepo(db)
    settings.set("app.preview_fps", 2.5)
    settings.set("secret_note", "password=supersecret")
    db.close()

    # Re-open and confirm durability + migration idempotency + scrubbing
    db2 = Database(db_path)
    db2.initialize()
    settings2 = SettingsRepo(db2)
    assert settings2.get("app.preview_fps") == 2.5
    assert "supersecret" not in str(settings2.get("secret_note"))
    db2.close()


def test_audit_hash_chain_detects_tampering(tmp_path: Path) -> None:
    db = Database(tmp_path / "audit.db")
    db.initialize()
    audit = AuditRepo(db)
    audit.append("app.started", "system", {"ok": True})
    audit.append("monitoring.changed", "user", {"enabled": True})
    audit.append("note", "user", {"token": "sk-1234567890abcdefghij"})

    ok, count, err = audit.verify_chain()
    assert ok is True
    assert count == 3
    assert err is None

    # Confirm secret scrubbed inside audit log payload
    recent = audit.list_recent(limit=1)
    assert "1234567890abcdefghij" not in recent[0]["payload_json"]

    # Tamper with row #2 and verify chain catches it
    db.execute("UPDATE audit_events SET payload_json = '{\"enabled\":false}' WHERE id = 2")
    ok2, _, err2 = audit.verify_chain()
    assert ok2 is False
    assert err2 is not None and "id=2" in err2
    db.close()


def test_task_message_and_preference_repos(tmp_path: Path) -> None:
    db = Database(tmp_path / "repos.db")
    db.initialize()
    tasks = TaskRepo(db)
    tid = tasks.create("Open Notepad and type Hello.")
    tasks.update_status(tid, "COMPLETED", summary="Verified 'Hello' in Notepad")
    rec = tasks.get(tid)
    assert rec is not None and rec["status"] == "COMPLETED"

    msgs = MessageRepo(db)
    mid = msgs.append("user", "Open Notepad", task_id=tid)
    assert mid >= 1
    assert msgs.list_recent()[0]["content"] == "Open Notepad"

    prefs = PreferenceRepo(db)
    prefs.set_approved("ui.compact", True)
    assert prefs.get("ui.compact") is True
    db.close()
