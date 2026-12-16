"""Windows 11 global Emergency Stop hotkey listener via Win32 RegisterHotKey."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable

log = logging.getLogger(__name__)

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012

VK_MAP: dict[str, int] = {
    "esc": 0x1B,
    "escape": 0x1B,
    "pause": 0x13,
    "f12": 0x7B,
    "f11": 0x7A,
    "s": 0x53,
    "x": 0x58,
    "q": 0x51,
}


def parse_hotkey_combo(combo: str) -> tuple[int, int] | None:
    """Parse strings like 'Ctrl+Alt+Shift+Esc' into (modifiers, vk_code)."""
    parts = [p.strip().lower() for p in combo.split("+") if p.strip()]
    if not parts:
        return None
    mods = 0
    vk: int | None = None
    for part in parts:
        if part in {"ctrl", "control"}:
            mods |= MOD_CONTROL
        elif part == "alt":
            mods |= MOD_ALT
        elif part == "shift":
            mods |= MOD_SHIFT
        elif part in {"win", "super"}:
            mods |= MOD_WIN
        elif part in VK_MAP:
            vk = VK_MAP[part]
        elif len(part) == 1 and part.isalnum():
            vk = ord(part.upper())
        else:
            return None
    if vk is None:
        return None
    return mods, vk


class WindowsGlobalHotkey:
    """Runs a dedicated lightweight Win32 message loop for instant global stop."""

    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._thread_id: int | None = None
        self._ready = threading.Event()
        self._registered = False

    def register(self, combo: str, callback: Callable[[], object]) -> bool:
        parsed = parse_hotkey_combo(combo)
        if parsed is None:
            log.warning("Unsupported hotkey combo: %r", combo)
            return False
        mods, vk = parsed
        self.unregister()
        self._ready.clear()
        self._registered = False

        def _loop() -> None:
            import ctypes
            import ctypes.wintypes as wt

            user32 = ctypes.windll.user32  # type: ignore[attr-defined]
            kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
            self._thread_id = int(kernel32.GetCurrentThreadId())
            hotkey_id = 1
            if not user32.RegisterHotKey(None, hotkey_id, mods, vk):
                log.warning("RegisterHotKey failed for %r (already in use?)", combo)
                self._ready.set()
                return
            self._registered = True
            self._ready.set()
            msg = wt.MSG()
            try:
                while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
                    if msg.message == WM_HOTKEY and msg.wParam == hotkey_id:
                        try:
                            callback()
                        except Exception:
                            log.exception("Global hotkey callback failed")
            finally:
                user32.UnregisterHotKey(None, hotkey_id)

        self._thread = threading.Thread(target=_loop, name="hotkey-listener", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=2.0)
        return self._registered

    def unregister(self) -> None:
        if self._thread is not None and self._thread_id is not None:
            try:
                import ctypes

                ctypes.windll.user32.PostThreadMessageW(  # type: ignore[attr-defined]
                    self._thread_id, WM_QUIT, 0, 0
                )
            except Exception as exc:
                log.debug("PostThreadMessageW failed during hotkey shutdown: %s", exc)
            self._thread.join(timeout=1.5)
        self._thread = None
        self._thread_id = None
        self._registered = False
