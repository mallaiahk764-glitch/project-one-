"""Windows 11 global hotkey listener (Emergency Stop + Push-to-Talk) via RegisterHotKey."""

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
WM_USER_REGISTER = 0x0401

VK_MAP: dict[str, int] = {
    "esc": 0x1B,
    "escape": 0x1B,
    "space": 0x20,
    "pause": 0x13,
    "f12": 0x7B,
    "f11": 0x7A,
    "f9": 0x78,
    "s": 0x53,
    "x": 0x58,
    "q": 0x51,
}


def parse_hotkey_combo(combo: str) -> tuple[int, int] | None:
    """Parse strings like 'Ctrl+Alt+Shift+Esc' or 'Ctrl+Alt+Space' into (modifiers, vk_code)."""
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
    """Dedicated lightweight Win32 message loop supporting primary + extra global hotkeys."""

    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._thread_id: int | None = None
        self._ready = threading.Event()
        self._lock = threading.RLock()
        self._callbacks: dict[int, Callable[[], object]] = {}
        self._pending_extra: list[tuple[int, str, int, int, Callable[[], object]]] = []
        self._next_id = 2
        self._registered = False
        self.active_combo: str | None = None
        self.extra_combos: list[str] = []

    def register(self, combo: str, callback: Callable[[], object]) -> bool:
        candidates = [combo]
        for fallback in ("Ctrl+Alt+Shift+Pause", "Ctrl+Alt+Shift+F12"):
            if fallback.lower() != combo.lower():
                candidates.append(fallback)

        self.unregister()
        self._ready.clear()
        self._registered = False
        self.active_combo = None
        self.extra_combos = []

        parsed_candidates: list[tuple[str, int, int]] = []
        for candidate in candidates:
            parsed = parse_hotkey_combo(candidate)
            if parsed is not None:
                parsed_candidates.append((candidate, parsed[0], parsed[1]))
        if not parsed_candidates:
            log.warning("Unsupported hotkey combo: %r", combo)
            return False

        def _loop() -> None:
            import ctypes
            import ctypes.wintypes as wt

            user32 = ctypes.windll.user32  # type: ignore[attr-defined]
            kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
            self._thread_id = int(kernel32.GetCurrentThreadId())
            chosen: str | None = None
            for candidate, mods, vk in parsed_candidates:
                if user32.RegisterHotKey(None, 1, mods, vk):
                    chosen = candidate
                    with self._lock:
                        self._callbacks[1] = callback
                    break
                err = int(kernel32.GetLastError())
                log.warning(
                    "RegisterHotKey failed for %r (Win32 error %d); trying fallback if available",
                    candidate,
                    err,
                )
            if chosen is not None:
                self.active_combo = chosen
                if chosen.lower() != combo.lower():
                    log.info("Registered fallback Emergency Stop hotkey: %s", chosen)
                self._registered = True
            self._ready.set()
            if not self._registered:
                return
            msg = wt.MSG()
            try:
                while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
                    if msg.message == WM_USER_REGISTER:
                        with self._lock:
                            pending = list(self._pending_extra)
                            self._pending_extra.clear()
                        for hk_id, label, mods, vk, cb in pending:
                            if user32.RegisterHotKey(None, hk_id, mods, vk):
                                with self._lock:
                                    self._callbacks[hk_id] = cb
                                self.extra_combos.append(label)
                                log.info("Registered global hotkey: %s", label)
                            else:
                                err = int(kernel32.GetLastError())
                                log.warning(
                                    "RegisterHotKey failed for extra %r (Win32 error %d)",
                                    label,
                                    err,
                                )
                    elif msg.message == WM_HOTKEY:
                        with self._lock:
                            cb_opt = self._callbacks.get(int(msg.wParam))
                        if cb_opt is not None:
                            try:
                                cb_opt()
                            except Exception:
                                log.exception("Global hotkey callback failed")
            finally:
                with self._lock:
                    ids = list(self._callbacks.keys())
                    self._callbacks.clear()
                for hk_id in ids:
                    user32.UnregisterHotKey(None, hk_id)

        self._thread = threading.Thread(target=_loop, name="hotkey-listener", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=2.0)
        return self._registered

    def register_extra(self, combo: str, callback: Callable[[], object]) -> bool:
        """Register an additional global hotkey (e.g., Ctrl+Alt+Space for Push-to-Talk)."""
        parsed = parse_hotkey_combo(combo)
        if parsed is None or self._thread is None or self._thread_id is None:
            return False
        mods, vk = parsed
        with self._lock:
            hk_id = self._next_id
            self._next_id += 1
            self._pending_extra.append((hk_id, combo, mods, vk, callback))
        try:
            import ctypes

            ctypes.windll.user32.PostThreadMessageW(  # type: ignore[attr-defined]
                self._thread_id, WM_USER_REGISTER, 0, 0
            )
            return True
        except Exception as exc:
            log.debug("Failed posting extra hotkey %r: %s", combo, exc)
            return False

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
        self.extra_combos = []
        with self._lock:
            self._callbacks.clear()
            self._pending_extra.clear()
