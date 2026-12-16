"""Simulated Windows 11 desktop state for headless testing & safe dry-runs."""

from __future__ import annotations

import threading

from localdesk.core.contracts import Rect, UIElement, WindowInfo


class FakeDesktop:
    """In-memory desktop implementing WindowPort and UIAPort."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._next_hwnd = 100
        self._windows: dict[int, WindowInfo] = {}
        self._editor_text: dict[int, str] = {}
        self._foreground: int | None = None
        self.notepad_restored_tab_text: str = ""
        self._create_window(
            title="LocalDesk Assistant",
            process_name="python.exe",
            pid=1001,
            bounds=Rect(left=120, top=80, width=1080, height=720),
            make_foreground=True,
        )

    def _create_window(
        self,
        *,
        title: str,
        process_name: str,
        pid: int,
        bounds: Rect,
        make_foreground: bool = True,
    ) -> WindowInfo:
        with self._lock:
            hwnd = self._next_hwnd
            self._next_hwnd += 1
            win = WindowInfo(
                hwnd=hwnd,
                title=title,
                process_name=process_name,
                pid=pid,
                bounds=bounds,
                dpi_scale=1.0,
                is_foreground=make_foreground,
            )
            if make_foreground:
                for k, existing in list(self._windows.items()):
                    if existing.is_foreground:
                        self._windows[k] = existing.model_copy(update={"is_foreground": False})
                self._foreground = hwnd
            self._windows[hwnd] = win
            return win

    def open_notepad(self) -> WindowInfo:
        win = self._create_window(
            title="Untitled - Notepad",
            process_name="Notepad.exe",
            pid=2040,
            bounds=Rect(left=200, top=140, width=760, height=520),
            make_foreground=True,
        )
        self._editor_text[win.hwnd] = self.notepad_restored_tab_text
        return win

    def open_calculator(self) -> WindowInfo:
        return self._create_window(
            title="Calculator",
            process_name="CalculatorApp.exe",
            pid=2080,
            bounds=Rect(left=900, top=180, width=320, height=500),
            make_foreground=True,
        )

    def get_active_window(self) -> WindowInfo | None:
        with self._lock:
            if self._foreground is None:
                return None
            return self._windows.get(self._foreground)

    def list_windows(self) -> list[WindowInfo]:
        with self._lock:
            return list(self._windows.values())

    def focus_window(self, hwnd: int) -> bool:
        with self._lock:
            if hwnd not in self._windows:
                return False
            for k, existing in list(self._windows.items()):
                self._windows[k] = existing.model_copy(update={"is_foreground": k == hwnd})
            self._foreground = hwnd
            return True

    def get_elements(self, hwnd: int) -> list[UIElement]:
        with self._lock:
            win = self._windows.get(hwnd)
            if win is None:
                return []
            if win.process_name.lower() == "notepad.exe":
                return [
                    UIElement(
                        element_id=f"doc-{hwnd}",
                        control_type="Document",
                        name="Text Editor",
                        automation_id="RichEditD2DPT",
                        value=self._editor_text.get(hwnd, ""),
                        bounds=Rect(
                            left=win.bounds.left + 8,
                            top=win.bounds.top + 64,
                            width=max(0, win.bounds.width - 16),
                            height=max(0, win.bounds.height - 96),
                        ),
                    )
                ]
            return [
                UIElement(
                    element_id=f"root-{hwnd}",
                    control_type="Window",
                    name=win.title,
                    automation_id="",
                    value="",
                    bounds=win.bounds,
                )
            ]

    def append_text_to_foreground(self, ch: str) -> None:
        with self._lock:
            if self._foreground is not None and self._foreground in self._editor_text:
                self._editor_text[self._foreground] += ch

    def new_tab_in_foreground_notepad(self) -> None:
        with self._lock:
            if self._foreground is not None:
                win = self._windows.get(self._foreground)
                if win and win.process_name.lower() == "notepad.exe":
                    self._editor_text[self._foreground] = ""

    def get_notepad_text(self, hwnd: int) -> str:
        with self._lock:
            return self._editor_text.get(hwnd, "")
