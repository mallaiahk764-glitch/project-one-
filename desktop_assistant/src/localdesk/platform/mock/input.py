"""Mock input, allowlisted app launcher, and hotkey adapters."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from localdesk.platform.mock.desktop import FakeDesktop

ALLOWLISTED_MOCK_APPS = frozenset({"notepad", "notepad.exe", "calc", "calc.exe"})


@dataclass
class RecordedAction:
    kind: str
    detail: dict[str, object] = field(default_factory=dict)


class MockInput:
    def __init__(self, desktop: FakeDesktop) -> None:
        self._desktop = desktop
        self.actions: list[RecordedAction] = []
        self.modifiers_released = 0

    def move_mouse(self, x: int, y: int) -> None:
        self.actions.append(RecordedAction("move_mouse", {"x": x, "y": y}))

    def click(self, x: int, y: int, button: str = "left", double: bool = False) -> None:
        self.actions.append(
            RecordedAction("click", {"x": x, "y": y, "button": button, "double": double})
        )

    def scroll(self, delta: int) -> None:
        self.actions.append(RecordedAction("scroll", {"delta": delta}))

    def type_text(self, text: str, stop_check: Callable[[], bool] | None = None) -> int:
        written = 0
        for ch in text:
            if stop_check is not None and stop_check():
                break
            self._desktop.append_text_to_foreground(ch)
            written += 1
        self.actions.append(RecordedAction("type_text", {"text": text[:written], "chars": written}))
        return written

    def hotkey(self, keys: tuple[str, ...]) -> None:
        normalized = tuple(k.lower() for k in keys)
        if normalized == ("ctrl", "n"):
            self._desktop.new_tab_in_foreground_notepad()
        self.actions.append(RecordedAction("hotkey", {"keys": normalized}))

    def release_all_modifiers(self) -> None:
        self.modifiers_released += 1


class MockAppLauncher:
    def __init__(self, desktop: FakeDesktop) -> None:
        self._desktop = desktop
        self.system_controls: list[str] = []

    def launch_allowlisted(self, app_id: str) -> bool:
        key = app_id.strip().lower()
        if key not in ALLOWLISTED_MOCK_APPS:
            return False
        if key in {"notepad", "notepad.exe"}:
            self._desktop.open_notepad()
            return True
        if key in {"calc", "calc.exe"}:
            self._desktop.open_calculator()
            return True
        return False

    def system_control(self, action: str) -> bool:
        self.system_controls.append(action)
        return True


class MockHotkey:
    def __init__(self) -> None:
        self.registered_combo: str | None = None
        self._callback: Callable[[], object] | None = None
        self.extra_hotkeys: dict[str, Callable[[], object]] = {}

    def register(self, combo: str, callback: Callable[[], object]) -> bool:
        self.registered_combo = combo
        self._callback = callback
        return True

    def register_extra(self, combo: str, callback: Callable[[], object]) -> bool:
        self.extra_hotkeys[combo] = callback
        return True

    def unregister(self) -> None:
        self.registered_combo = None
        self._callback = None
        self.extra_hotkeys.clear()

    def simulate_press(self) -> None:
        if self._callback is not None:
            self._callback()
