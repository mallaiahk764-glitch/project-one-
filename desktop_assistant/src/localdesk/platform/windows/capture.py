"""Thread-local MSS desktop screen capture adapter for Windows 11."""

from __future__ import annotations

import threading

from PIL import Image

from localdesk.core.contracts import Rect


class WindowsMSSCapture:
    """Creates one MSS instance per thread so capture remains thread-safe."""

    def __init__(self, monitor_index: int = 1) -> None:
        self._monitor_index = monitor_index
        self._local = threading.local()

    def _get_sct(self) -> object:
        sct = getattr(self._local, "sct", None)
        if sct is None:
            import mss

            sct = mss.mss()
            self._local.sct = sct
        return sct

    def capture_primary(self) -> Image.Image:
        sct = self._get_sct()
        monitors = sct.monitors  # type: ignore[attr-defined]
        idx = self._monitor_index if self._monitor_index < len(monitors) else 0
        shot = sct.grab(monitors[idx])  # type: ignore[attr-defined]
        return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")

    def capture_region(self, rect: Rect) -> Image.Image:
        sct = self._get_sct()
        region = {
            "left": rect.left,
            "top": rect.top,
            "width": max(1, rect.width),
            "height": max(1, rect.height),
        }
        shot = sct.grab(region)  # type: ignore[attr-defined]
        return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
