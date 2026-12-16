"""Deterministic failure classification & bounded recovery suggestions."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class FailureClass(StrEnum):
    APP_DELAY = "app_delay"
    FOCUS_LOST = "focus_lost"
    ELEMENT_MISSING = "element_missing"
    TEXT_MISMATCH = "text_mismatch"
    UNEXPECTED_DIALOG = "unexpected_dialog"
    MODEL_ERROR = "model_error"
    STOPPED = "stopped"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class ErrorDiagnosis:
    failure_class: FailureClass
    recoverable: bool
    suggested_action: str


class ErrorAnalyzer:
    def diagnose(self, error_text: str, evidence: str = "") -> ErrorDiagnosis:
        blob = f"{error_text} {evidence}".lower()
        if "emergency stop" in blob:
            return ErrorDiagnosis(FailureClass.STOPPED, False, "abort")
        if "dialog" in blob or "uac" in blob or "permission prompt" in blob:
            return ErrorDiagnosis(FailureClass.UNEXPECTED_DIALOG, False, "ask_user")
        if "timed out waiting" in blob:
            return ErrorDiagnosis(FailureClass.APP_DELAY, True, "wait_and_reobserve")
        if "foreground process" in blob or "focus" in blob:
            return ErrorDiagnosis(FailureClass.FOCUS_LOST, True, "refocus")
        if "neither uia nor ocr" in blob or "mismatch" in blob or "incomplete typing" in blob:
            return ErrorDiagnosis(FailureClass.TEXT_MISMATCH, False, "ask_user")
        if "element" in blob or "not found" in blob:
            return ErrorDiagnosis(FailureClass.ELEMENT_MISSING, True, "replan")
        if "ollama" in blob or "json" in blob:
            return ErrorDiagnosis(FailureClass.MODEL_ERROR, True, "retry_or_fallback")
        return ErrorDiagnosis(FailureClass.UNKNOWN, False, "escalate")
