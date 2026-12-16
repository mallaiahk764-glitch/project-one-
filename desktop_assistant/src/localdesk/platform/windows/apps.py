"""Safe allowlisted Windows app launcher, Start Menu discovery & policy-gated system controls."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

log = logging.getLogger(__name__)

# Strict allowlist mapping logical app IDs to safe built-in Windows executables.
ALLOWLIST_MAP: dict[str, str] = {
    "notepad": "notepad.exe",
    "notepad.exe": "notepad.exe",
    "calc": "calc.exe",
    "calc.exe": "calc.exe",
    "mspaint": "mspaint.exe",
    "mspaint.exe": "mspaint.exe",
    "explorer": "explorer.exe",
    "explorer.exe": "explorer.exe",
    "snippingtool": "SnippingTool.exe",
    "snipping tool": "SnippingTool.exe",
}

# Strict allowlist of built-in Windows 11 app URIs (never accepts user-supplied paths/URIs).
ALLOWLIST_URI_MAP: dict[str, str] = {
    "photos": "ms-photos:",
    "settings": "ms-settings:",
    "camera": "microsoft.windows.camera:",
    "clock": "ms-clock:",
}

# Never launch shells or admin tools even if present in the Start Menu.
_BLOCKED_DISCOVERY_NAMES = frozenset(
    {
        "powershell",
        "windows powershell",
        "pwsh",
        "cmd",
        "command prompt",
        "terminal",
        "windows terminal",
        "bash",
        "git bash",
        "regedit",
        "registry editor",
        "task manager",
        "uninstall",
    }
)

_FRIENDLY_ALIASES: dict[str, tuple[str, ...]] = {
    "chrome": ("google chrome", "chrome"),
    "edge": ("microsoft edge", "edge"),
    "msedge": ("microsoft edge", "edge"),
    "vscode": ("visual studio code", "vscode"),
    "code": ("visual studio code", "vscode"),
    "word": ("word", "microsoft word"),
    "winword": ("word", "microsoft word"),
    "excel": ("excel", "microsoft excel"),
    "powerpoint": ("powerpoint", "microsoft powerpoint"),
    "powerpnt": ("powerpoint", "microsoft powerpoint"),
    "vlc": ("vlc media player", "vlc"),
}

_MEDIA_VK_MAP: dict[str, int] = {
    "volume_up": 0xAF,
    "volume_down": 0xAE,
    "volume_mute": 0xAD,
    "media_play_pause": 0xB3,
    "media_next": 0xB0,
    "media_prev": 0xB1,
}

_SNAP_ARROW_VK: dict[str, int] = {
    "snap_left": 0x25,
    "snap_right": 0x27,
    "snap_maximize": 0x26,
    "snap_minimize": 0x28,
}

_VK_LWIN = 0x5B
_KEYEVENTF_KEYUP = 0x0002


def discover_installed_apps(roots: list[Path] | None = None) -> dict[str, Path]:
    """Read-only scan of Windows Start Menu .lnk shortcuts (skips shells & uninstallers)."""
    if roots is None:
        roots = []
        for env_var in ("APPDATA", "PROGRAMDATA"):
            base = os.environ.get(env_var)
            if base:
                roots.append(Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs")
    found: dict[str, Path] = {}
    for root in roots:
        if not root.exists():
            continue
        for lnk in root.rglob("*.lnk"):
            stem = lnk.stem.strip().lower()
            if not stem or "uninstall" in stem or stem in _BLOCKED_DISCOVERY_NAMES:
                continue
            if any(bad in stem for bad in ("powershell", "command prompt", "registry editor")):
                continue
            found.setdefault(stem, lnk)
    return found


def _press_vk(vk: int) -> None:
    import ctypes

    user32 = ctypes.windll.user32  # type: ignore[attr-defined]
    user32.keybd_event(vk, 0, 0, 0)
    time.sleep(0.02)
    user32.keybd_event(vk, 0, _KEYEVENTF_KEYUP, 0)


def _press_win_combo(arrow_vk: int) -> None:
    import ctypes

    user32 = ctypes.windll.user32  # type: ignore[attr-defined]
    user32.keybd_event(_VK_LWIN, 0, 0, 0)
    user32.keybd_event(arrow_vk, 0, 0, 0)
    time.sleep(0.03)
    user32.keybd_event(arrow_vk, 0, _KEYEVENTF_KEYUP, 0)
    user32.keybd_event(_VK_LWIN, 0, _KEYEVENTF_KEYUP, 0)


class WindowsAppLauncher:
    """Launches allowlisted or approved Start Menu apps and safe Win32 system controls."""

    def __init__(self) -> None:
        self._discovered_cache: dict[str, Path] | None = None

    def _discovered(self) -> dict[str, Path]:
        if self._discovered_cache is None:
            self._discovered_cache = discover_installed_apps()
        return self._discovered_cache

    def launch_allowlisted(self, app_id: str) -> bool:
        key = app_id.strip().lower()
        uri = ALLOWLIST_URI_MAP.get(key)
        if uri is not None:
            return self._open_via_startfile(uri)

        exe = ALLOWLIST_MAP.get(key)
        if exe is not None:
            resolved = shutil.which(exe) or exe
            try:
                subprocess.Popen(  # noqa: S603
                    [resolved],
                    shell=False,
                    close_fds=True,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return True
            except OSError as exc:
                log.warning("Failed to launch %s: %s", resolved, exc)
                return False

        # Fallback ONLY for approved unlisted apps discovered from Start Menu (.lnk).
        if key in _BLOCKED_DISCOVERY_NAMES:
            log.warning("Blocked dangerous app_id=%r", app_id)
            return False
        return self._launch_discovered(key)

    def _launch_discovered(self, key: str) -> bool:
        apps = self._discovered()
        candidates = _FRIENDLY_ALIASES.get(key, (key,))
        for cand in candidates:
            if cand in apps:
                return self._open_via_startfile(str(apps[cand]))
        for cand in candidates:
            for name, path in apps.items():
                if cand in name:
                    return self._open_via_startfile(str(path))
        log.warning("App %r not found in allowlist or Start Menu discovery.", key)
        return False

    def _open_via_startfile(self, target: str) -> bool:
        startfile = getattr(os, "startfile", None)
        if startfile is None:
            log.warning("os.startfile unavailable for %s", target)
            return False
        try:
            startfile(target)
            return True
        except OSError as exc:
            log.warning("Failed to launch %s: %s", target, exc)
            return False

    def system_control(self, action: str) -> bool:
        """Execute a safe built-in Win32 volume, media, snap, or lock-screen control."""
        if sys.platform != "win32":
            return False
        act = action.strip().lower()
        if act in _MEDIA_VK_MAP:
            try:
                _press_vk(_MEDIA_VK_MAP[act])
                return True
            except Exception as exc:
                log.warning("System control %s failed: %s", act, exc)
                return False
        if act in _SNAP_ARROW_VK:
            try:
                _press_win_combo(_SNAP_ARROW_VK[act])
                return True
            except Exception as exc:
                log.warning("Window snap %s failed: %s", act, exc)
                return False
        if act == "lock_screen":
            try:
                import ctypes

                return bool(ctypes.windll.user32.LockWorkStation())  # type: ignore[attr-defined]
            except Exception as exc:
                log.warning("LockWorkStation failed: %s", exc)
                return False
        log.warning("Refused unknown system_control action=%r", action)
        return False
