# 11 — Installation Plan & Troubleshooting Guide

> **Safety promise:** Zero administrator privileges required for Python venv setup, package installation, or running LocalDesk Assistant. Existing projects (including `make_video.py` and global Python packages) are never modified.

---

## 1. Pre-Install Read-Only Windows 11 Inspection

Run this **read-only** PowerShell snippet on your Windows 11 laptop and share the output so we can lock versions, DPI handling, and Ollama model selection before M1:

```powershell
Write-Host "=== OS & Hardware ==="
Get-CimInstance Win32_OperatingSystem | Select-Object Caption, Version, BuildNumber, @{N='TotalRAM_GB';E={[math]::Round($_.TotalVisibleMemorySize/1MB,2)}}, @{N='FreeRAM_GB';E={[math]::Round($_.FreePhysicalMemory/1MB,2)}}
Get-CimInstance Win32_Processor | Select-Object Name, NumberOfCores, NumberOfLogicalProcessors, MaxClockSpeed
Get-CimInstance Win32_VideoController | Select-Object Name, DriverVersion, @{N='AdapterRAM_GB';E={[math]::Round($_.AdapterRAM/1GB,2)}}
Get-PSDrive C | Select-Object Name, @{N='Free_GB';E={[math]::Round($_.Free/1GB,2)}}, @{N='Used_GB';E={[math]::Round($_.Used/1GB,2)}}

Write-Host "=== Display & Notepad ==="
Add-Type -AssemblyName System.Windows.Forms
[System.Windows.Forms.Screen]::AllScreens | Select-Object DeviceName, Primary, Bounds
Get-AppxPackage Microsoft.WindowsNotepad | Select-Object Name, Version

Write-Host "=== Installed Tools ==="
foreach ($cmd in 'py','python','node','npm','ollama','ffmpeg','espeak-ng','git') {
    $found = Get-Command $cmd -ErrorAction SilentlyContinue
    if ($found) { Write-Host "$cmd : $($found.Source)" } else { Write-Host "$cmd : NOT FOUND" }
}
py -0p 2>$null
python --version 2>$null
node --version 2>$null
ollama --version 2>$null
ollama list 2>$null
ffmpeg -version 2>$null | Select-Object -First 1
espeak-ng --version 2>$null

Write-Host "=== Audio Devices ==="
Get-CimInstance Win32_SoundDevice | Select-Object Name, Status
```

*(Does not write files, change registry, install packages, or call the internet.)*

---

## 2. Step-by-Step Developer Installation (Windows 11, Non-Admin)

### Step 1: Verify Python 3.12 (64-bit)
- Prefer Python **3.12.x** (`py -3.12 --version`).
- If only Python 3.13/3.14 is installed, install **Python 3.12** side-by-side per-user from python.org (or `winget install -e --id Python.Python.3.12 --scope user`) — do **not** uninstall your existing Python! This avoids `faster-whisper` Python 3.14 breakage and matches `kokoro` (3.10–3.12).

### Step 2: Verify Ollama (Loopback-Only, Single Model Policy)
1. Check `ollama --version` — ensure **>= 0.12.7** for `qwen3-vl` support.
2. Confirm Ollama listens on **`127.0.0.1:11434`** only (Windows default; verify you have NOT set `OLLAMA_HOST=0.0.0.0`).
3. Optional RAM safeguard environment variables (user-scope, reversible):
   ```powershell
   [Environment]::SetEnvironmentVariable("OLLAMA_MAX_LOADED_MODELS", "1", "User")
   [Environment]::SetEnvironmentVariable("OLLAMA_NUM_PARALLEL", "1", "User")
   ```
   *(Restart Ollama from the tray icon after setting these.)*
4. Pull **one** starter model (requires ~1.9–3.3 GB disk + internet once; offline forever afterward):
   ```powershell
   # Recommended balanced default (AMD Ryzen 5 PRO 7535U, 16 GB RAM):
   ollama pull qwen3-vl:2b

   # Optional higher-accuracy unified model (benchmark both in M4/M9):
   # ollama pull qwen3-vl:4b
   ```
5. Verify offline inference works:
   ```powershell
   ollama run qwen3-vl:2b "Reply with just the word READY."
   ollama ps
   ```

