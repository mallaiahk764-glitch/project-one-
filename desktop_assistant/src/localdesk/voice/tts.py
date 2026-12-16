"""Local TTS port: Kokoro-82M (Apache-2.0) primary, eSpeak NG CLI fallback, cancellable."""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import threading
from typing import Protocol


class TTSPort(Protocol):
    @property
    def name(self) -> str: ...
    def is_available(self) -> tuple[bool, str]: ...
    def speak(self, text: str) -> bool: ...
    def stop(self) -> None: ...


class EspeakNGFallbackTTS:
    """Zero-PyTorch local TTS fallback using already-installed eSpeak NG CLI (shell=False)."""

    def __init__(self, espeak_path: str = "") -> None:
        self._espeak_path = espeak_path
        self._lock = threading.RLock()
        self._proc: subprocess.Popen[bytes] | None = None

    @property
    def name(self) -> str:
        return "espeak-ng"

    def _binary(self) -> str | None:
        if self._espeak_path:
            return self._espeak_path
        return shutil.which("espeak-ng") or shutil.which("espeak")

    def is_available(self) -> tuple[bool, str]:
        binary = self._binary()
        if not binary:
            return False, "espeak-ng not found on PATH."
        return True, f"espeak-ng ready at {binary}"

    def speak(self, text: str) -> bool:
        binary = self._binary()
        clean = text.strip()
        if not binary or not clean:
            return False
        self.stop()
        with self._lock:
            self._proc = subprocess.Popen(  # noqa: S603
                [binary, clean],
                shell=False,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            proc = self._proc
        rc = proc.wait()
        with self._lock:
            if self._proc is proc:
                self._proc = None
        return rc == 0

    def stop(self) -> None:
        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                self._proc.terminate()
            self._proc = None


class KokoroTTS:
    """Lazy-loaded Kokoro-82M (Apache-2.0, uses espeak-ng) with instant barge-in cancel."""

    def __init__(self, voice: str = "af_heart") -> None:
        self.voice = voice
        self._stop_flag = threading.Event()

    @property
    def name(self) -> str:
        return f"kokoro:{self.voice}"

    def is_available(self) -> tuple[bool, str]:
        if importlib.util.find_spec("kokoro") is None:
            return False, "kokoro not installed (optional extra: .[voice])"
        if importlib.util.find_spec("sounddevice") is None:
            return False, "sounddevice required for Kokoro playback"
        if not (shutil.which("espeak-ng") or shutil.which("espeak")):
            return False, "espeak-ng required by Kokoro phonemizer"
        return True, f"Kokoro-82M ({self.voice}) ready."

    def speak(self, text: str) -> bool:
        ok, detail = self.is_available()
        if not ok:
            raise RuntimeError(detail)
        self._stop_flag.clear()
        import sounddevice as sd
        from kokoro import KPipeline

        pipeline = KPipeline(lang_code="a")
        for _gs, _ps, audio in pipeline(text, voice=self.voice):
            if self._stop_flag.is_set():
                sd.stop()
                return False
            sd.play(audio, 24000)
            sd.wait()
        return True

    def stop(self) -> None:
        self._stop_flag.set()
        try:
            import sounddevice as sd

            sd.stop()
        except Exception:
            return


class MockTTS:
    def __init__(self) -> None:
        self.spoken: list[str] = []
        self.stop_calls = 0

    @property
    def name(self) -> str:
        return "mock_tts"

    def is_available(self) -> tuple[bool, str]:
        return True, "Mock TTS active"

    def speak(self, text: str) -> bool:
        self.spoken.append(text)
        return True

    def stop(self) -> None:
        self.stop_calls += 1
