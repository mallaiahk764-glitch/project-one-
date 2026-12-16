"""Skydive-style human-takeover yield guard & Double-Esc stop detector."""

from __future__ import annotations

import logging
import sys
import threading
import time
from collections.abc import Callable

log = logging.getLogger(__name__)


def get_cursor_pos_win32() -> tuple[int, int] | None:
    """Return current physical cursor position on Windows, or None on non-Windows."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        import ctypes.wintypes as wt

        pt = wt.POINT()
        if ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):  # type: ignore[attr-defined]
            return int(pt.x), int(pt.y)
    except Exception:
        return None
    return None


class DoubleEscDetector:
    """Triggers Emergency Stop when Escape is pressed twice within a short window."""

    def __init__(
        self,
        *,
        window_s: float = 1.0,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.window_s = max(0.2, float(window_s))
        self._clock = clock or time.monotonic
        self._last_press: float | None = None

    def register_press(self) -> bool:
        """Record an Esc press; return True on the second press inside window_s."""
        now = self._clock()
        if self._last_press is not None and (now - self._last_press) <= self.window_s:
            self._last_press = None
            return True
        self._last_press = now
        return False

    def reset(self) -> None:
        self._last_press = None


class TakeoverGuard:
    """Watches cursor movement during automation and pauses immediately on human takeover."""

    def __init__(
        self,
        *,
        on_yield: Callable[[str], None],
        cursor_pos_fn: Callable[[], tuple[int, int] | None] | None = None,
        threshold_px: int = 80,
        poll_interval_s: float = 0.08,
    ) -> None:
        self._on_yield = on_yield
        self._cursor_pos = cursor_pos_fn or get_cursor_pos_win32
        self.threshold_px = max(20, int(threshold_px))
        self.poll_interval_s = max(0.03, float(poll_interval_s))
        self._lock = threading.RLock()
        self._expected: tuple[int, int] | None = None
        self._grace_until = 0.0
        self._active = False
        self._stop_evt = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def active(self) -> bool:
        with self._lock:
            return self._active

    def begin_task(self) -> None:
        """Start monitoring for human mouse movement while a task is actively executing."""
        pos = self._cursor_pos()
        with self._lock:
            self._expected = pos
            self._grace_until = time.monotonic() + 0.25
            self._active = True
            self._stop_evt.clear()
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(
                    target=self._loop, name="takeover-guard", daemon=True
                )
                self._thread.start()

    def end_task(self) -> None:
        with self._lock:
            self._active = False
            self._expected = None
            self._stop_evt.set()

    def note_agent_move(self, x: int, y: int, *, grace_s: float = 0.45) -> None:
        """Record an expected cursor coordinate written by LocalDesk itself."""
        with self._lock:
            self._expected = (int(x), int(y))
            self._grace_until = time.monotonic() + grace_s

    def check_once(self) -> bool:
        """Compare live cursor against expected coordinate; return True if yielded."""
        with self._lock:
            if not self._active:
                return False
            expected = self._expected
            grace_until = self._grace_until
        if time.monotonic() < grace_until:
            return False
        cur = self._cursor_pos()
        if cur is None:
            return False
        if expected is None:
            with self._lock:
                self._expected = cur
            return False
        dx = abs(cur[0] - expected[0])
        dy = abs(cur[1] - expected[1])
        if dx >= self.threshold_px or dy >= self.threshold_px:
            self.end_task()
            reason = f"Human takeover detected (mouse moved {max(dx, dy)}px)"
            log.info(reason)
            self._on_yield(reason)
            return True
        return False

    def _loop(self) -> None:
        while not self._stop_evt.wait(timeout=self.poll_interval_s):
            if self.check_once():
                break
