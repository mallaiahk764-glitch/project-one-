"""Typed thread-safe EventBus decoupling backend workers from PySide6 UI."""

from __future__ import annotations

import logging
import threading
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class AppEvent:
    event_type: str
    payload: dict[str, Any] = field(default_factory=dict)
    timestamp_utc: datetime = field(default_factory=lambda: datetime.now(UTC))


EventHandler = Callable[[AppEvent], None]


class EventBus:
    """Thread-safe publish/subscribe bus with subscriber exception isolation."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._subscribers: dict[str, list[EventHandler]] = defaultdict(list)

    def subscribe(self, event_type: str, handler: EventHandler) -> Callable[[], None]:
        """Subscribe handler to event_type (or '*' for all). Returns unsubscribe closure."""
        with self._lock:
            self._subscribers[event_type].append(handler)

        def _unsubscribe() -> None:
            with self._lock:
                handlers = self._subscribers.get(event_type, [])
                if handler in handlers:
                    handlers.remove(handler)

        return _unsubscribe

    def publish(self, event_type: str, **payload: Any) -> AppEvent:
        event = AppEvent(event_type=event_type, payload=payload)
        with self._lock:
            targets = list(self._subscribers.get(event_type, ())) + list(
                self._subscribers.get("*", ())
            )
        for handler in targets:
            try:
                handler(event)
            except Exception:
                log.exception("Event handler failed for %s", event_type)
        return event
