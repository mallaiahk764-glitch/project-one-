"""OCR ports: RapidOCR v3.x CPU + Microsoft-signed Windows.Media.Ocr fallback."""

from __future__ import annotations

import io
import json
import logging
import shutil
import subprocess
import sys
from typing import Any, Protocol

import numpy as np
from PIL import Image

from localdesk.core.contracts import OCRLine, Rect

log = logging.getLogger(__name__)

_CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

_WIN_MEDIA_OCR_PROBE = (
    "$ErrorActionPreference = 'Stop'; "
    "Add-Type -AssemblyName System.Runtime.WindowsRuntime; "
    "$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]; "
    "$e = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages(); "
    "if ($null -eq $e) { exit 2 }; "
    "[Console]::Out.Write($e.RecognizerLanguage.LanguageTag)"
)

_WIN_MEDIA_OCR_SCRIPT = (
    "$ErrorActionPreference = 'Stop'; "
    "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
    "Add-Type -AssemblyName System.Runtime.WindowsRuntime; "
    "$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]; "
    "$null = [Windows.Graphics.Imaging.BitmapDecoder, "
    "Windows.Foundation, ContentType=WindowsRuntime]; "
    "$null = [Windows.Storage.Streams.InMemoryRandomAccessStream, "
    "Windows.Foundation, ContentType=WindowsRuntime]; "
    "$null = [Windows.Storage.Streams.DataWriter, "
    "Windows.Foundation, ContentType=WindowsRuntime]; "
    "function Await($op, $t) { "
    "  $m = [System.WindowsRuntimeSystemExtensions].GetMethods() | "
    "    Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 "
    "      -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | "
    "    Select-Object -First 1; "
    "  $g = $m.MakeGenericMethod($t); "
    "  $task = $g.Invoke($null, @($op)); "
    "  $task.Wait(); return $task.Result "
    "}; "
    "$ms = New-Object System.IO.MemoryStream; "
    "[Console]::OpenStandardInput().CopyTo($ms); "
    "$bytes = $ms.ToArray(); $ms.Dispose(); "
    "if ($bytes.Length -eq 0) { [Console]::Out.Write('[]'); exit 0 }; "
    "$ras = New-Object Windows.Storage.Streams.InMemoryRandomAccessStream; "
    "$dw = New-Object Windows.Storage.Streams.DataWriter($ras.GetOutputStreamAt(0)); "
    "$dw.WriteBytes($bytes); "
    "$null = Await ($dw.StoreAsync()) ([uint32]); "
    "$null = Await ($dw.FlushAsync()) ([bool]); "
    "$dw.DetachStream() | Out-Null; $dw.Dispose(); "
    "$ras.Seek(0); "
    "$dec = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($ras)) "
    "  ([Windows.Graphics.Imaging.BitmapDecoder]); "
    "$bmp = Await ($dec.GetSoftwareBitmapAsync()) "
    "  ([Windows.Graphics.Imaging.SoftwareBitmap]); "
    "$eng = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages(); "
    "if ($null -eq $eng) { throw 'Windows Media OCR engine unavailable' }; "
    "$res = Await ($eng.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult]); "
    "$out = @(); "
    "foreach ($ln in $res.Lines) { "
    "  $x0 = 99999; $y0 = 99999; $x1 = 0; $y1 = 0; "
    "  foreach ($w in $ln.Words) { "
    "    $r = $w.BoundingRect; "
    "    if ($r.X -lt $x0) { $x0 = $r.X }; "
    "    if ($r.Y -lt $y0) { $y0 = $r.Y }; "
    "    if (($r.X + $r.Width) -gt $x1) { $x1 = $r.X + $r.Width }; "
    "    if (($r.Y + $r.Height) -gt $y1) { $y1 = $r.Y + $r.Height }; "
    "  }; "
    "  if ($x1 -gt $x0 -and $y1 -gt $y0) { "
    "    $out += [pscustomobject]@{ "
    "      text = $ln.Text; left = [int]$x0; top = [int]$y0; "
    "      width = [int]($x1 - $x0); height = [int]($y1 - $y0) "
    "    } "
    "  } "
    "}; "
    "$ras.Dispose(); "
    "if ($out.Count -eq 0) { [Console]::Out.Write('[]') } "
    "else { [Console]::Out.Write(($out | ConvertTo-Json -Compress)) }"
)


class OCRPort(Protocol):
    @property
    def name(self) -> str: ...
    def is_available(self) -> tuple[bool, str]: ...
    def extract(self, image: Image.Image) -> list[OCRLine]: ...


