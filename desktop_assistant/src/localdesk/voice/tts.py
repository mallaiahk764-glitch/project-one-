"""Local TTS ports: Kokoro-82M, eSpeak NG CLI, and built-in Windows Speech (SAPI)."""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
import threading
from typing import Protocol

_CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

_WIN_SAPI_SPEAK_SCRIPT = (
    "$ErrorActionPreference = 'Stop'; "
    "[Console]::InputEncoding = [System.Text.Encoding]::UTF8; "
    "$txt = [Console]::In.ReadToEnd(); "
    "if (-not $txt -or -not $txt.Trim()) { exit 0 }; "
    "Add-Type -AssemblyName System.Speech; "
    "$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
    "$synth.Speak($txt); "
    "$synth.Dispose()"
)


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


class WindowsSapiTTS:
    """Built-in Windows 11 System.Speech synthesizer (Microsoft-signed, text via stdin)."""

    def __init__(
        self,
        *,
        powershell_path: str | None = None,
        platform_override: str | None = None,
    ) -> None:
        self._powershell_path = powershell_path
        self._platform = platform_override if platform_override is not None else sys.platform
        self._lock = threading.RLock()
        self._proc: subprocess.Popen[bytes] | None = None

    @property
    def name(self) -> str:
        return "windows-sapi-tts"

    def _powershell(self) -> str | None:
        if self._powershell_path:
            return self._powershell_path
        return shutil.which("powershell.exe") or shutil.which("powershell")

    def is_available(self) -> tuple[bool, str]:
        if self._platform != "win32":
            return False, "Windows Speech TTS is only available on Windows."
        if not self._powershell():
            return False, "powershell.exe not found on PATH."
        return True, "Windows Speech TTS (SAPI) ready."

    def speak(self, text: str) -> bool:
        clean = text.strip()
        ps_exe = self._powershell()
        if not clean or not ps_exe or self._platform != "win32":
            return False
        self.stop()
        with self._lock:
            self._proc = subprocess.Popen(  # noqa: S603
                [ps_exe, "-NoProfile", "-NonInteractive", "-Command", _WIN_SAPI_SPEAK_SCRIPT],
                shell=False,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=_CREATE_NO_WINDOW,
            )
            proc = self._proc
        try:
            if proc.stdin is not None:
                proc.stdin.write(clean.encode("utf-8"))
                proc.stdin.close()
        except Exception:
            self.stop()
            return False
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
