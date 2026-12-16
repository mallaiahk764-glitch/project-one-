"""Deterministic post-action outcome verification (never assumes success!)."""

from __future__ import annotations

from dataclasses import dataclass

from localdesk.core.contracts import Observation
from localdesk.platform.interfaces import PlatformBundle


@dataclass(frozen=True, slots=True)
class VerificationOutcome:
    verified: bool
    evidence: str


def verify_expectation(
    expectation: str,
    obs: Observation,
    *,
    platform: PlatformBundle | None = None,
    pixel_delta: float = 0.0,
) -> VerificationOutcome:
    """Evaluate a structured expectation predicate against a fresh Observation.

    Supported formats:
      - "window_exists:<process_name>"
      - "foreground_process:<process_name>"
      - "uia_text_contains:<substring>"
      - "uia_text_empty"
      - "ocr_contains:<substring>"
      - "text_present:<substring>"  (UIA primary, OCR fallback!)
      - "frame_changed"
      - "always_ok"
    """
    spec = expectation.strip()
    if not spec or spec == "always_ok":
        return VerificationOutcome(True, "No external state change asserted.")

    if ":" in spec:
        kind, value = spec.split(":", 1)
    else:
        kind, value = spec, ""
    kind = kind.strip().lower()
    needle = value.strip()

    if kind == "window_exists":
        low = needle.lower()
        if platform is not None:
            wins = platform.window.list_windows()
            match = [
                w for w in wins if low in w.process_name.lower() or low in w.title.lower()
            ]
            if match:
                return VerificationOutcome(True, f"Window found: {match[0].title!r}")
        if obs.active_window and (
            low in obs.active_window.process_name.lower() or low in obs.active_window.title.lower()
        ):
            return VerificationOutcome(True, f"Active window matches {needle!r}")
        return VerificationOutcome(False, f"No window matching process or title {needle!r} found.")

    if kind == "foreground_process":
        if obs.active_window and needle.lower() in obs.active_window.process_name.lower():
            return VerificationOutcome(
                True, f"Foreground process is {obs.active_window.process_name!r}."
            )
        actual = obs.active_window.process_name if obs.active_window else "none"
        return VerificationOutcome(
            False, f"Expected foreground process {needle!r}, got {actual!r}."
        )

    if kind == "uia_text_empty":
        editors = [el for el in obs.ui_elements if el.control_type.lower() in {"document", "edit"}]
        if not editors:
            return VerificationOutcome(True, "No non-empty editor control reported.")
        val = editors[0].value
        if val == "":
            return VerificationOutcome(True, "Active editor buffer is empty.")
        return VerificationOutcome(False, f"Editor buffer is not empty ({len(val)} chars).")

    if kind == "uia_text_contains":
        for el in obs.ui_elements:
            if needle in el.value or needle in el.name:
                return VerificationOutcome(True, f"UIA {el.control_type} contains {needle!r}.")
        return VerificationOutcome(False, f"UIA elements do not contain {needle!r}.")

    if kind == "ocr_contains":
        joined = " ".join(line.text for line in obs.ocr_lines)
        if needle.lower() in joined.lower():
            return VerificationOutcome(True, f"OCR text contains {needle!r}.")
        return VerificationOutcome(False, f"OCR text does not contain {needle!r}.")

    if kind == "text_present":
        uia_res = verify_expectation(f"uia_text_contains:{needle}", obs)
        if uia_res.verified:
            return uia_res
        ocr_res = verify_expectation(f"ocr_contains:{needle}", obs)
        if ocr_res.verified:
            return ocr_res
        return VerificationOutcome(False, f"Neither UIA nor OCR confirmed {needle!r} on screen.")

    if kind == "frame_changed":
        if pixel_delta >= 0.002:
            return VerificationOutcome(True, f"Visual frame changed (delta={pixel_delta:.4f}).")
        return VerificationOutcome(False, f"No visual frame change (delta={pixel_delta:.4f}).")

    return VerificationOutcome(False, f"Unknown verification predicate: {spec!r}")
