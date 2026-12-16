"""Mock audio adapter for M1 foundation."""

from __future__ import annotations


class MockAudio:
    def __init__(self) -> None:
        self.playback_stopped = 0

    def status(self) -> tuple[bool, str]:
        return False, "Voice subsystem scheduled for M5 (mock adapter active)."

    def stop_playback(self) -> None:
        self.playback_stopped += 1
