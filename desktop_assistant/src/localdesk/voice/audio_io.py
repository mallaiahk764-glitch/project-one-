"""sounddevice audio I/O helpers (in-memory-only Push-to-Talk, zero disk audio files)."""

from __future__ import annotations

import importlib.util
import threading
from collections.abc import Callable
from typing import Any

import numpy as np

TARGET_SAMPLE_RATE = 16000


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


def resample_to_16k(pcm: np.ndarray, src_rate: int) -> np.ndarray:
    """Linearly resample a mono float32 waveform to 16 kHz for Whisper STT."""
    mono = np.asarray(pcm, dtype=np.float32).reshape(-1)
    if mono.size == 0 or src_rate == TARGET_SAMPLE_RATE or src_rate <= 0:
        return mono
    duration_sec = mono.size / float(src_rate)
    target_len = max(1, int(round(duration_sec * TARGET_SAMPLE_RATE)))
    src_x = np.linspace(0.0, 1.0, num=mono.size, endpoint=False)
    dst_x = np.linspace(0.0, 1.0, num=target_len, endpoint=False)
    return np.asarray(np.interp(dst_x, src_x, mono), dtype=np.float32)


class MicrophoneRecorder:
    """Thread-safe in-memory Push-to-Talk microphone recorder with a hard duration cap."""

    def __init__(
        self,
        *,
        sample_rate: int = TARGET_SAMPLE_RATE,
        max_seconds: float = 30.0,
        stream_factory: Callable[..., Any] | None = None,
    ) -> None:
        self.sample_rate = sample_rate
        self.max_seconds = max(1.0, float(max_seconds))
        self._stream_factory = stream_factory
        self._lock = threading.RLock()
        self._stream: Any = None
        self._chunks: list[np.ndarray] = []
        self._collected_samples = 0
        self._active_rate = sample_rate
        self._recording = False

    @property
    def is_recording(self) -> bool:
        with self._lock:
            return self._recording

    def _on_audio(
        self,
        indata: np.ndarray,
        frames: int,
        time_info: object,
        status: object,
    ) -> None:
        del frames, time_info, status
        mono = np.asarray(indata, dtype=np.float32)
        if mono.ndim > 1:
            mono = mono[:, 0]
        mono = mono.copy()
        with self._lock:
            if not self._recording:
                return
            max_samples = int(self._active_rate * self.max_seconds)
            remaining = max_samples - self._collected_samples
            if remaining <= 0:
                return
            if mono.size > remaining:
                mono = mono[:remaining]
            self._chunks.append(mono)
            self._collected_samples += int(mono.size)

    def _open_stream(self, rate: int) -> Any:
        if self._stream_factory is not None:
            return self._stream_factory(
                samplerate=rate,
                channels=1,
                dtype="float32",
                callback=self._on_audio,
            )
        if importlib.util.find_spec("sounddevice") is None:
            raise RuntimeError("sounddevice not installed (optional extra: .[voice])")
        import sounddevice as sd

        return sd.InputStream(
            samplerate=rate,
            channels=1,
            dtype="float32",
            callback=self._on_audio,
        )

    def _default_input_rate(self) -> int | None:
        if self._stream_factory is not None or importlib.util.find_spec("sounddevice") is None:
            return None
        try:
            import sounddevice as sd

            info = sd.query_devices(kind="input")
            return int(float(info["default_samplerate"]))
        except Exception:
            return None

    def start(self) -> None:
        self.abort()
        with self._lock:
            self._chunks = []
            self._collected_samples = 0
            self._active_rate = self.sample_rate
            self._recording = True
        try:
            stream = self._open_stream(self.sample_rate)
            stream.start()
        except Exception:
            fallback_rate = self._default_input_rate()
            if fallback_rate is None or fallback_rate == self.sample_rate:
                self.abort()
                raise
            try:
                with self._lock:
                    self._active_rate = fallback_rate
                stream = self._open_stream(fallback_rate)
                stream.start()
            except Exception:
                self.abort()
                raise
        with self._lock:
            self._stream = stream

    def stop(self) -> np.ndarray:
        """Stop capturing, close the stream, and return mono 16 kHz float32 PCM."""
        with self._lock:
            self._recording = False
            stream = self._stream
            self._stream = None
            chunks = self._chunks
            self._chunks = []
            self._collected_samples = 0
            rate = self._active_rate
        if stream is not None:
            try:
                stream.stop()
            finally:
                stream.close()
        if not chunks:
            return np.zeros(0, dtype=np.float32)
        raw = np.concatenate(chunks)
        return resample_to_16k(raw, rate)

    def abort(self) -> None:
        """Immediately stop recording and drop the in-memory audio buffer."""
        with self._lock:
            self._recording = False
            stream = self._stream
            self._stream = None
            self._chunks = []
            self._collected_samples = 0
        if stream is not None:
            try:
                stream.stop()
            except Exception:
                pass  # noqa: S110
            try:
                stream.close()
            except Exception:
                pass  # noqa: S110
