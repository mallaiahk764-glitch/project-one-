"""Unit tests for M5 voice subsystem: command guards, VAD, barge-in & PyAV guard."""

from __future__ import annotations

import numpy as np
import pytest

from localdesk.voice.commands import VoiceControlCommand, match_voice_command
from localdesk.voice.controller import VoiceController
from localdesk.voice.stt import MockSTT
from localdesk.voice.tts import MockTTS
from localdesk.voice.vad import EnergyVAD


@pytest.mark.parametrize(
    "text,expected",
    [
        ("stop", VoiceControlCommand.STOP),
        ("Emergency stop!", VoiceControlCommand.STOP),
        ("cancel task", VoiceControlCommand.STOP),
        ("pause please", VoiceControlCommand.PAUSE),
        ("hold on", VoiceControlCommand.PAUSE),
        ("resume", VoiceControlCommand.RESUME),
        ("don't stop the music", VoiceControlCommand.NONE),
        ("Open Notepad and type Hello", VoiceControlCommand.NONE),
    ],
)
def test_match_voice_command(text: str, expected: VoiceControlCommand) -> None:
    assert match_voice_command(text) == expected


def test_voice_controller_intercepts_stop_and_barge_in() -> None:
    stops: list[str] = []
    cmds: list[str] = []
    tts = MockTTS()
    stt = MockSTT("Emergency stop!")
    vc = VoiceController(
        stt,
        tts,
        on_stop=stops.append,
        on_command_text=cmds.append,
    )
    loud_pcm = np.full(4800, 0.2, dtype=np.float32)
    transcript, cmd = vc.handle_audio_buffer(loud_pcm)
    assert transcript == "Emergency stop!"
    assert cmd == VoiceControlCommand.STOP
    assert stops == ["voice_command"]
    assert cmds == []
    assert tts.stop_calls == 1  # Barge-in stopped ongoing speech

    # Silence skipped by VAD without invoking STT
    silent = np.zeros(4800, dtype=np.float32)
    assert EnergyVAD().has_speech(silent) is False
    t2, c2 = vc.handle_audio_buffer(silent)
    assert t2 == "" and c2 == VoiceControlCommand.NONE
    assert stt.calls == 1
