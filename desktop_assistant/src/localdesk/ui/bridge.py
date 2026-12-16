"""Thread-safe EventBus -> Qt Signal bridge."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QObject, Signal

from localdesk.core.events import AppEvent, EventBus


class EventBridge(QObject):
    state_changed = Signal(dict)
    health_updated = Signal(dict)
    monitoring_changed = Signal(bool)
    emergency_stop_triggered = Signal(str)
    chat_reply = Signal(str, str)
    chat_stream_chunk = Signal(str, str)
    task_step = Signal(dict)
    task_status = Signal(dict)
    voice_status = Signal(str, bool)
    highlight_rect = Signal(int, int, int, int, str, str)

    def __init__(self, event_bus: EventBus, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._unsubs = [
            event_bus.subscribe("state.changed", self._on_state),
            event_bus.subscribe("health.updated", self._on_health),
            event_bus.subscribe("monitoring.changed", self._on_monitoring),
            event_bus.subscribe("emergency_stop.triggered", self._on_stop),
            event_bus.subscribe("chat.reply", self._on_chat_reply),
            event_bus.subscribe("chat.stream_chunk", self._on_chat_stream_chunk),
            event_bus.subscribe("task.step", self._on_task_step),
            event_bus.subscribe("task.status", self._on_task_status),
            event_bus.subscribe("voice.status", self._on_voice_status),
            event_bus.subscribe("ui.highlight_rect", self._on_highlight_rect),
        ]

    def _on_state(self, event: AppEvent) -> None:
        state: Any = event.payload.get("state", {})
        if isinstance(state, dict):
            self.state_changed.emit(state)

    def _on_health(self, event: AppEvent) -> None:
        health: Any = event.payload.get("health", {})
        if isinstance(health, dict):
            self.health_updated.emit(health)

    def _on_monitoring(self, event: AppEvent) -> None:
        self.monitoring_changed.emit(bool(event.payload.get("enabled", False)))

    def _on_stop(self, event: AppEvent) -> None:
        self.emergency_stop_triggered.emit(str(event.payload.get("reason", "unknown")))

    def _on_chat_reply(self, event: AppEvent) -> None:
        self.chat_reply.emit(
            str(event.payload.get("role", "assistant")),
            str(event.payload.get("content", "")),
        )

    def _on_task_step(self, event: AppEvent) -> None:
        self.task_step.emit(dict(event.payload))

    def _on_task_status(self, event: AppEvent) -> None:
        self.task_status.emit(dict(event.payload))

    def _on_voice_status(self, event: AppEvent) -> None:
        self.voice_status.emit(
            str(event.payload.get("message", "")),
            bool(event.payload.get("recording", False)),
        )

    def _on_chat_stream_chunk(self, event: AppEvent) -> None:
        self.chat_stream_chunk.emit(
            str(event.payload.get("stream_id", "")),
            str(event.payload.get("delta", "")),
        )

    def _on_highlight_rect(self, event: AppEvent) -> None:
        p = event.payload
        self.highlight_rect.emit(
            int(p.get("x", 0)),
            int(p.get("y", 0)),
            int(p.get("w", 0)),
            int(p.get("h", 0)),
            str(p.get("label", "")),
            str(p.get("color", "#10b981")),
        )

    def close(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
