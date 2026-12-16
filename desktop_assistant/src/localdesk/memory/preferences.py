"""User-approved preference store (never auto-relaxes security permissions)."""

from __future__ import annotations

from typing import Any

from localdesk.storage.repositories import PreferenceRepo

FORBIDDEN_PREFERENCE_PREFIXES = ("permission.", "security.", "allow.", "block.")


class PreferenceStore:
    def __init__(self, repo: PreferenceRepo) -> None:
        self._repo = repo

    def set_user_approved(self, key: str, value: Any) -> None:
        k = key.strip().lower()
        if any(k.startswith(prefix) for prefix in FORBIDDEN_PREFERENCE_PREFIXES):
            raise PermissionError(
                f"Preferences cannot silently modify security/permission rule '{key}'."
            )
        self._repo.set_approved(k, value)

    def get(self, key: str, default: Any = None) -> Any:
        return self._repo.get(key.strip().lower(), default)
