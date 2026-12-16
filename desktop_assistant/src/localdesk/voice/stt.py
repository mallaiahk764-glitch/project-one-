"""STT ports: faster-whisper CPU int8 + persistent Windows Speech (SAPI) with command grammar."""

from __future__ import annotations

import importlib.util
import json
import logging
import shutil
import subprocess
import sys
import threading
from typing import Any, Protocol

import numpy as np

log = logging.getLogger(__name__)

_CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

_COMMAND_PHRASES: tuple[str, ...] = (
    "stop",
    "emergency stop",
    "cancel task",
    "pause",
    "resume",
    "open notepad",
    "open notepad and type hello",
    "open photos",
    "open settings",
    "open calculator",
    "open paint",
    "open explorer",
    "open camera",
    "open clock",
    "open snipping tool",
    "open chrome",
    "open edge",
    "open vs code",
    "open word",
    "open excel",
    "open powerpoint",
    "what is on my screen",
    "volume up",
    "volume down",
    "mute",
    "unmute",
    "play pause",
    "next track",
    "previous track",
    "snap window left",
    "snap window right",
    "maximize window",
    "minimize window",
    "lock screen",
)

_WIN_SAPI_PROBE_SCRIPT = (
    "Add-Type -AssemblyName System.Speech; "
    "$r = [System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers(); "
    "if ($r.Count -eq 0) { exit 2 }; "
    "$pick = $r | Where-Object { $_.Culture.Name -like 'en-*' } | Select-Object -First 1; "
    "if (-not $pick) { $pick = $r[0] }; "
    "[Console]::Out.Write($pick.Culture.Name)"
)

