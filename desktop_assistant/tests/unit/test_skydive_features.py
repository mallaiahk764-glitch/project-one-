"""Unit tests for Skydive-style features: Double-Esc, TakeoverGuard & optional cloud brain."""

from __future__ import annotations

import pytest

from localdesk.control.takeover import DoubleEscDetector, TakeoverGuard
from localdesk.core.orchestrator import Orchestrator
from localdesk.intelligence.cloud_provider import (
    OpenAICompatibleCloudProvider,
    validate_cloud_base_url,
)


def test_double_esc_detector() -> None:
    now = [10.0]
    det = DoubleEscDetector(window_s=1.0, clock=lambda: now[0])
    assert det.register_press() is False
    now[0] = 10.6
    assert det.register_press() is True
    # Resets after firing
    now[0] = 10.9
    assert det.register_press() is False
    now[0] = 12.5
    assert det.register_press() is False


def test_takeover_guard_ignores_agent_moves_and_yields_on_human_move() -> None:
    pos = [(100, 100)]
    yields: list[str] = []
    guard = TakeoverGuard(
        on_yield=yields.append,
        cursor_pos_fn=lambda: pos[0],
        threshold_px=60,
        poll_interval_s=0.05,
    )
    guard.begin_task()
    try:
        # Agent's own move updates expected coordinate and suppresses yield during grace window.
        guard.note_agent_move(500, 400, grace_s=0.0)
        pos[0] = (510, 405)
        assert guard.check_once() is False
        assert yields == []

        # Human drags cursor well outside threshold -> immediate yield!
        guard._grace_until = 0.0
        pos[0] = (720, 405)
        assert guard.check_once() is True
        assert len(yields) == 1
        assert guard.active is False
    finally:
        guard.end_task()


def test_cloud_provider_safety_and_secret_hygiene(orchestrator: Orchestrator) -> None:
    assert validate_cloud_base_url("https://api.openai.com/v1") == "https://api.openai.com/v1"
    assert validate_cloud_base_url("http://127.0.0.1:8080/v1") == "http://127.0.0.1:8080/v1"
    with pytest.raises(ValueError, match="https://"):
        validate_cloud_base_url("http://example.com/v1")

    cp = OpenAICompatibleCloudProvider()
    assert cp.enabled is False and cp.is_ready() is False
    with pytest.raises(PermissionError):
        cp.chat_stream([{"role": "user", "content": "hi"}])

    fake_secret = "sk-test-session-only-do-not-persist"
    orchestrator.update_settings(
        {
            "cloud_enabled": True,
            "cloud_base_url": "https://api.openai.com/v1",
            "cloud_model": "gpt-4o-mini",
            "cloud_session_api_key": fake_secret,
        }
    )
    lbl, is_cloud = orchestrator.brain_mode_label()
    assert is_cloud is True and "gpt-4o-mini" in lbl

    # Verify API key is NEVER persisted in SQLite settings or audit log!
    assert orchestrator.settings_repo.get("cloud.api_key") is None
    for row in orchestrator.recent_audit_events(25):
        assert fake_secret not in str(row)

    # Double-Esc triggers Emergency Stop cleanly
    assert orchestrator.handle_esc_press() is False
    assert orchestrator.handle_esc_press() is True
    assert orchestrator.state.emergency_stop is True


def test_background_mode_settings_and_cli_flags(orchestrator: Orchestrator) -> None:
    from localdesk.__main__ import build_parser

    assert orchestrator.config.app.start_in_background is True
    assert orchestrator.config.app.hide_to_icon_on_close is True

    orchestrator.update_settings(
        {"start_in_background": False, "hide_to_icon_on_close": False}
    )
    assert orchestrator.config.app.start_in_background is False
    assert orchestrator.config.app.hide_to_icon_on_close is False
    assert orchestrator.settings_repo.get("app.start_in_background") is False
    assert orchestrator.settings_repo.get("app.hide_to_icon_on_close") is False

    args_bg = build_parser().parse_args(["--background"])
    assert args_bg.background is True and args_bg.dashboard is False
    args_dash = build_parser().parse_args(["--dashboard"])
    assert args_dash.dashboard is True and args_dash.background is False

