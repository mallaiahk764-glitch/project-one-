"""Unit test for read-only inspect_windows_env.py diagnostic script."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def test_inspect_windows_env_outputs_valid_json() -> None:
    script = Path(__file__).resolve().parents[2] / "scripts" / "inspect_windows_env.py"
    proc = subprocess.run(  # noqa: S603
        [sys.executable, str(script)],
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )
    data = json.loads(proc.stdout)
    assert data["schema_version"] == 1
    assert "platform" in data
    assert "memory" in data
    assert "disk" in data
    assert "tools" in data
    assert data["checks"]["ollama_loopback_safe"] is True
