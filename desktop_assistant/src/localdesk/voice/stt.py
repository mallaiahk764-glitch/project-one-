"""STT ports: faster-whisper CPU int8 + persistent Windows Speech (SAPI) with command grammar."""

from __future__ import annotations

import importlib.util
import json
import logging
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from typing import Any, Protocol

import numpy as np

log = logging.getLogger(__name__)

_CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

_COMMAND_PHRASES: tuple[str, ...] = (
    "stop",
    "hey stop",
    "please stop",
    "emergency stop",
    "cancel task",
    "pause",
    "resume",
    "open notepad",
    "open the notepad",
    "open notepad and type hello",
    "open photos",
    "open settings",
    "open calculator",
    "open paint",
    "open explorer",
    "open file explorer",
    "open camera",
    "open clock",
    "open snipping tool",
    "open chrome",
    "open browser",
    "open edge",
    "open vs code",
    "open word",
    "open excel",
    "open powerpoint",
    "open youtube",
    "open gmail",
    "open google",
    "open github",
    "what is on my screen",
    "describe my screen",
    "volume up",
    "volume down",
    "mute",
    "unmute",
    "play pause",
    "next track",
    "previous track",
    "scroll down",
    "scroll up",
    "page down",
    "page up",
    "new tab",
    "close tab",
    "next tab",
    "previous tab",
    "refresh",
    "reload",
    "go back",
    "go forward",
    "zoom in",
    "zoom out",
    "copy",
    "paste",
    "cut",
    "undo",
    "redo",
    "select all",
    "save",
    "press enter",
    "press escape",
    "show desktop",
    "switch window",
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
    "  $cg.Weight = 0.85; $cg.Priority = 5; "
    "  $rec.LoadGrammar($cg); "
    "} catch { }; "
    "$dg = New-Object System.Speech.Recognition.DictationGrammar; "
    "$dg.Weight = 0.55; "
    "$rec.LoadGrammar($dg); "
    "try { $rec.UpdateRecognizerSetting('CFGConfidenceRejectionThreshold', 20) } catch { }; "
    "$rec.InitialSilenceTimeout = [TimeSpan]::FromMilliseconds(1500); "
    "$rec.EndSilenceTimeout = [TimeSpan]::FromMilliseconds(400); "
    "$rec.EndSilenceTimeoutAmbiguous = [TimeSpan]::FromMilliseconds(500); "
    "$rec.BabbleTimeout = [TimeSpan]::FromSeconds(8); "
    "$script:rejectedCount = 0; "
    "$rec.add_SpeechRecognitionRejected({ $script:rejectedCount++ }); "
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
    "    [Console]::Out.WriteLine('{\"text\":\"\",\"confidence\":0,\"rejected\":0}'); "
    "    [Console]::Out.Flush(); continue "
    "  }; "
    "  $buf = New-Object byte[] $n; $off = 0; "
    "  while ($off -lt $n) { "
    "    $got = $stdin.Read($buf, $off, $n - $off); "
    "    if ($got -le 0) { break }; "
    "    $off += $got; "
    "  }; "
    "  if ($off -lt 320) { "
    "    [Console]::Out.WriteLine('{\"text\":\"\",\"confidence\":0,\"rejected\":0}'); "
    "    [Console]::Out.Flush(); continue "
    "  }; "
    "  $script:rejectedCount = 0; "
    "  $ms = New-Object System.IO.MemoryStream($buf, 0, $off, $false); "
    "  $parts = @(); $bestConf = 0.0; "
    "  try { "
    "    $rec.SetInputToAudioStream($ms, $fmt); "
    "    for ($i = 0; $i -lt 12 -and $ms.Position -lt $ms.Length; $i++) { "
    "      $prevPos = $ms.Position; "
    "      $res = $rec.Recognize(); "
    "      if ($null -eq $res) { break }; "
    "      if ($res.Text) { "
    "        $parts += $res.Text; "
    "        if ($res.Confidence -gt $bestConf) { $bestConf = [double]$res.Confidence }; "
    "      }; "
    "      if ($ms.Position -le $prevPos) { break }; "
    "    }; "
    "  } catch { } finally { "
    "    try { $rec.SetInputToNull() } catch { }; "
    "    $ms.Dispose(); "
    "  }; "
    "  $obj = [pscustomobject]@{ "
    "    text = (($parts -join ' ').Trim()); "
    "    confidence = [math]::Round($bestConf, 3); "
    "    rejected = [int]$script:rejectedCount "
    "  }; "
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


def pcm_stats(pcm_16k: np.ndarray, *, sample_rate: int = 16000) -> tuple[float, float, float]:
    """Return (duration_s, rms, peak) for a mono float32 waveform."""
    arr = np.asarray(pcm_16k, dtype=np.float32).reshape(-1)
    if arr.size == 0:
        return 0.0, 0.0, 0.0
    duration_s = float(arr.size) / float(max(1, sample_rate))
    rms = float(np.sqrt(np.mean(arr * arr)))
    peak = float(np.max(np.abs(arr)))
    return duration_s, rms, peak


def normalize_pcm_for_stt(
    pcm_16k: np.ndarray,
    *,
    target_peak: float = 0.75,
    min_peak: float = 0.004,
    max_gain: float = 25.0,
) -> np.ndarray:
    """Center DC offset and apply capped auto-gain for quiet Windows laptop microphones."""
    arr = np.asarray(pcm_16k, dtype=np.float32).reshape(-1)
    if arr.size == 0:
        return arr
    centered = arr - float(np.mean(arr))
    peak = float(np.max(np.abs(centered)))
    if peak < min_peak:
        return np.clip(centered, -1.0, 1.0)
    gain = min(max_gain, target_peak / peak)
    if gain <= 1.05:
        return np.clip(centered, -1.0, 1.0)
    return np.clip(centered * gain, -1.0, 1.0)


def prepare_pcm_for_sapi(pcm_16k: np.ndarray, *, tail_silence_ms: int = 500) -> bytes:
    """Auto-gain normalize PCM and append trailing silence so SAPI flushes the final word."""
    norm = normalize_pcm_for_stt(pcm_16k)
    if norm.size == 0:
        return b""
    pad_samples = max(0, int(16 * tail_silence_ms))
    if pad_samples > 0:
        norm = np.concatenate([norm, np.zeros(pad_samples, dtype=np.float32)])
    return pcm_float32_to_int16_bytes(norm)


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

    def warmup_async(self) -> None:
        """Pre-start the PowerShell System.Speech worker in the background to cut cold latency."""
        if self._platform != "win32":
            return

        def _warm() -> None:
            try:
                ok, _detail = self.is_available()
                if ok:
                    with self._lock:
                        self._ensure_worker()
            except Exception as exc:
                log.debug("WindowsSapiSTT warmup skipped: %s", exc)

        threading.Thread(target=_warm, name="sapi-stt-warmup", daemon=True).start()

    def transcribe(self, pcm_16k: np.ndarray, *, language: str = "en") -> str:
        del language
        ok, detail = self.is_available()
        if not ok:
            raise RuntimeError(detail)
        raw_bytes = prepare_pcm_for_sapi(pcm_16k)
        if not raw_bytes:
            return ""
        dur_s, raw_rms, raw_peak = pcm_stats(pcm_16k)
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
            text = str(parsed.get("text", "")).strip()
            conf = float(parsed.get("confidence", 0.0) or 0.0)
            rejected = int(parsed.get("rejected", 0) or 0)
            log.info(
                "SAPI STT: text=%r conf=%.2f rejected=%d dur=%.2fs rms=%.4f peak=%.4f",
                text,
                conf,
                rejected,
                dur_s,
                raw_rms,
                raw_peak,
            )
            if conf > 0.0 and conf < 0.35:
                log.info("SAPI STT dropped low-confidence guess (%r at %.2f)", text, conf)
                return ""
            return text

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


class OnnxAsrSTT:
    """Offline neural STT via onnx-asr (Whisper/Parakeet ONNX; Smart App Control compatible)."""

    def __init__(
        self,
        model_name: str = "whisper-base",
        *,
        quantization: str | None = "int8",
        model_loader: Callable[[], Any] | None = None,
    ) -> None:
        self.model_name = model_name
        self.quantization = quantization
        self._model_loader = model_loader
        self._model: Any = None
        self._lock = threading.RLock()

    @property
    def name(self) -> str:
        suffix = f":{self.quantization}" if self.quantization else ""
        return f"onnx-asr:{self.model_name}{suffix}"

    def is_available(self) -> tuple[bool, str]:
        if self._model_loader is not None:
            return True, f"onnx-asr ({self.model_name}) ready (custom loader)."
        if importlib.util.find_spec("onnx_asr") is None:
            return False, "onnx-asr not installed (optional extra: .[voice-onnx])"
        if importlib.util.find_spec("onnxruntime") is None:
            return False, "onnxruntime not installed (optional extra: .[voice-onnx])"
        if importlib.util.find_spec("huggingface_hub") is None:
            return (
                False,
                "huggingface-hub not installed (run: python -m pip install huggingface-hub)",
            )
        return True, f"onnx-asr ({self.model_name}, {self.quantization or 'fp32'}) ready (offline)."

    def _ensure_model(self) -> Any:
        if self._model is not None:
            return self._model
        if self._model_loader is not None:
            self._model = self._model_loader()
            return self._model
        import onnx_asr

        if self.quantization:
            self._model = onnx_asr.load_model(self.model_name, quantization=self.quantization)
        else:
            self._model = onnx_asr.load_model(self.model_name)
        return self._model

    def warmup_async(self) -> None:
        """Preload the ONNX speech model in a daemon thread so the first command is instant."""

        def _warm() -> None:
            try:
                ok, _detail = self.is_available()
                if ok:
                    with self._lock:
                        self._ensure_model()
                    log.info("Preloaded %s for instant local voice recognition.", self.name)
            except Exception as exc:
                log.warning("ONNX ASR warmup failed for %s: %s", self.name, exc)

        threading.Thread(target=_warm, name="onnx-asr-warmup", daemon=True).start()

    def transcribe(self, pcm_16k: np.ndarray, *, language: str = "en") -> str:
        ok, detail = self.is_available()
        if not ok:
            raise RuntimeError(detail)
        norm = normalize_pcm_for_stt(pcm_16k)
        if norm.size == 0:
            return ""
        dur_s, raw_rms, raw_peak = pcm_stats(pcm_16k)
        t0 = time.perf_counter()
        with self._lock:
            model = self._ensure_model()
            try:
                result = model.recognize(norm, sample_rate=16000, language=language)
            except TypeError:
                result = model.recognize(norm, sample_rate=16000)
        ms = (time.perf_counter() - t0) * 1000.0
        text = str(result or "").strip()
        log.info(
            "ONNX ASR (%s): text=%r ms=%.0f dur=%.2fs rms=%.4f peak=%.4f",
            self.model_name,
            text,
            ms,
            dur_s,
            raw_rms,
            raw_peak,
        )
        return text

    def close(self) -> None:
        with self._lock:
            self._model = None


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
