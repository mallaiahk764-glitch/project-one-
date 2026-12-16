"""Fast-path deterministic voice command interceptor (bypasses LLM completely!)."""

from __future__ import annotations

import re
from enum import StrEnum


class VoiceControlCommand(StrEnum):
    NONE = "none"
    STOP = "stop"
    PAUSE = "pause"
    RESUME = "resume"


_NEGATIVE_STOP_RE = re.compile(r"\b(don't|do not|never|won't|can't)\s+stop\b", re.I)

_STOP_PATTERNS = (
    re.compile(
        r"^\s*(?:emergency\s+)?stop(?:\s+(?:now|everything|all|task|please))?\s*[.!]?\s*$",
        re.I,
    ),
    re.compile(r"^\s*(?:halt|abort(?:\s+task)?|cancel\s+task)\s*[.!]?\s*$", re.I),
)

_PAUSE_PATTERNS = (
    re.compile(
        r"^\s*(?:pause(?:\s+task|\s+please)?|hold\s+on|wait\s+a\s+second)\s*[.!]?\s*$",
        re.I,
    ),
)

_RESUME_PATTERNS = (
    re.compile(
        r"^\s*(?:resume(?:\s+task|\s+please)?|continue(?:\s+task)?|unpause)\s*[.!]?\s*$",
        re.I,
    ),
)


def match_voice_command(transcript: str) -> VoiceControlCommand:
    """Match direct stop/pause/resume utterances without risking false triggers."""
    text = transcript.strip()
    if not text:
        return VoiceControlCommand.NONE
    if _NEGATIVE_STOP_RE.search(text):
        return VoiceControlCommand.NONE
    for pat in _STOP_PATTERNS:
        if pat.match(text):
            return VoiceControlCommand.STOP
    for pat in _PAUSE_PATTERNS:
        if pat.match(text):
            return VoiceControlCommand.PAUSE
    for pat in _RESUME_PATTERNS:
        if pat.match(text):
            return VoiceControlCommand.RESUME
    return VoiceControlCommand.NONE
