"""Integration tests for Orchestrator lifecycle, persistence, and emergency stop."""

from __future__ import annotations

from pathlib import Path

import pytest

from localdesk.core.config import AppConfig, AppSettings
from localdesk.core.contracts import AppMode
from localdesk.core.orchestrator import Orchestrator


def test_orchestrator_settings_persist_across_restart(tmp_path: Path) -> None:
    cfg = AppConfig(
        app=AppSettings(platform_mode=AppMode.MOCK, monitoring_on_startup=False),
        data_dir=tmp_path / "data_root",
    )
    orch1 = Orchestrator(cfg)
    orch1.start()
    assert orch1.state.monitoring_enabled is False
    orch1.set_monitoring(True)
    orch1.update_settings({"preview_fps": 2.4, "active_model": "qwen3-vl:4b"})
    orch1.emergency_stop("integration_test")
    assert orch1.state.emergency_stop is True
    ok, count, err = orch1.verify_audit_chain()
    assert ok is True and count >= 4 and err is None
    orch1.shutdown()

    orch2 = Orchestrator(cfg)
    orch2.start()
    assert orch2.config.app.preview_fps == 2.4
    assert orch2.config.ollama.active_model == "qwen3-vl:4b"
    assert orch2.state.monitoring_enabled is False  # Safety: always restarts OFF!
    ok2, _, _ = orch2.verify_audit_chain()
    assert ok2 is True
    orch2.shutdown()


def test_orchestrator_rejects_cloud_model_setting(orchestrator: Orchestrator) -> None:
    with pytest.raises(ValueError, match="Cloud model tags"):
        orchestrator.update_settings({"active_model": "gpt-oss:120b-cloud"})


def test_orchestrator_pause_resume_reset_and_validation(orchestrator: Orchestrator) -> None:
    assert orchestrator.is_started is True
    orchestrator.set_monitoring(True)
    assert orchestrator.pause().status_label == "PAUSED"
    assert orchestrator.resume().status_label == "MONITORING ON"
    assert orchestrator.emergency_stop("test").status_label == "EMERGENCY STOP"
    assert orchestrator.reset_emergency_stop().status_label == "MONITORING ON"

    orchestrator.update_settings({"num_ctx": 2048, "emergency_stop_hotkey": "Ctrl+Alt+S"})
    assert orchestrator.config.ollama.num_ctx == 2048
    assert orchestrator.config.app.emergency_stop_hotkey == "Ctrl+Alt+S"

    with pytest.raises(ValueError, match="preview_fps"):
        orchestrator.update_settings({"preview_fps": 10.0})
    with pytest.raises(ValueError, match="hotkey"):
        orchestrator.update_settings({"emergency_stop_hotkey": "   "})

    assert orchestrator.recent_audit_events(limit=5)
    assert orchestrator.list_tasks(limit=5) == []
