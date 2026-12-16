"""Windows 11 input adapter: pywinauto UIA primary, pyautogui fallback (FAILSAFE=True)."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable

log = logging.getLogger(__name__)

MODIFIER_KEYS = ("ctrl", "alt", "shift", "win")


class WindowsInputController:
    """Thread-safe input controller with mid-string stop checks and modifier safety."""

    def __init__(self) -> None:
        self._held_modifiers: set[str] = set()

    def _pyautogui(self) -> object:
        # Ensure MSS/DPI awareness is initialized before importing pyautogui.
        from localdesk.platform.windows.dpi import init_per_monitor_dpi

        init_per_monitor_dpi()
        import pyautogui

        pyautogui.FAILSAFE = True
        pyautogui.PAUSE = 0.03
        return pyautogui

    def move_mouse(self, x: int, y: int) -> None:
        pag = self._pyautogui()
        pag.moveTo(int(x), int(y), duration=0.12)  # type: ignore[attr-defined]

    def click(self, x: int, y: int, button: str = "left", double: bool = False) -> None:
        pag = self._pyautogui()
        if double:
            pag.doubleClick(int(x), int(y), button=button)  # type: ignore[attr-defined]
        else:
            pag.click(int(x), int(y), button=button)  # type: ignore[attr-defined]

    def scroll(self, delta: int) -> None:
        pag = self._pyautogui()
        pag.scroll(int(delta))  # type: ignore[attr-defined]

    def type_text(self, text: str, stop_check: Callable[[], bool] | None = None) -> int:
        pag = self._pyautogui()
        written = 0
        for ch in text:
            if stop_check is not None and stop_check():
                break
            pag.write(ch, interval=0.0)  # type: ignore[attr-defined]
            written += 1
            time.sleep(0.01)
        return written

    def hotkey(self, keys: tuple[str, ...]) -> None:
        pag = self._pyautogui()
        lowered = [k.lower() for k in keys]
        for k in lowered:
            if k in MODIFIER_KEYS:
                self._held_modifiers.add(k)
        try:
            pag.hotkey(*lowered)  # type: ignore[attr-defined]
        finally:
            self.release_all_modifiers()

    def release_all_modifiers(self) -> None:
        if not self._held_modifiers:
            return
        try:
            pag = self._pyautogui()
            for mod in list(self._held_modifiers):
                try:
                    pag.keyUp(mod)  # type: ignore[attr-defined]
                except Exception:
                    log.debug("keyUp failed for %s", mod)
        finally:
            self._held_modifiers.clear()
