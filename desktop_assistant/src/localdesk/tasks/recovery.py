"""Bounded recovery tracker (refocus, wait, replan caps — never infinite loops)."""

from __future__ import annotations

from dataclasses import dataclass, field

from localdesk.intelligence.error_analyzer import ErrorAnalyzer, ErrorDiagnosis, FailureClass


@dataclass
class RecoveryManager:
    max_refocus_per_step: int = 2
    max_retries_per_step: int = 2
    max_steps_per_task: int = 25
    analyzer: ErrorAnalyzer = field(default_factory=ErrorAnalyzer)
    _attempts: dict[int, int] = field(default_factory=dict)

    def reset(self) -> None:
        self._attempts.clear()

    def assess(
        self, step_index: int, error_text: str, evidence: str = ""
    ) -> tuple[bool, ErrorDiagnosis]:
        """Return (should_retry, diagnosis)."""
        diag = self.analyzer.diagnose(error_text, evidence)
        used = self._attempts.get(step_index, 0)
        if not diag.recoverable:
            return False, diag
        cap = (
            self.max_refocus_per_step
            if diag.failure_class == FailureClass.FOCUS_LOST
            else self.max_retries_per_step
        )
        if used >= cap:
            return False, diag
        self._attempts[step_index] = used + 1
        return True, diag
