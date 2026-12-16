"""Windows 11 Per-Monitor-V2 DPI awareness & coordinate helpers."""

from __future__ import annotations

import logging
import sys

log = logging.getLogger(__name__)


def init_per_monitor_dpi() -> bool:
    """Enable Per-Monitor-V2 DPI awareness before importing pyautogui or creating Qt."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes

        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        return True
    except Exception:
        log.debug("Per-Monitor-V2 DPI setup failed; falling back to SetProcessDPIAware")
        try:
            import ctypes

            ctypes.windll.user32.SetProcessDPIAware()
            return True
        except Exception:
            return False


def get_window_dpi_scale(hwnd: int) -> float:
    if sys.platform != "win32":
        return 1.0
    try:
        import ctypes

        dpi = int(ctypes.windll.user32.GetDpiForWindow(hwnd))
        return max(0.5, dpi / 96.0) if dpi > 0 else 1.0
    except Exception:
        return 1.0
