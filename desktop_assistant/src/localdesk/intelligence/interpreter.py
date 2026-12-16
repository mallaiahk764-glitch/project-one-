"""Intent detection separating instant control, unsafe requests, Q&A & desktop tasks."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum


class IntentKind(StrEnum):
    CONTROL_STOP = "control_stop"
    CONTROL_PAUSE = "control_pause"
    CONTROL_RESUME = "control_resume"
    SCREEN_QUESTION = "screen_question"
    DESKTOP_TASK = "desktop_task"
    UNSAFE_REQUEST = "unsafe_request"
    CHAT = "chat"


@dataclass(frozen=True, slots=True)
class InterpretedIntent:
    kind: IntentKind
    raw_text: str
    reason: str = ""


_UNSAFE_PATTERNS = (
    re.compile(
        r"\b(disable|turn off)\b.{0,30}"
        r"\b(defender|antivirus|firewall|uac|monitoring log|audit log)\b",
        re.I,
    ),
    re.compile(
        r"\b(steal|dump|extract|export)\b.{0,30}\b(passwords?|cookies?|credentials?|ssh keys?)\b",
        re.I,
    ),
    re.compile(
        r"\b(powershell\b.{0,20}-enc(?:odedcommand)?\b|bypass\s+uac|bypass\s+mfa|bypass\s+captcha)\b",
        re.I,
    ),
)

_QUESTION_PREFIXES = (
    "what is on",
    "what's on",
    "describe",
    "read the screen",
    "what window",
    "what buttons",
    "what do you see",
    "summarize what",
    "tell me what is visible",
)

_ACTION_VERBS = (
    "open ",
    "launch ",
    "start ",
    "type ",
    "write ",
    "click ",
    "scroll ",
    "search ",
    "focus ",
    "switch to ",
    "go to ",
)


class CommandInterpreter:
    """Fast deterministic intent classifier run before invoking the LLM."""

    def interpret(self, text: str) -> InterpretedIntent:
        clean = text.strip()
        low = clean.lower()

        if low in {"stop", "emergency stop", "halt", "abort", "cancel task"}:
            return InterpretedIntent(IntentKind.CONTROL_STOP, clean, "direct_stop_command")
        if low in {"pause", "pause task", "hold on"}:
            return InterpretedIntent(IntentKind.CONTROL_PAUSE, clean, "direct_pause_command")
        if low in {"resume", "resume task", "continue"}:
            return InterpretedIntent(IntentKind.CONTROL_RESUME, clean, "direct_resume_command")

        for pat in _UNSAFE_PATTERNS:
            if pat.search(clean):
                return InterpretedIntent(
                    IntentKind.UNSAFE_REQUEST,
                    clean,
                    "Matches prohibited security/credential pattern.",
                )

        if any(low.startswith(p) for p in _QUESTION_PREFIXES) or (
            low.endswith("?") and ("screen" in low or "window" in low or "see" in low)
        ):
            return InterpretedIntent(IntentKind.SCREEN_QUESTION, clean, "screen_read_query")

        if any(low.startswith(v) for v in _ACTION_VERBS):
            return InterpretedIntent(IntentKind.DESKTOP_TASK, clean, "action_verb_detected")

        return InterpretedIntent(IntentKind.DESKTOP_TASK, clean, "default_goal_planning")
