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


def test_system_controls_policy_discovery_and_ptt_hotkey(tmp_path: object) -> None:
    from pathlib import Path

    from localdesk.platform.windows.apps import discover_installed_apps
    from localdesk.security.policy import PermissionPolicy
    from localdesk.tasks.fast_paths import try_fast_path_plan

    assert isinstance(tmp_path, Path)
    # Hotkey parser supports Ctrl+Alt+Space for global Push-to-Talk
    ptt = parse_hotkey_combo("Ctrl+Alt+Space")
    assert ptt == (0x0002 | 0x0001, 0x20)

    # Start Menu discovery skips shells & uninstallers
    root = tmp_path / "Programs"
    root.mkdir()
    (root / "Google Chrome.lnk").write_bytes(b"")
    (root / "Windows PowerShell.lnk").write_bytes(b"")
    (root / "Uninstall App.lnk").write_bytes(b"")
    apps = discover_installed_apps([root])
    assert "google chrome" in apps
    assert "windows powershell" not in apps
    assert "uninstall app" not in apps

    # Policy tiers for system controls & unlisted apps
    policy = PermissionPolicy.load_default()
    vol = try_fast_path_plan("volume up")
    assert vol is not None and vol[0].action_type == "system_control"
    assert policy.evaluate(vol[0]).tier == PermissionTier.AUTO

    lock = try_fast_path_plan("lock screen")
    assert lock is not None
    assert policy.evaluate(lock[0]).tier == PermissionTier.ASK

    unknown = ProposedAction(action_type="system_control", target="wipe_disk")
    assert policy.evaluate(unknown).tier == PermissionTier.BLOCK

    chrome = try_fast_path_plan("open chrome")
    assert chrome is not None and chrome[0].params["app_id"] == "chrome"
    assert policy.evaluate(chrome[0]).tier == PermissionTier.ASK


def test_expanded_instant_voice_fast_paths() -> None:
    from localdesk.security.policy import PermissionPolicy
    from localdesk.tasks.fast_paths import try_fast_path_plan

    policy = PermissionPolicy.load_default()
    scroll = try_fast_path_plan("Hey, scroll down.")
    assert scroll is not None and scroll[0].action_type == "scroll"
    assert scroll[0].params["delta"] < 0
    assert policy.evaluate(scroll[0]).tier == PermissionTier.AUTO

    for phrase, expected_keys in (
        ("please new tab!", ["ctrl", "t"]),
        ("close tab", ["ctrl", "w"]),
        ("next tab", ["ctrl", "tab"]),
        ("refresh", ["f5"]),
        ("go back", ["alt", "left"]),
        ("copy", ["ctrl", "c"]),
        ("paste", ["ctrl", "v"]),
        ("undo", ["ctrl", "z"]),
        ("save file", ["ctrl", "s"]),
        ("show desktop", ["win", "d"]),
    ):
        plan = try_fast_path_plan(phrase)
        assert plan is not None, f"missing fast-path for {phrase!r}"
        assert plan[0].action_type == "hotkey"
        assert plan[0].params["keys"] == expected_keys
        assert policy.evaluate(plan[0]).tier == PermissionTier.AUTO

    yt = try_fast_path_plan("Ok open youtube.")
    assert yt is not None and yt[0].action_type == "open_url"
    assert yt[0].params["url"].startswith("https://")
    assert policy.evaluate(yt[0]).tier == PermissionTier.AUTO

    typed = try_fast_path_plan("please type hello world")
    assert typed is not None and typed[0].action_type == "type_text"
    assert typed[0].params["text"] == "hello world"
    assert policy.evaluate(typed[0]).tier == PermissionTier.AUTO

    np_plan = try_fast_path_plan("Open the notepad.")
    assert np_plan is not None and np_plan[0].action_type == "open_app"
    assert np_plan[0].params["app_id"] == "notepad"

