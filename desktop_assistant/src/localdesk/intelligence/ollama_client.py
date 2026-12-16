"""Loopback-only Ollama HTTP client with cloud-tag rejection & single-model unload."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx

from localdesk.core.config import is_loopback_url

log = logging.getLogger(__name__)


class LocalOnlyViolationError(PermissionError):
    """Raised when attempting to reach a non-loopback host or cloud model tag."""


@dataclass(frozen=True, slots=True)
class ModelCapabilities:
    name: str
    supports_vision: bool
    families: tuple[str, ...] = ()


class OllamaClient:
    """Thin loopback-only HTTP adapter for local Ollama (`127.0.0.1:11434`)."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:11434",
        *,
        timeout_seconds: float = 180.0,
        num_ctx: int = 4096,
        keep_alive: str = "10m",
        allow_cloud_models: bool = False,
    ) -> None:
        if not is_loopback_url(base_url):
            raise LocalOnlyViolationError(f"Ollama client refuses non-loopback host: {base_url!r}")
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.num_ctx = num_ctx
        self.keep_alive = keep_alive
        self.allow_cloud_models = allow_cloud_models
        self._caps_cache: dict[str, ModelCapabilities] = {}

    def _validate_model_tag(self, model: str) -> str:
        clean = model.strip()
        if not clean:
            raise ValueError("Model name cannot be empty.")
        if not self.allow_cloud_models and (
            ":cloud" in clean.lower() or clean.lower().endswith("-cloud")
        ):
            raise LocalOnlyViolationError(f"Cloud model tags are disabled: {clean!r}")
        return clean

    def list_models(self) -> list[str]:
        with httpx.Client(timeout=5.0, trust_env=False) as client:
            resp = client.get(f"{self.base_url}/api/tags")
            resp.raise_for_status()
            data = resp.json()
        return [str(m.get("name", "")) for m in data.get("models", []) if isinstance(m, dict)]

    def inspect_capabilities(self, model: str) -> ModelCapabilities:
        tag = self._validate_model_tag(model)
        if tag in self._caps_cache:
            return self._caps_cache[tag]
        supports_vision = False
        families: tuple[str, ...] = ()
        try:
            with httpx.Client(timeout=5.0, trust_env=False) as client:
                resp = client.post(f"{self.base_url}/api/show", json={"model": tag})
            if resp.status_code == 200:
                info = resp.json()
                caps = [str(c).lower() for c in info.get("capabilities", [])]
                details = info.get("details", {}) or {}
                fams = tuple(str(f).lower() for f in details.get("families", []) or [])
                families = fams
                supports_vision = "vision" in caps or any(
                    "vl" in f or "vision" in f or "clip" in f or "mllama" in f for f in fams
                )
        except (httpx.RequestError, ValueError):
            # Conservative fallback: only assume vision for known vision model name markers.
            low = tag.lower()
            supports_vision = any(m in low for m in ("-vl", "vl:", "vision", "llava", "moondream"))
        cap = ModelCapabilities(name=tag, supports_vision=supports_vision, families=families)
        self._caps_cache[tag] = cap
        return cap

    def unload(self, model: str) -> None:
        """Ask Ollama to evict a model immediately (keep_alive=0) to free 16 GB RAM."""
        tag = self._validate_model_tag(model)
        try:
            with httpx.Client(timeout=5.0, trust_env=False) as client:
                client.post(
                    f"{self.base_url}/api/generate",
                    json={"model": tag, "prompt": "", "keep_alive": 0},
                )
        except httpx.RequestError:
            log.debug("Unload request skipped for %s (Ollama unreachable)", tag)

    def chat(
        self,
        model: str,
        messages: list[dict[str, Any]],
        *,
        images_b64: list[str] | None = None,
        json_mode: bool = False,
        num_predict: int | None = None,
        think: bool | None = None,
        stop_check: Callable[[], bool] | None = None,
    ) -> str:
        """Send a chat completion to loopback Ollama. Rejects images on text-only models."""
        tag = self._validate_model_tag(model)
        if stop_check is not None and stop_check():
            raise RuntimeError("Emergency stop active before Ollama call.")
        if images_b64:
            cap = self.inspect_capabilities(tag)
            if not cap.supports_vision:
                raise ValueError(
                    f"Model '{tag}' is not vision-capable; refusing to send screenshot images."
                )
            messages = list(messages)
            last = dict(messages[-1])
            last["images"] = list(images_b64)
            messages[-1] = last

        options: dict[str, Any] = {"num_ctx": self.num_ctx, "temperature": 0.1}
        if num_predict is not None and num_predict > 0:
            options["num_predict"] = int(num_predict)
        payload: dict[str, Any] = {
            "model": tag,
            "messages": messages,
            "stream": False,
            "keep_alive": self.keep_alive,
            "options": options,
        }
        # Disable slow hidden thinking tokens on qwen3/qwen3-vl unless explicitly requested.
        default_think = False if "qwen3" in tag.lower() else None
        effective_think = think if think is not None else default_think
        if effective_think is not None:
            payload["think"] = effective_think
        if json_mode:
            payload["format"] = "json"

        with httpx.Client(timeout=self.timeout_seconds, trust_env=False) as client:
            resp = client.post(f"{self.base_url}/api/chat", json=payload)
            if resp.status_code == 400 and "think" in payload and "think" in resp.text.lower():
                payload.pop("think", None)
                resp = client.post(f"{self.base_url}/api/chat", json=payload)
            resp.raise_for_status()
            data = resp.json()
        message = data.get("message", {}) or {}
        content = str(message.get("content", "")).strip()
        if not content:
            thinking = str(message.get("thinking", "")).strip()
            if thinking:
                return thinking
        return content

    def chat_stream(
        self,
        model: str,
        messages: list[dict[str, Any]],
        *,
        on_chunk: Callable[[str], None] | None = None,
        images_b64: list[str] | None = None,
        json_mode: bool = False,
        num_predict: int | None = None,
        think: bool | None = None,
        stop_check: Callable[[], bool] | None = None,
    ) -> str:
        """Stream a loopback Ollama chat completion, aborting promptly on stop_check."""
        tag = self._validate_model_tag(model)
        if stop_check is not None and stop_check():
            raise RuntimeError("Emergency stop active before Ollama call.")
        if images_b64:
            cap = self.inspect_capabilities(tag)
            if not cap.supports_vision:
                raise ValueError(
                    f"Model '{tag}' is not vision-capable; refusing to send screenshot images."
                )
            messages = list(messages)
            last = dict(messages[-1])
            last["images"] = list(images_b64)
            messages[-1] = last

        options: dict[str, Any] = {"num_ctx": self.num_ctx, "temperature": 0.1}
        if num_predict is not None and num_predict > 0:
            options["num_predict"] = int(num_predict)
        payload: dict[str, Any] = {
            "model": tag,
            "messages": messages,
            "stream": True,
            "keep_alive": self.keep_alive,
            "options": options,
        }
        default_think = False if "qwen3" in tag.lower() else None
        effective_think = think if think is not None else default_think
        if effective_think is not None:
            payload["think"] = effective_think
        if json_mode:
            payload["format"] = "json"

        parts: list[str] = []
        thinking_parts: list[str] = []
        done_reason = ""
        eval_count = 0
        with httpx.Client(timeout=self.timeout_seconds, trust_env=False) as client:
            for attempt in range(2):
                with client.stream("POST", f"{self.base_url}/api/chat", json=payload) as resp:
                    if (
                        attempt == 0
                        and resp.status_code == 400
                        and "think" in payload
                        and "think" in resp.read().decode("utf-8", errors="replace").lower()
                    ):
                        payload.pop("think", None)
                        continue
                    resp.raise_for_status()
                    for raw_line in resp.iter_lines():
                        if stop_check is not None and stop_check():
                            raise RuntimeError("Emergency stop active during Ollama stream.")
                        if not raw_line:
                            continue
                        obj = json.loads(raw_line)
                        msg = obj.get("message", {}) or {}
                        delta = str(msg.get("content", ""))
                        if delta:
                            parts.append(delta)
                            if on_chunk is not None:
                                on_chunk(delta)
                        else:
                            t_delta = str(msg.get("thinking", ""))
                            if t_delta:
                                thinking_parts.append(t_delta)
                        if obj.get("done"):
                            done_reason = str(obj.get("done_reason", ""))
                            eval_count = int(obj.get("eval_count", 0) or 0)
                            break
                    break
        text = "".join(parts).strip()
        if not text:
            log.info(
                "Ollama %s returned empty content (done_reason=%r, eval_count=%d, thinking_len=%d)",
                tag,
                done_reason,
                eval_count,
                sum(len(p) for p in thinking_parts),
            )
            if thinking_parts:
                fallback_text = "".join(thinking_parts).strip()
                if on_chunk is not None:
                    on_chunk(fallback_text)
                return fallback_text
        return text
