"""Optional BYO OpenAI-compatible Cloud Vision/Agent provider (OFF by default, HTTPS-only).

Privacy & secret guarantees:
- Disabled by default (`enabled=False`). Local Ollama remains the primary default.
- API key is NEVER hardcoded, NEVER written to TOML/SQLite, and NEVER logged.
- Reads key only from session memory or environment variable (OPENAI_API_KEY / OPENROUTER_API_KEY).
- Redacted frames are always passed from ObservationManager before any request leaves the PC.
"""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Callable
from typing import Any
from urllib.parse import urlparse

import httpx

from localdesk.core.config import LOOPBACK_HOSTS

log = logging.getLogger(__name__)


def validate_cloud_base_url(url: str) -> str:
    """Require HTTPS for remote cloud endpoints (allow HTTP only for loopback test servers)."""
    clean = url.strip().rstrip("/")
    parsed = urlparse(clean)
    host = (parsed.hostname or "").lower()
    if parsed.scheme == "https" and host:
        return clean
    if parsed.scheme == "http" and host in LOOPBACK_HOSTS:
        return clean
    raise ValueError(
        f"Cloud provider base_url must use https:// (got {url!r}); plain HTTP remote URLs refused."
    )


class OpenAICompatibleCloudProvider:
    """Optional streaming/non-streaming BYO OpenAI-compatible chat + vision adapter."""

    def __init__(
        self,
        *,
        enabled: bool = False,
        base_url: str = "https://api.openai.com/v1",
        model: str = "gpt-4o-mini",
        timeout_seconds: float = 45.0,
    ) -> None:
        self.enabled = bool(enabled)
        self.base_url = validate_cloud_base_url(base_url)
        self.model = model.strip() or "gpt-4o-mini"
        self.timeout_seconds = max(5.0, float(timeout_seconds))
        self._session_api_key: str = ""

    def set_session_api_key(self, api_key: str) -> None:
        """Store user-supplied API key in memory only for the current app session."""
        self._session_api_key = api_key.strip()

    def clear_session_api_key(self) -> None:
        self._session_api_key = ""

    def _resolve_api_key(self) -> str:
        if self._session_api_key:
            return self._session_api_key
        for env_name in ("OPENAI_API_KEY", "OPENROUTER_API_KEY", "LOCALDESK_CLOUD_API_KEY"):
            val = os.environ.get(env_name, "").strip()
            if val:
                return val
        return ""

    @property
    def has_api_key(self) -> bool:
        return bool(self._resolve_api_key())

    def is_ready(self) -> bool:
        return self.enabled and bool(self.model) and self.has_api_key

    def status_label(self) -> str:
        if not self.enabled:
            return "OFF (local Ollama active)"
        if not self.has_api_key:
            return "Waiting for API key (set in Settings or OPENAI_API_KEY)"
        return f"ON ({self.model})"

    def configure(
        self,
        *,
        enabled: bool,
        base_url: str | None = None,
        model: str | None = None,
        session_api_key: str | None = None,
    ) -> None:
        if base_url is not None and base_url.strip():
            self.base_url = validate_cloud_base_url(base_url)
        if model is not None and model.strip():
            self.model = model.strip()
        if session_api_key is not None:
            self.set_session_api_key(session_api_key)
        self.enabled = bool(enabled)

    def _build_messages(
        self,
        messages: list[dict[str, Any]],
        images_b64: list[str] | None,
    ) -> list[dict[str, Any]]:
        if not images_b64:
            return list(messages)
        out = [dict(m) for m in messages]
        last = out[-1]
        content_parts: list[dict[str, Any]] = [
            {"type": "text", "text": str(last.get("content", ""))}
        ]
        for b64 in images_b64:
            content_parts.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/jpeg;base64,{b64}", "detail": "low"},
                }
            )
        last["content"] = content_parts
        return out

    def chat_stream(
        self,
        messages: list[dict[str, Any]],
        *,
        on_chunk: Callable[[str], None] | None = None,
        images_b64: list[str] | None = None,
        max_tokens: int = 512,
        stop_check: Callable[[], bool] | None = None,
    ) -> str:
        if not self.enabled:
            raise PermissionError("Optional cloud brain is disabled.")
        api_key = self._resolve_api_key()
        if not api_key:
            raise RuntimeError("No cloud API key configured (session memory or env var).")
        if stop_check is not None and stop_check():
            raise RuntimeError("Emergency stop active before cloud call.")

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": self._build_messages(messages, images_b64),
            "stream": True,
            "max_tokens": int(max_tokens),
            "temperature": 0.1,
        }
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        parts: list[str] = []
        with httpx.Client(timeout=self.timeout_seconds, trust_env=False) as client:
            with client.stream(
                "POST", f"{self.base_url}/chat/completions", headers=headers, json=payload
            ) as resp:
                resp.raise_for_status()
                for raw_line in resp.iter_lines():
                    if stop_check is not None and stop_check():
                        raise RuntimeError("Emergency stop active during cloud stream.")
                    line = raw_line.strip()
                    if not line or not line.startswith("data:"):
                        continue
                    data_str = line[5:].strip()
                    if data_str == "[DONE]":
                        break
                    obj = json.loads(data_str)
                    choices = obj.get("choices") or []
                    if not choices:
                        continue
                    delta = str((choices[0].get("delta") or {}).get("content") or "")
                    if delta:
                        parts.append(delta)
                        if on_chunk is not None:
                            on_chunk(delta)
        return "".join(parts).strip()
