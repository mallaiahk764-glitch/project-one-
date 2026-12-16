"""Safe allowlisted Windows application launcher (shell=False, no arbitrary paths)."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess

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


class WindowsAppLauncher:
    """Launches ONLY allowlisted built-in Windows apps with shell=False."""

    def launch_allowlisted(self, app_id: str) -> bool:
        key = app_id.strip().lower()
        uri = ALLOWLIST_URI_MAP.get(key)
        if uri is not None:
            startfile = getattr(os, "startfile", None)
            if startfile is None:
                log.warning("os.startfile unavailable for %s", uri)
                return False
            try:
                startfile(uri)
                return True
            except OSError as exc:
                log.warning("Failed to launch URI %s: %s", uri, exc)
                return False

        exe = ALLOWLIST_MAP.get(key)
        if exe is None:
            log.warning("Refused launch of non-allowlisted app_id=%r", app_id)
            return False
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
