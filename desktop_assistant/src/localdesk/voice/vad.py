"""Lightweight RMS energy VAD (zero PyTorch overhead; Silero ONNX optional later)."""

from __future__ import annotations

import numpy as np


class EnergyVAD:
    """Detects speech activity on 16 kHz mono float32 PCM frames."""

    def __init__(self, threshold_rms: float = 0.015, *, min_ratio: float = 0.05) -> None:
        self.threshold_rms = max(0.001, threshold_rms)
        self.min_ratio = max(0.005, min(1.0, min_ratio))

    def frame_rms(self, pcm: np.ndarray) -> float:
        if pcm.size == 0:
            return 0.0
        arr = np.asarray(pcm, dtype=np.float32)
        return float(np.sqrt(np.mean(arr * arr)))

    def is_speech(self, pcm: np.ndarray) -> bool:
        return self.frame_rms(pcm) >= self.threshold_rms

    def has_speech(self, pcm: np.ndarray, *, min_ratio: float | None = None) -> bool:
        if pcm.size == 0:
            return False
        chunk = 480  # 30 ms at 16 kHz
        n_chunks = max(1, pcm.size // chunk)
        speech_hits = 0
        for idx in range(n_chunks):
            seg = pcm[idx * chunk : (idx + 1) * chunk]
            if self.is_speech(seg):
                speech_hits += 1
        target_ratio = self.min_ratio if min_ratio is None else min_ratio
        return (speech_hits / n_chunks) >= target_ratio
