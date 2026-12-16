"""Optional vision-model verification when UIA + OCR are insufficient."""

from __future__ import annotations

import json

from localdesk.control.verification import VerificationOutcome
from localdesk.core.contracts import Observation
from localdesk.intelligence.ollama_client import OllamaClient
from localdesk.intelligence.planner import extract_json_object
from localdesk.intelligence.prompts import VERIFIER_SYSTEM_PROMPT
from localdesk.intelligence.router import ModelRouter
from localdesk.vision.vlm import format_untrusted_observation


class LLMVerifier:
    def __init__(
        self, client: OllamaClient, router: ModelRouter, *, min_confidence: float = 0.7
    ) -> None:
        self._client = client
        self._router = router
        self._min_confidence = min_confidence

    def verify(
        self,
        goal_description: str,
        obs: Observation,
        image_b64: str,
    ) -> VerificationOutcome:
        model = self._router.select(needs_vision=True)
        obs_text = format_untrusted_observation(obs)
        messages = [
            {"role": "system", "content": VERIFIER_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"Verify this expectation: {goal_description}\n\n{obs_text}",
            },
        ]
        raw = self._client.chat(model, messages, images_b64=[image_b64], json_mode=True)
        try:
            data = json.loads(extract_json_object(raw))
            verified = bool(data.get("verified", False))
            conf = float(data.get("confidence", 0.0))
            evidence = str(data.get("evidence", ""))
            passed = verified and conf >= self._min_confidence
            return VerificationOutcome(
                verified=passed,
                evidence=f"VLM({model}, conf={conf:.2f}): {evidence}",
            )
        except Exception as exc:
            return VerificationOutcome(verified=False, evidence=f"VLM verifier parse failed: {exc}")
