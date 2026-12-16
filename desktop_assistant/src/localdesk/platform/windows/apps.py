"""Safe allowlisted Windows application launcher (shell=False, no arbitrary paths)."""

from __future__ import annotations

import logging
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
}


class WindowsAppLauncher:
    """Launches ONLY allowlisted built-in Windows apps with shell=False."""

    def launch_allowlisted(self, app_id: str) -> bool:
        key = app_id.strip().lower()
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
