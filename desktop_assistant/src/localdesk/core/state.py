"""Thread-safe application runtime state (monitoring, pause, emergency stop)."""

from __future__ import annotations

import threading

from localdesk.core.contracts import AppStateSnapshot
from localdesk.core.events import EventBus


class AppState:
    """Authoritative safety state gate.

    Monitoring always defaults to OFF unless explicitly configured otherwise.
    Emergency stop is sticky until explicitly cleared by the user.
    """

    def __init__(
        self,
        event_bus: EventBus,
        *,
        monitoring_enabled: bool = False,
    ) -> None:
        self._lock = threading.RLock()
        self._bus = event_bus
        self._monitoring_enabled = monitoring_enabled
        self._paused = False
        self._emergency_stop = False
        self._busy = False
        self._active_task_id: str | None = None

    @property
    def monitoring_enabled(self) -> bool:
        with self._lock:
            return self._monitoring_enabled

    @property
    def paused(self) -> bool:
        with self._lock:
            return self._paused

    @property
    def emergency_stop(self) -> bool:
        with self._lock:
            return self._emergency_stop

    @property
    def busy(self) -> bool:
        with self._lock:
            return self._busy

    def snapshot(self) -> AppStateSnapshot:
        with self._lock:
            if self._emergency_stop:
                label = "EMERGENCY STOP"
            elif not self._monitoring_enabled:
                label = "MONITORING OFF"
            elif self._paused:
                label = "PAUSED"
            elif self._busy:
                label = "RUNNING"
            else:
                label = "MONITORING ON"
            return AppStateSnapshot(
                monitoring_enabled=self._monitoring_enabled,
                paused=self._paused,
                emergency_stop=self._emergency_stop,
                busy=self._busy,
                active_task_id=self._active_task_id,
                status_label=label,
            )

    def set_monitoring(self, enabled: bool) -> AppStateSnapshot:
        with self._lock:
            self._monitoring_enabled = enabled
            if not enabled:
                # Never act blind: disabling monitoring pauses active work.
                if self._busy:
                    self._paused = True
            snap = self.snapshot()
        self._bus.publish("state.changed", state=snap.model_dump())
        self._bus.publish("monitoring.changed", enabled=enabled)
        return snap

    def pause(self) -> AppStateSnapshot:
        with self._lock:
            self._paused = True
            snap = self.snapshot()
        self._bus.publish("state.changed", state=snap.model_dump())
        return snap

    def resume(self) -> AppStateSnapshot:
        with self._lock:
            if self._emergency_stop:
                snap = self.snapshot()
            else:
                self._paused = False
                snap = self.snapshot()
        self._bus.publish("state.changed", state=snap.model_dump())
        return snap

    def trigger_emergency_stop(self, reason: str = "user_requested") -> AppStateSnapshot:
        with self._lock:
            self._emergency_stop = True
            self._paused = True
            self._busy = False
            snap = self.snapshot()
        self._bus.publish("emergency_stop.triggered", reason=reason, state=snap.model_dump())
        self._bus.publish("state.changed", state=snap.model_dump())
        return snap

    def reset_emergency_stop(self) -> AppStateSnapshot:
        with self._lock:
            self._emergency_stop = False
            self._paused = False
            snap = self.snapshot()
        self._bus.publish("emergency_stop.reset", state=snap.model_dump())
        self._bus.publish("state.changed", state=snap.model_dump())
        return snap

    def set_busy(self, busy: bool, task_id: str | None = None) -> AppStateSnapshot:
        with self._lock:
            self._busy = busy
            self._active_task_id = task_id if busy else None
            snap = self.snapshot()
        self._bus.publish("state.changed", state=snap.model_dump())
        return snap
