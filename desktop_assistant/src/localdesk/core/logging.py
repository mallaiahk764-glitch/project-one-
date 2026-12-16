"""Structured JSONL logging with automatic secret/PII redaction."""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"), "[REDACTED_GH_TOKEN]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED_AWS_KEY]"),
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9\-._~+/]+=*"), r"\1[REDACTED_TOKEN]"),
    (
        re.compile(r"(?i)(password|passwd|secret|api[_-]?key|token)\s*([:=])\s*['\"]?[^\s,'\";}]+"),
        r"\1\2[REDACTED]",
    ),
    (
        re.compile(r"\beyJ[A-Za-z0-9_\-]+\.eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\b"),
        "[REDACTED_JWT]",
    ),
)


def scrub_secrets(text: str) -> str:
    """Replace common secret/credential patterns with redaction placeholders."""
    cleaned = text
    for pattern, replacement in _SECRET_PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned


def scrub_obj(value: Any) -> Any:
    """Recursively scrub secrets inside strings, lists, and dicts."""
    if isinstance(value, str):
        return scrub_secrets(value)
    if isinstance(value, dict):
        return {str(k): scrub_obj(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [scrub_obj(item) for item in value]
    return value


class JsonlRedactingFormatter(logging.Formatter):
    """Formats log records as single-line JSON with secret redaction."""

    def __init__(self, *, redact: bool = True) -> None:
        super().__init__()
        self._redact = redact

    def format(self, record: logging.LogRecord) -> str:
        message = record.getMessage()
        if self._redact:
            message = scrub_secrets(message)
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "thread": record.threadName,
            "msg": message,
        }
        if record.exc_info:
            tb = self.formatException(record.exc_info)
            payload["exc"] = scrub_secrets(tb) if self._redact else tb
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(log_dir: Path, *, level: str = "INFO", redact: bool = True) -> Path:
    """Configure rotating JSONL file logging plus stderr handler."""
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "localdesk.jsonl"

    root = logging.getLogger("localdesk")
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    root.handlers.clear()

    file_handler = RotatingFileHandler(
        log_path,
        maxBytes=10 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setFormatter(JsonlRedactingFormatter(redact=redact))
    root.addHandler(file_handler)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    )
    root.addHandler(stream_handler)
    return log_path
