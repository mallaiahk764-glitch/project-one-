"""ModelRouter enforcing single active Ollama model & vision-capability gating."""

from __future__ import annotations

import logging
import threading

from localdesk.intelligence.ollama_client import OllamaClient

log = logging.getLogger(__name__)


class ModelRouter:
    """Keeps at most one large local model resident at a time on 16 GB RAM."""

    def __init__(
        self,
        client: OllamaClient,
        *,
        text_model: str,
        vision_model: str,
        max_loaded_models: int = 1,
    ) -> None:
        self._client = client
        self.text_model = text_model
        self.vision_model = vision_model
        self.max_loaded_models = max(1, max_loaded_models)
        self._lock = threading.RLock()
        self._resident_model: str | None = None

    @property
    def resident_model(self) -> str | None:
        with self._lock:
            return self._resident_model

    def select(self, *, needs_vision: bool) -> str:
        target = self.vision_model if needs_vision else self.text_model
        if needs_vision:
            cap = self._client.inspect_capabilities(target)
            if not cap.supports_vision:
                raise ValueError(
                    f"Configured vision_model '{target}' does not report vision capability. "
                    "Select a vision model such as 'qwen3-vl:2b'."
                )
        with self._lock:
            if (
                self.max_loaded_models == 1
                and self._resident_model is not None
                and self._resident_model != target
            ):
                log.info(
                    "Swapping Ollama model %s -> %s (unloading previous)",
                    self._resident_model,
                    target,
                )
                self._client.unload(self._resident_model)
            self._resident_model = target
        return target

    def unload_active(self) -> None:
        with self._lock:
            if self._resident_model is not None:
                self._client.unload(self._resident_model)
                self._resident_model = None
