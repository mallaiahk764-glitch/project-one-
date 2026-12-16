"""STT ports: faster-whisper CPU int8 + Microsoft-signed Windows Speech (SAPI) fallback."""

from __future__ import annotations

import importlib.util
import logging
import shutil
import subprocess
import sys
from typing import Any, Protocol

import numpy as np

log = logging.getLogger(__name__)

_CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

_WIN_SAPI_PROBE_SCRIPT = (
    "Add-Type -AssemblyName System.Speech; "
    "$r = [System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers(); "
    "if ($r.Count -eq 0) { exit 2 }; "
    "$pick = $r | Where-Object { $_.Culture.Name -like 'en-*' } | Select-Object -First 1; "
    "if (-not $pick) { $pick = $r[0] }; "
    "[Console]::Out.Write($pick.Culture.Name)"
)

_WIN_SAPI_RECOGNIZE_SCRIPT = (
    "$ErrorActionPreference = 'Stop'; "
    "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
    "Add-Type -AssemblyName System.Speech; "
    "$ms = New-Object System.IO.MemoryStream; "
    "[Console]::OpenStandardInput().CopyTo($ms); "
    "if ($ms.Length -lt 320) { exit 0 }; "
    "$ms.Position = 0; "
    "$r = [System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers(); "
    "if ($r.Count -eq 0) { throw 'No Windows speech recognizer installed' }; "
    "$pick = $r | Where-Object { $_.Culture.Name -like 'en-*' } | Select-Object -First 1; "
    "if (-not $pick) { $pick = $r[0] }; "
    "$rec = New-Object System.Speech.Recognition.SpeechRecognitionEngine($pick.Id); "
    "$rec.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar)); "
    "$rec.InitialSilenceTimeout = [TimeSpan]::FromSeconds(5); "
    "$rec.EndSilenceTimeout = [TimeSpan]::FromMilliseconds(500); "
    "$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo("
    "16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, "
    "[System.Speech.AudioFormat.AudioChannel]::Mono); "
    "$rec.SetInputToAudioStream($ms, $fmt); "
    "$parts = @(); "
    "for ($i = 0; $i -lt 25 -and $ms.Position -lt $ms.Length; $i++) { "
    "  $res = $rec.Recognize(); "
    "  if ($null -eq $res) { break }; "
    "  if ($res.Text) { $parts += $res.Text } "
    "}; "
    "$rec.Dispose(); $ms.Dispose(); "
    "[Console]::Out.Write(($parts -join ' ').Trim())"
)


class STTPort(Protocol):
    @property
    def name(self) -> str: ...
    def is_available(self) -> tuple[bool, str]: ...
    def transcribe(self, pcm_16k: np.ndarray, *, language: str = "en") -> str: ...


def pcm_float32_to_int16_bytes(pcm_16k: np.ndarray) -> bytes:
    """Convert mono float32 PCM [-1.0, 1.0] into little-endian signed 16-bit PCM bytes."""
    arr = np.asarray(pcm_16k, dtype=np.float32).reshape(-1)
    if arr.size == 0:
        return b""
    clipped = np.clip(arr, -1.0, 1.0)
    return (clipped * 32767.0).astype("<i2").tobytes()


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


class WindowsSapiSTT:
    """Built-in Windows 11 System.Speech offline recognizer (Microsoft-signed, no extra DLLs)."""

    def __init__(
        self,
        *,
        powershell_path: str | None = None,
        platform_override: str | None = None,
    ) -> None:
        self._powershell_path = powershell_path
        self._platform = platform_override if platform_override is not None else sys.platform
        self._cached_status: tuple[bool, str] | None = None

    @property
    def name(self) -> str:
        return "windows-sapi"

    def _powershell(self) -> str | None:
        if self._powershell_path:
            return self._powershell_path
        return shutil.which("powershell.exe") or shutil.which("powershell")

    def is_available(self) -> tuple[bool, str]:
        if self._cached_status is not None:
            return self._cached_status
        if self._platform != "win32":
            res = (False, "Windows Speech (SAPI) is only available on Windows.")
            self._cached_status = res
            return res
        ps_exe = self._powershell()
        if not ps_exe:
            res = (False, "powershell.exe not found on PATH.")
            self._cached_status = res
            return res
        try:
            proc = subprocess.run(  # noqa: S603
                [ps_exe, "-NoProfile", "-NonInteractive", "-Command", _WIN_SAPI_PROBE_SCRIPT],
                shell=False,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=10.0,
                creationflags=_CREATE_NO_WINDOW,
                check=False,
            )
            if proc.returncode == 0:
                culture = proc.stdout.strip() or "default"
                res = (
                    True,
                    f"Windows Speech (SAPI, {culture}) ready (built-in, Smart App Control safe).",
                )
            else:
                detail = (proc.stderr or proc.stdout).strip() or f"exit {proc.returncode}"
                res = (False, f"No Windows Speech recognizer available ({detail}).")
        except Exception as exc:
            res = (False, f"Windows Speech probe failed ({type(exc).__name__}): {exc}")
        self._cached_status = res
        return res

    def transcribe(self, pcm_16k: np.ndarray, *, language: str = "en") -> str:
        del language
        ok, detail = self.is_available()
        if not ok:
            raise RuntimeError(detail)
        ps_exe = self._powershell()
        if not ps_exe:
            raise RuntimeError("powershell.exe not found on PATH.")
        raw_bytes = pcm_float32_to_int16_bytes(pcm_16k)
        if not raw_bytes:
            return ""
        proc = subprocess.run(  # noqa: S603
            [ps_exe, "-NoProfile", "-NonInteractive", "-Command", _WIN_SAPI_RECOGNIZE_SCRIPT],
            shell=False,
            input=raw_bytes,
            capture_output=True,
            timeout=30.0,
            creationflags=_CREATE_NO_WINDOW,
            check=False,
        )
        if proc.returncode != 0:
            err = proc.stderr.decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"Windows Speech failed: {err or proc.returncode}")
        return proc.stdout.decode("utf-8", errors="replace").strip()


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
