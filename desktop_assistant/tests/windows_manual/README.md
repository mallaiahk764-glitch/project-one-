# Manual Windows 11 Verification Checklist

These live tests require the real target Windows 11 PC (`AMD Ryzen 5 PRO 7535U`, 16 GB RAM).
They are excluded from headless Linux CI automatically (`--ignore=tests/windows_manual`).

1. **Environment inspection:**
   ```powershell
   python desktop_assistant\scripts\inspect_windows_env.py
   ```
2. **Launch GUI (non-admin):**
   ```powershell
   .\desktop_assistant\scripts\run_dev.ps1
   ```
   Confirm `MONITORING OFF`, blank preview, live RAM/disk/Ollama cards, tray icon color.
3. **Reference Notepad E2E:**
   ```powershell
   python desktop_assistant\tests\windows_manual\verify_notepad_e2e.py
   ```
   Confirm both empty Notepad and restored-tab Notepad open a clean tab (`Ctrl+N`), type `Hello`, and verify `Hello` appears via UIA (and OCR when `.[ocr]` installed).
4. **Global Emergency Stop hotkey (`Ctrl+Alt+Shift+Esc`):**
   While a multi-step command runs and another window has focus, press `Ctrl+Alt+Shift+Esc`.
   Confirm instant stop (<= 250 ms), no stuck `Ctrl`/`Alt`/`Shift` keys, sticky reset required.
5. **Privacy blocklist & password masking:**
   Focus a test window titled `Bitwarden - Demo` and confirm Live Preview shows a solid black `[REDACTED]` placeholder.
6. **Voice push-to-talk (after installing `.[voice]` + `"av>=11,<19"`):**
   Test 10 spoken commands + `"stop"` barge-in while TTS speaks.
7. **Benchmark report:**
   ```powershell
   $env:LOCALDESK_BENCH_MODE="windows"
   python desktop_assistant\scripts\benchmark_local.py
   ```
8. **Packaging & clean install (M10):**
   ```powershell
   .\desktop_assistant\scripts\build_windows.ps1
   ```
   Run `dist\installer\LocalDeskAssistant-Setup-0.1.0.exe` (confirm **zero UAC prompt**), launch, then uninstall cleanly.
