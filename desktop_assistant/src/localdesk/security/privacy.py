"""Privacy guard, window blocklist, screenshot retention & cache wipe helpers."""

from __future__ import annotations

import shutil
import time
from pathlib import Path

from localdesk.core.contracts import WindowInfo
from localdesk.core.logging import scrub_secrets

DEFAULT_PRIVATE_BROWSER_MARKERS: tuple[str, ...] = (
    "inprivate",
    "incognito",
    "private browsing",
)

HARD_BLOCKED_APP_SUBSTRINGS: tuple[str, ...] = (
    "1password",
    "bitwarden",
    "keepass",
    "lastpass",
    "dashlane",
    "credential manager",
    "windows security",
)


class PrivacyGuard:
    """Enforces window/app privacy blocklist, text scrubbing, and cache retention."""

    def __init__(
        self,
        *,
        window_title_substrings: tuple[str, ...] = (),
        block_private_browser_windows: bool = True,
        mask_password_fields: bool = True,
        save_screenshots: bool = False,
        retention_days: int = 7,
    ) -> None:
        combined = {s.lower() for s in window_title_substrings if s.strip()}
        combined.update(HARD_BLOCKED_APP_SUBSTRINGS)
        self.blocked_substrings = tuple(sorted(combined))
        self.block_private_browser_windows = block_private_browser_windows
        self.mask_password_fields = mask_password_fields
        self.save_screenshots = save_screenshots
        self.retention_days = max(1, retention_days)

    def check_window_blocked(self, window: WindowInfo | None) -> tuple[bool, str | None]:
        """Return (is_blocked, reason) if active window must be redacted."""
        if window is None:
            return False, None
        haystack = f"{window.title} {window.process_name}".lower()
        for needle in self.blocked_substrings:
            if needle in haystack:
                return True, f"blocklisted_window:{needle}"
        if self.block_private_browser_windows:
            for marker in DEFAULT_PRIVATE_BROWSER_MARKERS:
                if marker in haystack:
                    return True, f"private_browser_window:{marker}"
        return False, None

    @staticmethod
    def scrub_text(text: str) -> str:
        return scrub_secrets(text)

    def purge_expired_screenshots(self, screenshot_dir: Path) -> int:
        """Delete cached screenshot files older than retention_days (or all if retention OFF)."""
        if not screenshot_dir.exists():
            return 0
        removed = 0
        cutoff = time.time() - (self.retention_days * 86400)
        for item in screenshot_dir.iterdir():
            if not item.is_file():
                continue
            try:
                if not self.save_screenshots or item.stat().st_mtime < cutoff:
                    item.unlink()
                    removed += 1
            except OSError:
                continue
        return removed

    @staticmethod
    def wipe_directory(path: Path) -> int:
        """Remove all contents of a cache/tmp directory without deleting the parent root."""
        if not path.exists():
            return 0
        removed = 0
        for child in list(path.iterdir()):
            try:
                if child.is_dir():
                    shutil.rmtree(child)
                else:
                    child.unlink()
                removed += 1
            except OSError:
                continue
        return removed
