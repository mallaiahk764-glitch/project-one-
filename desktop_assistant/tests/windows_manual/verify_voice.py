"""Manual Windows 11 voice diagnostic (in-memory only; saves no audio to disk)."""

from __future__ import annotations

import json
import subprocess
import sys

import numpy as np

from localdesk.voice.audio_io import resample_to_16k
from localdesk.voice.stt import _COMMAND_PHRASES, pcm_stats, prepare_pcm_for_sapi

_LIST_RECS_PS = (
    "Add-Type -AssemblyName System.Speech; "
    "$rs = [System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers(); "
    "foreach ($r in $rs) { Write-Output ($r.Culture.Name + ' | ' + $r.Description) }"
)

_COMPARE_PS = (
    "$ErrorActionPreference = 'Stop'; "
    "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
    "Add-Type -AssemblyName System.Speech; "
    "$mode = '__MODE__'; "
    "$rs = [System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers(); "
    "if ($rs.Count -eq 0) { throw 'No Windows speech recognizer installed' }; "
    "$pick = $rs | Where-Object { $_.Culture.Name -eq 'en-IN' } | Select-Object -First 1; "
    "if (-not $pick) { $pick = $rs | Where-Object { $_.Culture.Name -like 'en-*' } "
    "| Select-Object -First 1 }; "
    "if (-not $pick) { $pick = $rs[0] }; "
    "$rec = New-Object System.Speech.Recognition.SpeechRecognitionEngine($pick.Id); "
    "$phrases = New-Object System.Speech.Recognition.Choices; "
    "foreach ($p in @("
    + ", ".join(f"'{p}'" for p in _COMMAND_PHRASES)
    + ")) { $phrases.Add($p) }; "
    "$gb = New-Object System.Speech.Recognition.GrammarBuilder($phrases); "
    "$gb.Culture = $pick.Culture; "
    "$cg = New-Object System.Speech.Recognition.Grammar($gb); "
    "$cg.Weight = 1.0; $cg.Priority = 10; "
    "$rec.LoadGrammar($cg); "
    "if ($mode -eq 'cmd_and_dict') { "
    "  $dg = New-Object System.Speech.Recognition.DictationGrammar; "
    "  $dg.Weight = 0.5; $rec.LoadGrammar($dg); "
    "}; "
    "try { $rec.UpdateRecognizerSetting('CFGConfidenceRejectionThreshold', 15) } catch { }; "
    "$rec.InitialSilenceTimeout = [TimeSpan]::FromSeconds(2); "
    "$rec.EndSilenceTimeout = [TimeSpan]::FromMilliseconds(450); "
    "$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo("
    "16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, "
    "[System.Speech.AudioFormat.AudioChannel]::Mono); "
    "$ms = New-Object System.IO.MemoryStream; "
    "[Console]::OpenStandardInput().CopyTo($ms); "
    "$ms.Position = 0; "
    "$rec.SetInputToAudioStream($ms, $fmt); "
    "$res = $rec.Recognize(); "
    "$rec.SetInputToNull(); $ms.Dispose(); $rec.Dispose(); "
    "$out = [pscustomobject]@{ "
    "  culture = $pick.Culture.Name; "
    "  text = $(if ($res) { $res.Text } else { '' }); "
    "  conf = $(if ($res) { [math]::Round([double]$res.Confidence, 3) } else { 0.0 }); "
    "  grammar = $(if ($res -and $res.Grammar) { $res.Grammar.GetType().Name } else { '' }); "
    "}; "
    "Write-Output ($out | ConvertTo-Json -Compress)"
)


def _run_compare(mode: str, pcm_bytes: bytes) -> dict[str, object]:
    script = _COMPARE_PS.replace("__MODE__", mode)
    proc = subprocess.run(  # noqa: S603
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        input=pcm_bytes,
        capture_output=True,
        timeout=20.0,
        check=False,
    )
    if proc.returncode != 0:
        return {"error": proc.stderr.decode("utf-8", errors="replace").strip()}
    raw = proc.stdout.decode("utf-8", errors="replace").strip()
    return dict(json.loads(raw)) if raw else {"error": "empty output"}


def main() -> int:
    if sys.platform != "win32":
        print("This manual diagnostic is for Windows 11.")
        return 1
    import sounddevice as sd

    print("=== Installed Windows Speech Recognizers ===")
    recs = subprocess.run(  # noqa: S603
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", _LIST_RECS_PS],
        capture_output=True,
        text=True,
        timeout=10.0,
        check=False,
    )
    print(recs.stdout.strip() or recs.stderr.strip() or "(none)")

    info = sd.query_devices(kind="input")
    sr = int(float(info["default_samplerate"]))
    print(f"\n=== Default Mic: {info['name']} ({sr} Hz) ===")
    print("SPEAK NOW for 3 seconds: say  'open notepad' ...")
    rec = sd.rec(int(sr * 3), samplerate=sr, channels=1, dtype="float32")
    sd.wait()

    pcm_16k = resample_to_16k(np.asarray(rec, dtype=np.float32).reshape(-1), sr)
    dur_s, rms, peak = pcm_stats(pcm_16k)
    print(f"AUDIO STATS: dur={dur_s:.2f}s rms={rms:.4f} peak={peak:.4f}")

    pcm_bytes = prepare_pcm_for_sapi(pcm_16k)
    print("A) Command-only grammar:", _run_compare("cmd_only", pcm_bytes))
    print("B) Command + Dictation :", _run_compare("cmd_and_dict", pcm_bytes))

    from localdesk.voice.stt import OnnxAsrSTT

    onnx_stt = OnnxAsrSTT("whisper-base", quantization="int8")
    ok, msg = onnx_stt.is_available()
    if ok:
        print("C) ONNX ASR (whisper-base int8):", repr(onnx_stt.transcribe(pcm_16k)))
        onnx_stt.close()
    else:
        print("C) ONNX ASR unavailable:", msg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
