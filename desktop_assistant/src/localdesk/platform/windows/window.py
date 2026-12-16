"""Windows 11 Win32 window enumeration, metadata, and focus management."""

from __future__ import annotations

import logging

from localdesk.core.contracts import Rect, WindowInfo
from localdesk.platform.windows.dpi import get_window_dpi_scale

log = logging.getLogger(__name__)


class WindowsWindowManager:
    """Uses pywin32 + psutil to inspect foreground and top-level visible windows."""

    def _build_info(self, hwnd: int, foreground_hwnd: int) -> WindowInfo | None:
        import psutil
        import win32gui
        import win32process

        if not hwnd or not win32gui.IsWindowVisible(hwnd):
            return None
        title = win32gui.GetWindowText(hwnd) or ""
        if not title.strip():
            return None
        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        proc_name = ""
        try:
            proc_name = psutil.Process(pid).name()
        except Exception:
            proc_name = f"pid:{pid}"
        return WindowInfo(
            hwnd=int(hwnd),
            title=title,
            process_name=proc_name,
            pid=int(pid),
            bounds=Rect(
                left=left, top=top, width=max(0, right - left), height=max(0, bottom - top)
            ),
            dpi_scale=get_window_dpi_scale(hwnd),
            is_foreground=(hwnd == foreground_hwnd),
        )

    def get_active_window(self) -> WindowInfo | None:
        import win32gui

        fg = int(win32gui.GetForegroundWindow())
        return self._build_info(fg, fg)

    def list_windows(self) -> list[WindowInfo]:
        import win32gui

        fg = int(win32gui.GetForegroundWindow())
        found: list[WindowInfo] = []

        def _enum(hwnd: int, _ctx: object) -> None:
            info = self._build_info(hwnd, fg)
            if info is not None and info.bounds.width > 0 and info.bounds.height > 0:
                found.append(info)

        win32gui.EnumWindows(_enum, None)
        return found

    def focus_window(self, hwnd: int) -> bool:
        import win32con
        import win32gui

        try:
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            win32gui.SetForegroundWindow(hwnd)
            return True
        except Exception as exc:
            log.warning("Failed to focus hwnd=%s: %s", hwnd, exc)
            return False
