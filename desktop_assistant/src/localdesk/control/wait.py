"""Condition-based polling helper (replaces brittle fixed sleeps)."""

from __future__ import annotations

import time
from collections.abc import Callable


def wait_until(
    predicate: Callable[[], bool],
    *,
    timeout_s: float = 10.0,
    poll_interval_s: float = 0.1,
    stop_check: Callable[[], bool] | None = None,
) -> bool:
    """Poll predicate until True, timeout expires, or stop_check returns True."""
    deadline = time.monotonic() + max(0.05, timeout_s)
    interval = max(0.01, poll_interval_s)
    while time.monotonic() < deadline:
        if stop_check is not None and stop_check():
            return False
        if predicate():
            return True
        time.sleep(interval)
    if stop_check is not None and stop_check():
        return False
    return bool(predicate())
