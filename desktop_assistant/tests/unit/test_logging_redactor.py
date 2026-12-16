"""Unit tests for secret redaction in structured JSONL logging."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from localdesk.core.logging import configure_logging, scrub_obj, scrub_secrets


def test_scrub_secrets_redacts_common_patterns() -> None:
    sample = (
        "key=sk-abcdefghijklmnopqrstuvwxyz token=ghp_1234567890123456789012 "
        "aws=AKIAIOSFODNN7EXAMPLE Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.sig "
        "password=myhunter2"
    )
    cleaned = scrub_secrets(sample)
    assert "abcdefghijklmnopqrstuvwxyz" not in cleaned
    assert "ghp_1234567890" not in cleaned
    assert "AKIAIOSFODNN7EXAMPLE" not in cleaned
    assert "myhunter2" not in cleaned
    assert "[REDACTED" in cleaned


def test_scrub_obj_nested() -> None:
    nested = {"a": ["password=abc123", {"k": "sk-0123456789abcdef0123"}]}
    res = scrub_obj(nested)
    assert "abc123" not in str(res)
    assert "0123456789abcdef0123" not in str(res)


def test_jsonl_formatter_writes_redacted_json(tmp_path: Path) -> None:
    log_path = configure_logging(tmp_path, level="INFO", redact=True)
    logger = logging.getLogger("localdesk.test")
    logger.info("auth header Bearer verysecrettoken12345")
    for h in logging.getLogger("localdesk").handlers:
        h.flush()
    lines = log_path.read_text(encoding="utf-8").splitlines()
    assert lines
    entry = json.loads(lines[-1])
    assert entry["level"] == "INFO"
    assert "verysecrettoken12345" not in entry["msg"]
