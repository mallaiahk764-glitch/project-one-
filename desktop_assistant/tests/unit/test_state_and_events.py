"""Unit tests for AppState safety invariants and EventBus isolation."""

from __future__ import annotations

from localdesk.core.events import AppEvent, EventBus
from localdesk.core.state import AppState


def test_state_defaults_monitoring_off() -> None:
    bus = EventBus()
    state = AppState(bus)
    snap = state.snapshot()
    assert snap.monitoring_enabled is False
    assert snap.paused is False
    assert snap.emergency_stop is False
    assert snap.status_label == "MONITORING OFF"


def test_disabling_monitoring_pauses_busy_task() -> None:
    bus = EventBus()
    state = AppState(bus, monitoring_enabled=True)
    state.set_busy(True, task_id="t1")
    assert state.snapshot().status_label == "RUNNING"
    snap = state.set_monitoring(False)
    assert snap.monitoring_enabled is False
    assert snap.paused is True
    assert snap.status_label == "MONITORING OFF"


def test_emergency_stop_is_sticky_until_reset() -> None:
    bus = EventBus()
    events: list[str] = []
    bus.subscribe("emergency_stop.triggered", lambda e: events.append(e.event_type))
    state = AppState(bus, monitoring_enabled=True)
    state.set_busy(True, task_id="t2")

    snap = state.trigger_emergency_stop("hotkey")
    assert snap.emergency_stop is True
    assert snap.busy is False
    assert snap.paused is True
    assert snap.status_label == "EMERGENCY STOP"
    assert events == ["emergency_stop.triggered"]

    # Attempting to resume while stopped must NOT clear emergency stop
    assert state.resume().emergency_stop is True
    assert state.reset_emergency_stop().emergency_stop is False
    assert state.snapshot().status_label == "MONITORING ON"


def test_event_bus_isolates_handler_exception() -> None:
    bus = EventBus()
    seen: list[AppEvent] = []

    def boom(_event: AppEvent) -> None:
        raise RuntimeError("broken subscriber")

    bus.subscribe("ping", boom)
    unsub = bus.subscribe("ping", seen.append)
    bus.publish("ping", n=1)
    assert len(seen) == 1
    assert seen[0].payload["n"] == 1
    unsub()
    bus.publish("ping", n=2)
    assert len(seen) == 1
