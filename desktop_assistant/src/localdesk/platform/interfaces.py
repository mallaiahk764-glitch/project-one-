"""Platform port interfaces (ScreenCapture, Window, UIA, Input, AppLauncher, Hotkey, Audio)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from PIL import Image

from localdesk.core.contracts import Rect, UIElement, WindowInfo


class ScreenCapturePort(Protocol):
    def capture_primary(self) -> Image.Image: ...
    def capture_region(self, rect: Rect) -> Image.Image: ...


class WindowPort(Protocol):
    def get_active_window(self) -> WindowInfo | None: ...
    def list_windows(self) -> list[WindowInfo]: ...
    def focus_window(self, hwnd: int) -> bool: ...


class UIAPort(Protocol):
    def get_elements(self, hwnd: int) -> list[UIElement]: ...


class InputPort(Protocol):
    def move_mouse(self, x: int, y: int) -> None: ...
    def click(self, x: int, y: int, button: str = "left", double: bool = False) -> None: ...
    def scroll(self, delta: int) -> None: ...
    def type_text(self, text: str, stop_check: Callable[[], bool] | None = None) -> int: ...
    def hotkey(self, keys: tuple[str, ...]) -> None: ...
    def release_all_modifiers(self) -> None: ...


class AppLauncherPort(Protocol):
    def launch_allowlisted(self, app_id: str) -> bool: ...


class HotkeyPort(Protocol):
    def register(self, combo: str, callback: Callable[[], object]) -> bool: ...
    def unregister(self) -> None: ...


class AudioPort(Protocol):
    def status(self) -> tuple[bool, str]: ...
    def stop_playback(self) -> None: ...


@dataclass(slots=True)
class PlatformBundle:
    name: str
    capture: ScreenCapturePort
    window: WindowPort
    uia: UIAPort
    input: InputPort
    launcher: AppLauncherPort
    hotkey: HotkeyPort
    audio: AudioPort