### Step 3: Clone / Navigate to Project & Create Isolated Virtual Environment
```powershell
cd path\to\project-one-\desktop_assistant
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
```
*(Note: If PowerShell blocks script activation, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` — no admin needed — or invoke `.\.venv\Scripts\python.exe` directly.)*

### Step 4: Install Phased Dependencies (Keep Initial Footprint Small!)
```powershell
# M1–M4 Core + Windows + OCR (Prototype v0.1, no PyTorch needed!)
pip install -e ".[windows,ocr,dev]"

# M5 Voice (optional extra — larger download due to Kokoro/PyTorch or Whisper)
# Pin av<19 to prevent PyAV 19 breakage with faster-whisper!
pip install -e ".[voice]" "av>=11,<19"

# M6 Optional Browser adapter (only if opting in to Playwright)
# pip install -e ".[browser]"
# playwright install chromium
```

### Step 5: Verify eSpeak NG Path (for Kokoro & Fallback TTS)
Confirm `espeak-ng` is discoverable (`where.exe espeak-ng`). Typical installer location: `C:\Program Files\eSpeak NG\`. If missing from `PATH`, add only that folder to your **User** `PATH` (or configure `voice.espeak_path` inside `%LOCALAPPDATA%\LocalDeskAssistant\config.toml`).

### Step 6: Launch & First-Run Checks
```powershell
python -m localdesk
```
On first launch:
- Monitoring starts **OFF** (explicit safety default).
- App creates `%LOCALAPPDATA%\LocalDeskAssistant\` (SQLite DB + default config + logs).
- Dashboard checks Ollama reachability (`127.0.0.1:11434`), installed models, OCR readiness, audio devices, and free RAM/disk.

### Step 7: End-User Packaged Install (M10 Target)
After M10 completes:
1. Run `LocalDeskAssistant-Setup-<version>.exe` (Inno Setup per-user, installs under `%LOCALAPPDATA%\Programs\LocalDeskAssistant\`, **no UAC prompt**).
2. Ensure Ollama + chosen model (`qwen3-vl:2b`) are installed (the installer detects Ollama and displays copy-paste `ollama pull` guidance without silently downloading gigabytes).
3. Launch from Start Menu; optional toggle *"Start with Windows (Monitoring OFF)"* in Settings.
4. Uninstall cleanly via **Windows Settings → Apps → Installed apps** (asks whether to keep or delete `%LOCALAPPDATA%\LocalDeskAssistant\` user data).

---

## 3. Disk Space Budget (Target PC)

| Item | Approx. Disk Usage |
|------|-------------------|
| Python 3.12 `.venv` (core + PySide6 + Windows + RapidOCR) | ~0.9–1.3 GB |
| Optional Voice extra (`faster-whisper` + `base.en` + `kokoro` + PyTorch CPU) | ~1.5–2.5 GB |
| Optional Playwright Chromium | ~0.4–0.6 GB |
| Ollama model (`qwen3-vl:2b` or `:4b`) | ~1.9–3.3 GB |
| Logs / SQLite DB (zero screenshot retention default) | < 100 MB |
| **Recommended minimum free SSD space** | **15 GB** (20 GB comfortable) |

---

## 4. Troubleshooting Guide (Common Windows 11 Issues)

| Symptom | Likely Cause | Fix |
|---------|--------------|-----|
| `Ollama offline` on dashboard | Ollama tray app not running or wrong port | Start Ollama app; verify `http://127.0.0.1:11434/api/tags` opens locally; check firewall didn't block loopback |
| Model very slow (>30 s/step) or RAM > 90% | Wrong/too-large model or huge `num_ctx`, or battery power-saver mode | Switch to `qwen3-vl:2b`; ensure `num_ctx=4096`; plug in laptop (Windows Power Mode: *Balanced* or *Best performance*); close unused browser tabs; check `ollama ps` |
| `ollama pull` says `requires newer Ollama` | Old Ollama version (< 0.12.7) | Update Ollama desktop installer to latest stable |
| `No module named ...` or `DLL load failed` | Wrong Python version (e.g. 3.14) or missing VC++ Redistributable | Recreate `.venv` with `py -3.12 -m venv .venv`; install Microsoft Visual C++ Redistributable x64 if needed |
| `TypeError: open() got an unexpected keyword argument 'metadata_errors'` | `PyAV 19+` installed with `faster-whisper` | Run `pip install "av>=11,<19"` inside `.venv` |
| Mouse clicks land slightly off target | Windows display scaling (125% / 150%) DPI mismatch | Verify `dpi.py` initializes Per-Monitor-V2 DPI awareness before `pyautogui`/`Qt`; report monitor scaling from inspection script |
| Assistant cannot click/type in an app (e.g., Task Manager, elevated CMD) | Windows **UIPI** blocks non-admin process from controlling admin window | **By design.** Do not run LocalDesk as Administrator unnecessarily; perform elevated tasks manually |
| Notepad opens with old tabs instead of blank | Windows 11 Notepad session restore | LocalDesk detects non-empty active editor and presses `Ctrl+N` automatically before typing |
| `espeak-ng` not found / Kokoro fails | `espeak-ng` folder missing from `PATH` | Add eSpeak NG directory to User `PATH` or switch TTS fallback to SAPI5 (`pyttsx3`) in Settings |
| Microphone captures silence | Wrong input device or Windows Privacy toggle off | Check **Windows Settings → Privacy & security → Microphone → Let desktop apps access your microphone**; select device in LocalDesk Voice Settings |
| SmartScreen / Windows Defender flags PyInstaller build (M10) | Unsigned local EXE heuristic | One-dir build reduces false positives vs one-file; verify source hash; add local folder exclusion only if you built it yourself |
| Global hotkey `Ctrl+Alt+Shift+Esc` fails to register | Another app already registered that combo | Change hotkey in Settings; GUI red `STOP` button always works |
| `PermissionError` activating `.venv` | PowerShell execution policy | Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` (no admin) or call `.\.venv\Scripts\python.exe` directly |