class RapidOCREngine:
    """Lazy-loaded RapidOCR (Apache-2.0, ONNX CPU) adapter."""

    def __init__(self) -> None:
        self._engine: Any = None
        self._load_error: str | None = None

    @property
    def name(self) -> str:
        return "rapidocr"

    def _ensure_loaded(self) -> Any:
        if self._engine is not None:
            return self._engine
        if self._load_error is not None:
            return None
        try:
            from rapidocr import RapidOCR

            self._engine = RapidOCR()
            return self._engine
        except Exception as exc:
            self._load_error = f"RapidOCR unavailable ({type(exc).__name__}): install .[ocr]"
            log.info(self._load_error)
            return None

    def is_available(self) -> tuple[bool, str]:
        try:
            import importlib.util

            if importlib.util.find_spec("rapidocr") is None:
                return False, "rapidocr not installed (optional extra: .[ocr])"
            return True, "RapidOCR ready (lazy-loaded on first OCR request)"
        except Exception as exc:
            return False, str(exc)

    def extract(self, image: Image.Image) -> list[OCRLine]:
        engine = self._ensure_loaded()
        if engine is None:
            return []
        rgb = np.asarray(image.convert("RGB"))
        result = engine(rgb)
        lines: list[OCRLine] = []
        txts = getattr(result, "txts", None)
        scores = getattr(result, "scores", None)
        boxes = getattr(result, "boxes", None)
        if txts is not None and boxes is not None:
            score_list = list(scores) if scores is not None else [1.0] * len(txts)
            for box, text, score in zip(boxes, txts, score_list, strict=False):
                xs = [int(pt[0]) for pt in box]
                ys = [int(pt[1]) for pt in box]
                rect = Rect(
                    left=min(xs),
                    top=min(ys),
                    width=max(0, max(xs) - min(xs)),
                    height=max(0, max(ys) - min(ys)),
                )
                lines.append(
                    OCRLine(
                        text=str(text),
                        bounds=rect,
                        confidence=max(0.0, min(1.0, float(score))),
                    )
                )
            return lines
        raw_items = result[0] if isinstance(result, tuple) and result else []
        if not raw_items:
            return []
        for item in raw_items:
            if len(item) < 3:
                continue
            box, text, score = item[0], item[1], item[2]
            xs = [int(pt[0]) for pt in box]
            ys = [int(pt[1]) for pt in box]
            lines.append(
                OCRLine(
                    text=str(text),
                    bounds=Rect(
                        left=min(xs),
                        top=min(ys),
                        width=max(0, max(xs) - min(xs)),
                        height=max(0, max(ys) - min(ys)),
                    ),
                    confidence=max(0.0, min(1.0, float(score))),
                )
            )
        return lines


class WindowsMediaOCREngine:
    """Built-in Windows 11 WinRT OCR (Microsoft-signed, in-memory PNG stdin, zero disk files)."""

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
        return "windows-media-ocr"

    def _powershell(self) -> str | None:
        if self._powershell_path:
            return self._powershell_path
        return shutil.which("powershell.exe") or shutil.which("powershell")

    def is_available(self) -> tuple[bool, str]:
        if self._cached_status is not None:
            return self._cached_status
        if self._platform != "win32":
            res = (False, "Windows.Media.Ocr is only available on Windows.")
            self._cached_status = res
            return res
        ps_exe = self._powershell()
        if not ps_exe:
            res = (False, "powershell.exe not found on PATH.")
            self._cached_status = res
            return res
        try:
            proc = subprocess.run(  # noqa: S603
                [ps_exe, "-NoProfile", "-NonInteractive", "-Command", _WIN_MEDIA_OCR_PROBE],
                shell=False,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=10.0,
                creationflags=_CREATE_NO_WINDOW,
                check=False,
            )
            if proc.returncode == 0:
                lang = proc.stdout.strip() or "default"
                res = (True, f"Windows.Media.Ocr ({lang}) ready (Smart App Control safe).")
            else:
                res = (False, f"Windows.Media.Ocr unavailable (exit {proc.returncode}).")
        except Exception as exc:
            res = (False, f"Windows.Media.Ocr probe failed: {exc}")
        self._cached_status = res
        return res

    def extract(self, image: Image.Image) -> list[OCRLine]:
        ok, _detail = self.is_available()
        if not ok:
            return []
        ps_exe = self._powershell()
        if not ps_exe:
            return []
        buf = io.BytesIO()
        image.convert("RGB").save(buf, format="PNG")
        try:
            proc = subprocess.run(  # noqa: S603
                [ps_exe, "-NoProfile", "-NonInteractive", "-Command", _WIN_MEDIA_OCR_SCRIPT],
                shell=False,
                input=buf.getvalue(),
                capture_output=True,
                timeout=20.0,
                creationflags=_CREATE_NO_WINDOW,
                check=False,
            )
            if proc.returncode != 0:
                log.warning(
                    "Windows.Media.Ocr failed: %s",
                    proc.stderr.decode("utf-8", errors="replace").strip(),
                )
                return []
            raw = proc.stdout.decode("utf-8", errors="replace").strip()
            if not raw:
                return []
            parsed = json.loads(raw)
            items = parsed if isinstance(parsed, list) else [parsed]
            lines: list[OCRLine] = []
            for item in items:
                if not isinstance(item, dict):
                    continue
                txt = str(item.get("text", "")).strip()
                if not txt:
                    continue
                rect = Rect(
                    left=max(0, int(item.get("left", 0))),
                    top=max(0, int(item.get("top", 0))),
                    width=max(0, int(item.get("width", 0))),
                    height=max(0, int(item.get("height", 0))),
                )
                lines.append(OCRLine(text=txt, bounds=rect, confidence=0.9))
            return lines
        except Exception as exc:
            log.warning("Windows.Media.Ocr error: %s", exc)
            return []


class MockOCREngine:
    """Deterministic OCR fake reading preset text lines for headless tests."""

    def __init__(self, preset_lines: list[OCRLine] | None = None) -> None:
        self.preset_lines = list(preset_lines or [])
        self.calls = 0

    @property
    def name(self) -> str:
        return "mock_ocr"

    def is_available(self) -> tuple[bool, str]:
        return True, "Mock OCR active (tests/dry-run)"

    def extract(self, image: Image.Image) -> list[OCRLine]:
        self.calls += 1
        return list(self.preset_lines)
