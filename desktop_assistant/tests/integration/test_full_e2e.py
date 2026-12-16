"""End-to-end integration tests for TaskEngine, Notepad restored tab, idempotency & recovery."""

from __future__ import annotations

from pathlib import Path

import pytest

from localdesk.core.config import AppConfig, AppSettings
from localdesk.core.contracts import AppMode, ProposedAction, TaskStatus
from localdesk.core.orchestrator import Orchestrator
from localdesk.tasks.ledger import ActionLedger, compute_idempotency_key


def test_notepad_e2e_handles_win11_restored_tab_safely(tmp_path: Path) -> None:
    cfg = AppConfig(
        app=AppSettings(platform_mode=AppMode.MOCK, monitoring_on_startup=False),
        data_dir=tmp_path / "e2e",
    )
    orch = Orchestrator(cfg)
    orch.start()
    try:
        # Simulate Win11 Notepad restoring previous user notes!
        orch.platform.window.notepad_restored_tab_text = "PRIVATE PRIOR NOTE"  # type: ignore[attr-defined]
        orch.set_monitoring(True)

        report = orch.submit_command("Open Notepad and type Hello.")
        assert report.status == TaskStatus.COMPLETED
        assert report.planner_source == "fast_path"
        assert all(sr.verified for sr in report.step_results)

        win = orch.platform.window.get_active_window()
        assert win is not None and win.process_name == "Notepad.exe"
        # Verified: clean tab opened via Ctrl+N, prior note NOT overwritten!
        assert orch.platform.uia.get_elements(win.hwnd)[0].value == "Hello"
        ok, count, err = orch.verify_audit_chain()
        assert ok is True and count >= 6 and err is None
    finally:
        orch.shutdown()


def test_ask_action_denied_and_approved_flows(tmp_path: Path) -> None:
    cfg = AppConfig(
        app=AppSettings(platform_mode=AppMode.MOCK, monitoring_on_startup=False),
        data_dir=tmp_path / "ask",
    )
    orch = Orchestrator(cfg, approval_callback=lambda _req: False)
    orch.start()
    try:
        orch.set_monitoring(True)
        sensitive = [
            ProposedAction(
                action_type="send_email",
                target="bob@example.com",
                params={"subject": "hi"},
                expected_verification="always_ok",
            )
        ]
        denied = orch.task_engine.run_task("Email Bob", resume_steps=sensitive)
        assert denied.status == TaskStatus.CANCELLED
        assert "denied" in denied.summary.lower()

        orch.set_approval_callback(lambda _req: True)
        approved = orch.task_engine.run_task("Email Bob", resume_steps=sensitive)
        # Executor cleanly fails unknown mock email backend rather than pretending success!
        assert approved.status == TaskStatus.FAILED
        assert "Unsupported action_type" in approved.summary
    finally:
        orch.shutdown()


def test_idempotency_ledger_blocks_blind_duplicate_after_crash(tmp_path: Path) -> None:
    cfg = AppConfig(
        app=AppSettings(platform_mode=AppMode.MOCK, monitoring_on_startup=False),
        data_dir=tmp_path / "idem",
    )
    orch = Orchestrator(cfg)
    orch.start()
    try:
        orch.set_monitoring(True)
        action = ProposedAction(
            action_type="click",
            target="Submit Order",
            params={"x": 100, "y": 100},
            expected_verification="text_present:Order Confirmed",
        )
        tid = orch.task_repo.create("Submit order")
        key = compute_idempotency_key(tid, 0, action)
        ledger = ActionLedger(orch.db)
        ledger.mark(key, task_id=tid, step_index=0, action_type="click", status="DISPATCHED")

        report = orch.task_engine.run_task(
            "Submit order", resume_task_id=tid, resume_steps=[action]
        )
        assert report.status == TaskStatus.FAILED
        assert "refused blind duplicate" in report.summary
    finally:
        orch.shutdown()


def test_memory_preferences_and_interrupt_recovery(tmp_path: Path) -> None:
    cfg = AppConfig(
        app=AppSettings(platform_mode=AppMode.MOCK, monitoring_on_startup=False),
        data_dir=tmp_path / "mem",
    )
    orch = Orchestrator(cfg)
    orch.start()
    try:
        with pytest.raises(PermissionError):
            orch.preferences.set_user_approved("permission.send_email", "AUTO")
        orch.preferences.set_user_approved("ui.compact", True)
        assert orch.preferences.get("ui.compact") is True

        tid = orch.task_repo.create("Interrupted Notepad task", status="PAUSED")
        orch.checkpointer.save(
            tid,
            goal="Interrupted Notepad task",
            next_step_index=0,
            remaining_steps=[
                ProposedAction(
                    action_type="open_app",
                    target="notepad",
                    params={"app_id": "notepad", "process_name": "Notepad.exe"},
                    expected_verification="window_exists:Notepad.exe",
                )
            ],
        )
        interrupted = orch.find_interrupted_tasks()
        assert len(interrupted) == 1
        orch.set_monitoring(True)
        resumed = orch.resume_interrupted_task(interrupted[0])
        assert resumed.status == TaskStatus.COMPLETED

        stats = orch.purge_history_and_cache()
        assert stats["tasks_deleted"] >= 1
    finally:
        orch.shutdown()
