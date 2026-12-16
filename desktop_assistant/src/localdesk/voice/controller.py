"""VoiceController managing push-to-talk, fast stop/pause/resume & TTS barge-in."""

from __future__ import annotations

from collections.abc import Callable

import numpy as np

from localdesk.voice.commands import VoiceControlCommand, match_voice_command
from localdesk.voice.stt import STTPort
from localdesk.voice.tts import TTSPort
from localdesk.voice.vad import EnergyVAD


class VoiceController:
    """In-memory-only push-to-talk controller with direct safety command interception."""

    def __init__(
        self,
        stt: STTPort,
        tts: TTSPort,
        *,
        vad: EnergyVAD | None = None,
        on_stop: Callable[[str], object] | None = None,
        on_pause: Callable[[], object] | None = None,
        on_resume: Callable[[], object] | None = None,
        on_command_text: Callable[[str], object] | None = None,
    ) -> None:
        self.stt = stt
        self.tts = tts
        self.vad = vad or EnergyVAD()
        self._on_stop = on_stop
        self._on_pause = on_pause
        self._on_resume = on_resume
        self._on_command_text = on_command_text
        self.muted = False

    def handle_audio_buffer(
        self,
        pcm_16k: np.ndarray,
        *,
        language: str = "en",
        skip_vad: bool = False,
    ) -> tuple[str, VoiceControlCommand]:
        """Transcribe an in-memory PCM buffer and route stop/pause/resume immediately."""
        # Barge-in: cancel ongoing TTS immediately when user speaks.
        self.tts.stop()
        if not skip_vad and not self.vad.has_speech(pcm_16k):
            return "", VoiceControlCommand.NONE
        transcript = self.stt.transcribe(pcm_16k, language=language).strip()
        cmd = match_voice_command(transcript)
        if cmd == VoiceControlCommand.STOP:
            if self._on_stop is not None:
                self._on_stop("voice_command")
            return transcript, cmd
        if cmd == VoiceControlCommand.PAUSE:
            if self._on_pause is not None:
                self._on_pause()
            return transcript, cmd
        if cmd == VoiceControlCommand.RESUME:
            if self._on_resume is not None:
                self._on_resume()
            return transcript, cmd
        if transcript and self._on_command_text is not None:
            self._on_command_text(transcript)
        return transcript, VoiceControlCommand.NONE

    def speak(self, text: str) -> bool:
        if self.muted or not text.strip():
            return False
        return self.tts.speak(text)

    def stop_speaking(self) -> None:
        self.tts.stop()
