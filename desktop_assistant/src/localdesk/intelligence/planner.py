"""Structured JSON task planner with fast-paths, fence stripping & schema repair."""

from __future__ import annotations

import json
import logging
import re

from pydantic import BaseModel, Field, ValidationError

from localdesk.core.contracts import Observation, ProposedAction
from localdesk.intelligence.ollama_client import OllamaClient
from localdesk.intelligence.prompts import JSON_REPAIR_PROMPT, PLANNER_SYSTEM_PROMPT
from localdesk.intelligence.router import ModelRouter
from localdesk.tasks.fast_paths import try_fast_path_plan
from localdesk.vision.vlm import format_untrusted_observation

log = logging.getLogger(__name__)

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE | re.MULTILINE)


class _PlanSchema(BaseModel):
    steps: list[ProposedAction] = Field(min_length=1, max_length=25)


def extract_json_object(raw: str) -> str:
    stripped = _CODE_FENCE_RE.sub("", raw.strip()).strip()
    if stripped.startswith("{") and stripped.endswith("}"):
        return stripped
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start != -1 and end > start:
        return stripped[start : end + 1]
    return stripped


class TaskPlanner:
    """Builds validated ProposedAction step lists via deterministic fast-paths or Ollama."""

    def __init__(
        self,
        client: OllamaClient | None = None,
        router: ModelRouter | None = None,
        *,
        max_repair_attempts: int = 1,
    ) -> None:
        self._client = client
        self._router = router
        self._max_repair_attempts = max(0, max_repair_attempts)

    def plan(
        self,
        goal: str,
        observation: Observation,
        *,
        context_summary: str = "",
        image_b64: str | None = None,
    ) -> tuple[list[ProposedAction], str]:
        """Return (steps, planner_source). Uses fast-path first for safe common tasks."""
        fast = try_fast_path_plan(goal)
        if fast is not None:
            return fast, "fast_path"

        if self._client is None or self._router is None:
            raise RuntimeError(
                "No deterministic fast-path matched and Ollama client is not configured."
            )

        needs_vision = image_b64 is not None
        model = self._router.select(needs_vision=needs_vision)
        obs_block = format_untrusted_observation(observation, max_elements=18)
        user_msg = f"User goal: {goal}\n\n{obs_block}"
        if context_summary:
            user_msg = f"Prior context:\n{context_summary}\n\n{user_msg}"

        messages = [
            {"role": "system", "content": PLANNER_SYSTEM_PROMPT},
            {"role": "user", "content": user_msg},
        ]
        images = [image_b64] if image_b64 else None
        raw = self._client.chat(
            model,
            messages,
            images_b64=images,
            json_mode=True,
            num_predict=256,
        )

        last_err: Exception | None = None
        for attempt in range(self._max_repair_attempts + 1):
            try:
                candidate = extract_json_object(raw)
                data = json.loads(candidate)
                parsed = _PlanSchema.model_validate(data)
                return parsed.steps, f"ollama:{model}"
            except (json.JSONDecodeError, ValidationError) as exc:
                last_err = exc
                if attempt >= self._max_repair_attempts:
                    break
                log.warning("Planner JSON invalid (attempt %d); requesting repair", attempt + 1)
                messages.append({"role": "assistant", "content": raw})
                messages.append({"role": "user", "content": JSON_REPAIR_PROMPT})
                raw = self._client.chat(
                    model,
                    messages,
                    json_mode=True,
                    num_predict=256,
                )

        raise ValueError(f"Ollama returned invalid task plan JSON after repair: {last_err}")
