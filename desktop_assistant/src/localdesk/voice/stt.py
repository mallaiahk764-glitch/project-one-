"""STT port & faster-whisper CPU int8 adapter (guards PyAV < 19 compatibility)."""

from __future__ import annotations

import importlib.util
import logging
from typing import Any, Protocol

import numpy as np

log = logging.getLogger(__name__)


class STTPort(Protocol):
    @property
    def name(self) -> str: ...
    def is_available(self) -> tuple[bool, str]: ...
    def transcribe(self, pcm_16k: np.ndarray, *, language: str = "en") -> str: ...


def check_pyav_compat() -> tuple[bool, str]:
    """Warn if PyAV >= 19 is installed (breaks faster-whisper 1.2.1 metadata_errors arg)."""
    if importlib.util.find_spec("av") is None:
        return True, "av not installed yet"
    try:
        import av

        major = int(str(av.__version__).split(".", 1)[0])
        if major >= 19:
            return False, f"PyAV {av.__version__} breaks faster-whisper; pin 'av>=11,<19'."
        return True, f"PyAV {av.__version__} compatible."
    except Exception as exc:
        return False, str(exc)


class FasterWhisperSTT:
    """Lazy-loaded local Whisper (CTranslate2 CPU int8) wrapper."""

    def __init__(self, model_size: str = "base.en") -> None:
        self.model_size = model_size
        self._model: Any = None

    @property
    def name(self) -> str:
        return f"faster-whisper:{self.model_size}"

    def is_available(self) -> tuple[bool, str]:
        if importlib.util.find_spec("faster_whisper") is None:
            return False, "faster-whisper not installed (optional extra: .[voice])"
        ok, detail = check_pyav_compat()
        if not ok:
            return False, detail
        return True, f"faster-whisper ({self.model_size}) ready ({detail})."

    def transcribe(self, pcm_16k: np.ndarray, *, language: str = "en") -> str:
        ok, detail = self.is_available()
        if not ok:
            raise RuntimeError(detail)
        if self._model is None:
            from faster_whisper import WhisperModel

            self._model = WhisperModel(self.model_size, device="cpu", compute_type="int8")
        audio = np.asarray(pcm_16k, dtype=np.float32)
        segments, _info = self._model.transcribe(audio, language=language, beam_size=1)
        return " ".join(str(seg.text).strip() for seg in segments).strip()


class MockSTT:
    """Deterministic STT fake for headless unit/integration tests."""

    def __init__(self, canned_transcript: str = "") -> None:
        self.canned_transcript = canned_transcript
        self.calls = 0

    @property
    def name(self) -> str:
        return "mock_stt"

    def is_available(self) -> tuple[bool, str]:
        return True, "Mock STT active"

    def transcribe(self, pcm_16k: np.ndarray, *, language: str = "en") -> str:
        self.calls += 1
        return self.canned_transcript
