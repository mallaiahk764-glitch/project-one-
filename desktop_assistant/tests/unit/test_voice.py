"""Unit tests for M5 voice subsystem: command guards, VAD, barge-in & Push-to-Talk."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np
import pytest

from localdesk.core.config import AppConfig
from localdesk.core.orchestrator import Orchestrator
from localdesk.voice.audio_io import MicrophoneRecorder, resample_to_16k
from localdesk.voice.commands import VoiceControlCommand, match_voice_command
from localdesk.voice.controller import VoiceController
from localdesk.voice.stt import MockSTT, WindowsSapiSTT, pcm_float32_to_int16_bytes
from localdesk.voice.tts import MockTTS, WindowsSapiTTS
from localdesk.voice.vad import EnergyVAD


class _FakeInputStream:
    """In-memory fake sounddevice.InputStream for headless tests."""

    def __init__(
        self,
        *,
        samplerate: int,
        channels: int,
        dtype: str,
        callback: Callable[[np.ndarray, int, object, object], None],
    ) -> None:
        self.samplerate = samplerate
        self.channels = channels
        self.dtype = dtype
        self.callback = callback
        self.started = False
        self.stopped = False
        self.closed = False

    def start(self) -> None:
        self.started = True

    def emit(self, chunk: np.ndarray) -> None:
        self.callback(chunk, len(chunk), None, None)

    def stop(self) -> None:
        self.stopped = True

    def close(self) -> None:
        self.closed = True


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


def test_microphone_recorder_cap_resample_and_abort() -> None:
    streams: list[_FakeInputStream] = []

    def factory(**kwargs: Any) -> _FakeInputStream:
        s = _FakeInputStream(**kwargs)
        streams.append(s)
        return s

    rec = MicrophoneRecorder(sample_rate=16000, max_seconds=1.0, stream_factory=factory)
    assert rec.is_recording is False
    rec.start()
    assert rec.is_recording is True
    streams[-1].emit(np.full((12000, 1), 0.25, dtype=np.float32))
    streams[-1].emit(np.full((10000, 1), 0.25, dtype=np.float32))
    pcm = rec.stop()
    assert rec.is_recording is False
    assert pcm.shape == (16000,)  # Capped at 1.0s
    assert streams[-1].stopped is True and streams[-1].closed is True

    # Abort drops in-memory audio immediately
    rec.start()
    streams[-1].emit(np.full((4000, 1), 0.25, dtype=np.float32))
    rec.abort()
    assert rec.is_recording is False
    assert rec.stop().size == 0

    # Resample helper converts 48 kHz -> 16 kHz cleanly
    hi = np.linspace(-0.5, 0.5, 4800, dtype=np.float32)
    lo = resample_to_16k(hi, 48000)
    assert lo.shape == (1600,)


def test_orchestrator_push_to_talk_routes_command_and_stop(temp_config: AppConfig) -> None:
    streams: list[_FakeInputStream] = []

    def factory(**kwargs: Any) -> _FakeInputStream:
        s = _FakeInputStream(**kwargs)
        streams.append(s)
        return s

    stt = MockSTT("Open Notepad and type Hello.")
    tts = MockTTS()
    rec = MicrophoneRecorder(stream_factory=factory)
    orch = Orchestrator(temp_config, stt_engine=stt, tts_engine=tts, mic_recorder=rec)
    orch.start()
    try:
        orch.set_monitoring(True)
        ok, _msg = orch.start_voice_recording()
        assert ok is True and rec.is_recording is True
        streams[-1].emit(np.full((4800, 1), 0.2, dtype=np.float32))
        transcript, cmd = orch.stop_voice_recording_and_submit()
        assert transcript == "Open Notepad and type Hello."
        assert cmd == VoiceControlCommand.NONE
        assert stt.calls == 1

        # Emergency stop aborts active microphone capture immediately
        ok2, _msg2 = orch.start_voice_recording()
        assert ok2 is True and rec.is_recording is True
        orch.emergency_stop("test_abort")
        assert rec.is_recording is False
        assert streams[-1].closed is True

        # Voice stop command works once reset
        orch.reset_emergency_stop()
        stt.canned_transcript = "stop"
        assert orch.start_voice_recording()[0] is True
        streams[-1].emit(np.full((4800, 1), 0.2, dtype=np.float32))
        t_stop, c_stop = orch.stop_voice_recording_and_submit()
        assert t_stop == "stop" and c_stop == VoiceControlCommand.STOP
        assert orch.state.emergency_stop is True
    finally:
        orch.shutdown()


def test_windows_sapi_pcm_conversion_and_platform_guard() -> None:
    arr = np.array([-1.5, -1.0, 0.0, 1.0, 1.5], dtype=np.float32)
    raw = pcm_float32_to_int16_bytes(arr)
    decoded = np.frombuffer(raw, dtype="<i2")
    assert decoded.tolist() == [-32767, -32767, 0, 32767, 32767]

    stt_linux = WindowsSapiSTT(platform_override="linux")
    ok, msg = stt_linux.is_available()
    assert ok is False and "Windows" in msg

    tts_linux = WindowsSapiTTS(platform_override="linux")
    ok_tts, msg_tts = tts_linux.is_available()
    assert ok_tts is False and "Windows" in msg_tts
    assert tts_linux.speak("hello") is False


def test_audio_normalization_and_filler_voice_commands() -> None:
    from localdesk.voice.stt import normalize_pcm_for_stt, pcm_stats, prepare_pcm_for_sapi

    quiet = np.full(1600, 0.05, dtype=np.float32)
    quiet[::2] = -0.05
    dur_s, rms, peak = pcm_stats(quiet)
    assert abs(dur_s - 0.1) < 1e-4 and abs(peak - 0.05) < 1e-4 and rms > 0.04

    boosted = normalize_pcm_for_stt(quiet)
    assert float(np.max(np.abs(boosted))) > 0.70

    # Pure floor noise stays quiet (not amplified into clipping)
    tiny = np.full(1600, 0.001, dtype=np.float32)
    tiny[::2] = -0.001
    assert float(np.max(np.abs(normalize_pcm_for_stt(tiny)))) < 0.01

    # Trailing 500 ms silence appended for SAPI final-word flush
    sapi_bytes = prepare_pcm_for_sapi(quiet, tail_silence_ms=500)
    assert len(sapi_bytes) == (1600 + 8000) * 2

    # Polite/wake fillers & punctuation handled cleanly while keeping negative guard
    assert match_voice_command("Hey, please stop.") == VoiceControlCommand.STOP
    assert match_voice_command("Stop listening!") == VoiceControlCommand.STOP
    assert match_voice_command("Ok resume please") == VoiceControlCommand.RESUME
    assert match_voice_command("Hey don't stop") == VoiceControlCommand.NONE


def test_onnx_asr_stt_wrapper_with_mock_loader() -> None:
    from localdesk.voice.stt import OnnxAsrSTT

    calls: list[tuple[int, int, str]] = []

    class _FakeOnnxModel:
        def recognize(self, waveform: np.ndarray, *, sample_rate: int, language: str) -> str:
            calls.append((waveform.size, sample_rate, language))
            return "Open Notepad."

    stt = OnnxAsrSTT(
        "whisper-base",
        quantization="int8",
        model_loader=_FakeOnnxModel,
    )
    ok, msg = stt.is_available()
    assert ok is True and "whisper-base" in msg
    assert stt.name == "onnx-asr:whisper-base:int8"
    audio = np.full(1600, 0.05, dtype=np.float32)
    audio[::2] = -0.05
    assert stt.transcribe(audio, language="en") == "Open Notepad."
    assert calls == [(1600, 16000, "en")]
    stt.close()
    assert stt._model is None

