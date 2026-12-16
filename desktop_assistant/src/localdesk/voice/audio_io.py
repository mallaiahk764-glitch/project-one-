"""sounddevice audio I/O helper (gracefully reports unavailable when mic/PortAudio missing)."""

from __future__ import annotations

import importlib.util
from typing import Any


def sounddevice_status() -> tuple[bool, str]:
    if importlib.util.find_spec("sounddevice") is None:
        return False, "sounddevice not installed (optional extra: .[voice])"
    try:
        import sounddevice as sd

        devices: list[dict[str, Any]] = list(sd.query_devices())
        inputs = [d for d in devices if int(d.get("max_input_channels", 0)) > 0]
        if not inputs:
            return False, "No microphone input device detected."
        return True, f"Audio ready ({len(inputs)} input device(s))."
    except Exception as exc:
        return False, f"Audio probe failed ({type(exc).__name__}): {exc}"


def list_input_devices() -> list[str]:
    if importlib.util.find_spec("sounddevice") is None:
        return []
    try:
        import sounddevice as sd

        return [
            str(d["name"]) for d in sd.query_devices() if int(d.get("max_input_channels", 0)) > 0
        ]
    except Exception:
        return []
