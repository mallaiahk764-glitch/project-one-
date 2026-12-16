"""Unit tests for M3 control verification, safe URL helper, hotkey parsing & executor gate."""

from __future__ import annotations

import pytest

from localdesk.control.browser import build_safe_search_url, open_safe_url
from localdesk.control.verification import verify_expectation
from localdesk.control.wait import wait_until
from localdesk.core.contracts import (
    AuthToken,
    Observation,
    OCRLine,
    PermissionTier,
    ProposedAction,
    Rect,
    UIElement,
    WindowInfo,
)
from localdesk.platform.windows.hotkey import parse_hotkey_combo


def test_parse_hotkey_combo() -> None:
    parsed = parse_hotkey_combo("Ctrl+Alt+Shift+Esc")
    assert parsed is not None
    mods, vk = parsed
    assert mods == (0x0002 | 0x0001 | 0x0004)
    assert vk == 0x1B
    assert parse_hotkey_combo("Unknown+Key") is None


def test_safe_search_url_and_scheme_block() -> None:
    url = build_safe_search_url("Python 3.12 Windows")
    assert url.startswith("https://duckduckgo.com/?q=Python+3.12+Windows")
    with pytest.raises(ValueError, match="Blocked non-HTTP"):
        open_safe_url("file:///C:/Windows/System32/cmd.exe")
    with pytest.raises(ValueError, match="Blocked non-HTTP"):
        open_safe_url("javascript:alert(1)")


def test_wait_until_and_stop_check() -> None:
    hits = 0

    def eventually_true() -> bool:
        nonlocal hits
        hits += 1
        return hits >= 3

    assert wait_until(eventually_true, timeout_s=1.0, poll_interval_s=0.01) is True
    assert (
        wait_until(lambda: False, timeout_s=0.5, poll_interval_s=0.01, stop_check=lambda: True)
        is False
    )


def test_verify_expectation_uia_and_ocr_fallback() -> None:
    win = WindowInfo(
        hwnd=10,
        title="Untitled - Notepad",
        process_name="Notepad.exe",
        pid=42,
        bounds=Rect(left=0, top=0, width=800, height=600),
    )
    obs = Observation(
        active_window=win,
        ui_elements=[
            UIElement(
                element_id="e1",
                control_type="Document",
                name="Text Editor",
                value="Hello",
                bounds=Rect(left=0, top=0, width=500, height=400),
            )
        ],
        ocr_lines=[
            OCRLine(
                text="FallbackText",
                bounds=Rect(left=10, top=10, width=90, height=20),
                confidence=0.95,
            )
        ],
    )
    assert verify_expectation("foreground_process:Notepad.exe", obs).verified is True
    assert verify_expectation("text_present:Hello", obs).verified is True
    assert verify_expectation("text_present:FallbackText", obs).verified is True
    assert verify_expectation("text_present:MissingWord", obs).verified is False
    assert verify_expectation("uia_text_empty", obs).verified is False
    assert verify_expectation("frame_changed", obs, pixel_delta=0.02).verified is True
    assert verify_expectation("frame_changed", obs, pixel_delta=0.0).verified is False


def test_executor_blocks_forged_token(orchestrator: object) -> None:
    from datetime import UTC, datetime, timedelta

    from localdesk.core.orchestrator import Orchestrator
    from localdesk.security.approvals import SecurityError

    assert isinstance(orchestrator, Orchestrator)
    orchestrator.set_monitoring(True)
    forged = AuthToken(
        approval_id="fake",
        nonce="forged-nonce",
        action_hash="0" * 64,
        tier=PermissionTier.AUTO,
        issued_at_utc=datetime.now(UTC),
        expires_at_utc=datetime.now(UTC) + timedelta(seconds=60),
    )
    action = ProposedAction(action_type="type_text", target="doc", params={"text": "x"})
    with pytest.raises(SecurityError):
        orchestrator.executor.execute(action, forged)


def test_builtin_uwp_fast_paths_and_title_verification() -> None:
    from localdesk.tasks.fast_paths import try_fast_path_plan

    for phrase, expected_app in (
        ("open photos", "photos"),
        ("Open Settings.", "settings"),
        ("open camera", "camera"),
        ("open clock", "clock"),
        ("open snipping tool", "snippingtool"),
    ):
        plan = try_fast_path_plan(phrase)
        assert plan is not None
        assert plan[0].action_type == "open_app"
        assert plan[0].params["app_id"] == expected_app

    obs = Observation(
        active_window=WindowInfo(
            hwnd=123,
            title="Photos",
            process_name="ApplicationFrameHost.exe",
            pid=99,
            bounds=Rect(left=0, top=0, width=1280, height=720),
            dpi_scale=1.25,
        )
    )
    assert verify_expectation("window_exists:Photos", obs).verified is True
    assert verify_expectation("window_exists:Settings", obs).verified is False
