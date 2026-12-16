"""Disabled placeholder interface for optional future cloud AI integration."""

from __future__ import annotations


class CloudProviderDisabledError(PermissionError):
    """Raised whenever optional cloud AI is referenced under local-first v1.0."""


class DisabledCloudProvider:
    """Explicitly non-functional stub: v1.0 requires zero paid cloud services."""

    enabled = False

    def complete(self, prompt: str) -> str:
        raise CloudProviderDisabledError(
            "Cloud AI providers are optional and disabled in local-first v1.0. "
            "Use local Ollama at http://127.0.0.1:11434."
        )
