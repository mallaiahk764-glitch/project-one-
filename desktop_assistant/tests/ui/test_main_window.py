"""Headless PySide6 UI tests (QT_QPA_PLATFORM=offscreen)."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from localdesk.core.orchestrator import Orchestrator
from localdesk.ui.main_window import MainWindow


def test_main_window_monitoring_and_emergency_stop(
    qtbot: object,
    orchestrator: Orchestrator,
) -> None:
    win = MainWindow(orchestrator)
    qtbot.addWidget(win)  # type: ignore[attr-defined]
    win.show()

    assert win.status_badge.text() == "MONITORING OFF"
    assert win.preview.monitoring_on is False
    assert "MONITORING OFF" in win.preview.preview_surface.text()

    win.monitoring_btn.click()
    assert win.status_badge.text() == "MONITORING ON"
    assert win.preview.monitoring_on is True
    assert win.pause_btn.isEnabled() is True

    win.pause_btn.click()
    assert win.status_badge.text() == "PAUSED"
    assert win.resume_btn.isEnabled() is True
    win.resume_btn.click()
    assert win.status_badge.text() == "MONITORING ON"

    win.stop_btn.click()
    assert win.status_badge.text() == "EMERGENCY STOP"
    assert win.reset_stop_btn.isVisible() is True
    assert orchestrator.state.emergency_stop is True
    win.reset_stop_btn.click()
    assert win.status_badge.text() == "MONITORING ON"
    assert win.reset_stop_btn.isVisible() is False

    ok, count, err = win.history.verify_chain()
    assert ok is True and count >= 5 and err is None
    assert "VERIFIED OK" in win.history.chain_status.text()

    # Push-to-Talk voice controls are wired in Chat & Voice
    assert win.chat_panel.voice_btn.text() == "Start Voice"
    assert win.chat_panel.voice_btn.isEnabled() is True
    win.chat_panel.set_voice_status("Listening...", True)
    assert win.chat_panel.voice_btn.text() == "Stop & Send"
    win.chat_panel.set_voice_status("Idle", False)
    assert win.chat_panel.voice_btn.text() == "Start Voice"
    assert win.chat_panel.speak_replies_chk.isChecked() is False
    assert win._overlay.isVisible() is False

    win.chat_panel.append_stream_chunk("s1", "Hello ")
    win.chat_panel.append_stream_chunk("s1", "world!")
    assert "[LOCALDESK] Hello world!" in win.chat_panel.transcript.toPlainText()
    win.chat_panel.append_message("assistant", "Hello world!")
    assert win.chat_panel._active_stream_id is None

    # Skydive-style capsule & watching border stay synced without blocking
    assert win.capsule_btn.text() == "Capsule"
    assert win.skydive_bar.brain_badge.text() == "LOCAL"
    win.skydive_bar.append_stream_chunk("sk1", "Watching...")
    assert "Watching..." in win.skydive_bar.caption.text()
    win.skydive_bar.finalize_stream("Done.")
    assert win.skydive_bar.caption.text() == "Done."
    win.monitoring_btn.click()
    assert win._watch_border.isVisible() is False

    # Background mode + always-visible floating on-screen icon
    assert win.background_btn.text() == "Background"
    assert win.floating_icon.status_key == "idle"
    win.show_startup(background=True)
    assert win.isVisible() is False
    assert win.floating_icon.isVisible() is True

    win._on_task_status({"task_id": "t1", "status": "EXECUTING", "summary": "Typing"})
    assert win.floating_icon.status_key == "working"
    assert win.floating_icon.isVisible() is True

    win._on_task_status({"task_id": "t1", "status": "COMPLETED", "summary": "Done"})
    assert win.floating_icon.status_key == "idle"

    win.chat_panel_voice_status("Listening...", True)
    assert win.floating_icon.status_key == "listening"
    assert win.floating_icon.isVisible() is True
    win.chat_panel_voice_status("Idle", False)
    assert win.floating_icon.status_key == "idle"

    win.monitoring_btn.click()
    assert win.floating_icon.status_key == "watching"
    win.pause_btn.click()
    assert win.floating_icon.status_key == "paused"
    win.stop_btn.click()
    assert win.floating_icon.status_key == "stopped"
    win.close()
    assert win.floating_icon.isVisible() is False
