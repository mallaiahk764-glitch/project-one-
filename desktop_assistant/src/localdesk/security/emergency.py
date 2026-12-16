"""Atomic multi-channel Emergency Stop controller (UI, hotkey, voice, failsafe)."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable

from localdesk.core.events import EventBus
from localdesk.core.state import AppState

log = logging.getLogger(__name__)

AbortCallback = Callable[[], None]


class EmergencyStop:
    """Lock-free stop flag paired with registered abort callbacks.

    Target trigger latency is <= 250 ms even when an LLM or OCR worker is busy.
    """

    def __init__(self, state: AppState, event_bus: EventBus) -> None:
        self._flag = threading.Event()
        self._lock = threading.RLock()
        self._state = state
        self._bus = event_bus
        self._callbacks: list[AbortCallback] = []
        self._last_reason: str | None = None

    @property
    def is_triggered(self) -> bool:
        return self._flag.is_set() or self._state.emergency_stop

    @property
    def last_reason(self) -> str | None:
        return self._last_reason

    def register_abort_callback(self, callback: AbortCallback) -> Callable[[], None]:
        with self._lock:
            self._callbacks.append(callback)

        def _unregister() -> None:
            with self._lock:
                if callback in self._callbacks:
                    self._callbacks.remove(callback)

        return _unregister

    def trigger(self, reason: str = "user_requested") -> None:
        # Set atomic flag FIRST before acquiring any locks or logging.
        self._flag.set()
        self._last_reason = reason
        self._state.trigger_emergency_stop(reason=reason)
        with self._lock:
            callbacks = list(self._callbacks)
        for cb in callbacks:
            try:
                cb()
            except Exception:
                log.exception("Emergency stop abort callback failed")
        log.warning("EMERGENCY STOP triggered (reason=%s)", reason)

    def reset(self) -> None:
        self._flag.clear()
        self._last_reason = None
        self._state.reset_emergency_stop()
        log.info("Emergency stop reset by user")

    def check(self) -> bool:
        """Convenience predicate suitable for tight typing/polling loops."""
        return self.is_triggered