_WIN_SAPI_WORKER_SCRIPT = (
    "$ErrorActionPreference = 'Stop'; "
    "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
    "Add-Type -AssemblyName System.Speech; "
    "$r = [System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers(); "
    "if ($r.Count -eq 0) { throw 'No Windows speech recognizer installed' }; "
    "$pick = $r | Where-Object { $_.Culture.Name -like 'en-*' } | Select-Object -First 1; "
    "if (-not $pick) { $pick = $r[0] }; "
    "$rec = New-Object System.Speech.Recognition.SpeechRecognitionEngine($pick.Id); "
    "try { "
    "  $phrases = New-Object System.Speech.Recognition.Choices; "
    "  foreach ($p in @("
    + ", ".join(f"'{p}'" for p in _COMMAND_PHRASES)
    + ")) { $phrases.Add($p) }; "
    "  $gb = New-Object System.Speech.Recognition.GrammarBuilder($phrases); "
    "  $gb.Culture = $pick.Culture; "
    "  $cg = New-Object System.Speech.Recognition.Grammar($gb); "
    "  $cg.Weight = 1.0; $cg.Priority = 10; "
    "  $rec.LoadGrammar($cg); "
    "} catch { }; "
    "$dg = New-Object System.Speech.Recognition.DictationGrammar; "
    "$dg.Weight = 0.6; "
    "$rec.LoadGrammar($dg); "
    "$rec.InitialSilenceTimeout = [TimeSpan]::FromSeconds(4); "
    "$rec.EndSilenceTimeout = [TimeSpan]::FromMilliseconds(450); "
    "$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo("
    "16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, "
    "[System.Speech.AudioFormat.AudioChannel]::Mono); "
    "$stdin = [Console]::OpenStandardInput(); "
    "$lineBuf = New-Object System.Collections.Generic.List[byte]; "
    "[Console]::Out.WriteLine('READY'); [Console]::Out.Flush(); "
    "while ($true) { "
    "  $lineBuf.Clear(); "
    "  while ($true) { "
    "    $b = $stdin.ReadByte(); "
    "    if ($b -lt 0) { $rec.Dispose(); exit 0 }; "
    "    if ($b -eq 10) { break }; "
    "    $lineBuf.Add([byte]$b); "
    "  }; "
    "  $hdr = [System.Text.Encoding]::ASCII.GetString($lineBuf.ToArray()).Trim(); "
    "  if ($hdr -eq 'QUIT') { $rec.Dispose(); exit 0 }; "
    "  $n = 0; if (-not [int]::TryParse($hdr, [ref]$n) -or $n -lt 0) { "
    "    [Console]::Out.WriteLine('{\"text\":\"\"}'); [Console]::Out.Flush(); continue "
    "  }; "
    "  $buf = New-Object byte[] $n; $off = 0; "
    "  while ($off -lt $n) { "
    "    $got = $stdin.Read($buf, $off, $n - $off); "
    "    if ($got -le 0) { break }; "
    "    $off += $got; "
    "  }; "
    "  if ($off -lt 320) { "
    "    [Console]::Out.WriteLine('{\"text\":\"\"}'); [Console]::Out.Flush(); continue "
    "  }; "
    "  $ms = New-Object System.IO.MemoryStream($buf, 0, $off, $false); "
    "  $rec.SetInputToAudioStream($ms, $fmt); "
    "  $parts = @(); "
    "  for ($i = 0; $i -lt 20 -and $ms.Position -lt $ms.Length; $i++) { "
    "    $res = $rec.Recognize(); "
    "    if ($null -eq $res) { break }; "
    "    if ($res.Text) { $parts += $res.Text }; "
    "  }; "
    "  $ms.Dispose(); "
    "  $obj = [pscustomobject]@{ text = (($parts -join ' ').Trim()) }; "
    "  [Console]::Out.WriteLine(($obj | ConvertTo-Json -Compress)); "
    "  [Console]::Out.Flush(); "
    "}"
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
    """Persistent Windows 11 System.Speech worker (command grammar + dictation, zero disk IO)."""

    def __init__(
        self,
        *,
        powershell_path: str | None = None,
        platform_override: str | None = None,
    ) -> None:
        self._powershell_path = powershell_path
        self._platform = platform_override if platform_override is not None else sys.platform
        self._cached_status: tuple[bool, str] | None = None
        self._lock = threading.RLock()
        self._proc: subprocess.Popen[bytes] | None = None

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
                    f"Windows Speech (SAPI, {culture}) ready (persistent + command grammar).",
                )
            else:
                detail = (proc.stderr or proc.stdout).strip() or f"exit {proc.returncode}"
                res = (False, f"No Windows Speech recognizer available ({detail}).")
        except Exception as exc:
            res = (False, f"Windows Speech probe failed ({type(exc).__name__}): {exc}")
        self._cached_status = res
        return res

    def _ensure_worker(self) -> subprocess.Popen[bytes]:
        if self._proc is not None and self._proc.poll() is None:
            return self._proc
        ps_exe = self._powershell()
        if not ps_exe:
            raise RuntimeError("powershell.exe not found on PATH.")
        proc = subprocess.Popen(  # noqa: S603
            [ps_exe, "-NoProfile", "-NonInteractive", "-Command", _WIN_SAPI_WORKER_SCRIPT],
            shell=False,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=_CREATE_NO_WINDOW,
        )
        assert proc.stdout is not None
        ready = proc.stdout.readline().decode("utf-8", errors="replace").strip()
        if ready != "READY":
            stderr = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
            proc.terminate()
            raise RuntimeError(f"SAPI worker failed to start: {stderr.strip() or ready}")
        self._proc = proc
        return proc

    def transcribe(self, pcm_16k: np.ndarray, *, language: str = "en") -> str:
        del language
        ok, detail = self.is_available()
        if not ok:
            raise RuntimeError(detail)
        raw_bytes = pcm_float32_to_int16_bytes(pcm_16k)
        if not raw_bytes:
            return ""
        with self._lock:
            proc = self._ensure_worker()
            assert proc.stdin is not None and proc.stdout is not None
            try:
                proc.stdin.write(f"{len(raw_bytes)}\n".encode("ascii"))
                proc.stdin.write(raw_bytes)
                proc.stdin.flush()
                line = proc.stdout.readline().decode("utf-8", errors="replace").strip()
            except Exception as exc:
                self.close()
                raise RuntimeError(f"Windows Speech worker failed: {exc}") from exc
            if not line:
                self.close()
                raise RuntimeError("Windows Speech worker exited unexpectedly.")
            parsed = json.loads(line)
            return str(parsed.get("text", "")).strip()

    def close(self) -> None:
        with self._lock:
            proc = self._proc
            self._proc = None
        if proc is not None and proc.poll() is None:
            try:
                if proc.stdin is not None:
                    proc.stdin.write(b"QUIT\n")
                    proc.stdin.flush()
                proc.wait(timeout=2.0)
            except Exception:
                proc.terminate()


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
