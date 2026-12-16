"""Unit tests for headless mock desktop, capture, input abort, and launcher."""

from __future__ import annotations

from localdesk.platform.mock import build_mock_platform


def test_mock_notepad_restored_tab_and_stop_abort() -> None:
    bundle = build_mock_platform()
    desktop = bundle.window
    desktop.notepad_restored_tab_text = "Existing user notes"  # type: ignore[attr-defined]

    assert bundle.launcher.launch_allowlisted("notepad") is True
    assert bundle.launcher.launch_allowlisted("powershell.exe") is False

    win = bundle.window.get_active_window()
    assert win is not None and win.process_name == "Notepad.exe"
    els = bundle.uia.get_elements(win.hwnd)
    assert els[0].value == "Existing user notes"

    # Ctrl+N opens clean tab without overwriting prior notes
    bundle.input.hotkey(("Ctrl", "n"))
    assert bundle.uia.get_elements(win.hwnd)[0].value == ""

    # Typing aborts cleanly when stop_check trips
    count = 0

    def stop_after_two() -> bool:
        nonlocal count
        count += 1
        return count > 2

    written = bundle.input.type_text("Hello", stop_check=stop_after_two)
    assert written == 2
    assert bundle.uia.get_elements(win.hwnd)[0].value == "He"

    # Synthetic frame captures cleanly
    img = bundle.capture.capture_primary()
    assert img.size == (1280, 720)
