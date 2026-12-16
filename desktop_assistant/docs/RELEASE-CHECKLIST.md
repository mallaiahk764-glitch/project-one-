# LocalDesk Assistant — Build & Release Status

> **Honest verification policy:** Code implemented and tested against `FakeDesktop` / `MockOllama` / Linux CI is marked **Verified (Headless)**. Real Windows 11 hardware, Win32/UIA, mic/speaker, Ollama GPU/CPU throughput, and Inno Setup EXE builds remain **Pending Windows 11 Verification** until executed on the target laptop.

| Milestone | Phase | Code Status | Headless CI Verification | Windows 11 Target Verification |
|-----------|-------|-------------|--------------------------|-------------------------------|
| **M0** | Phase 1: Planning & Design | Complete (12 docs) | N/A | Inspection script ready |
| **M1** | Phase 2: App Foundation | Complete | Verified (`pytest`, `ruff`, `mypy`, headless check) | Pending GUI launch (`libGL.so.1` absent in sandbox) |
| **M2** | Phase 3: Screen Observation & Privacy | Complete (`vision/` + `platform/windows/{dpi,capture,window,uia}`) | Verified (redactor, diff, OCR mock, VLM framing, monitoring gate) | Pending real MSS, Win32, UIA, RapidOCR accuracy |
| **M3** | Phase 4: Computer Control & Verification | Complete (`control/` + `platform/windows/{input,apps,hotkey}`) | Verified (token gate, wait polling, Notepad/URL/abort) | Pending real DPI click, Notepad typing, global hotkey |
| **M4 ★** | Phase 6 + Text Prototype | Complete (`intelligence/` + `ChatPanel`) | Verified (fast-path + mock Ollama JSON repair + cloud reject) | Pending live `qwen3-vl:2b` + Notepad E2E |
| **M5** | Phase 5: Voice | Complete (`voice/`) | Verified (VAD, stop/pause/resume guard, barge-in, PyAV check) | Pending real mic, WER, Kokoro/eSpeak playback |
| **M6** | Phase 7: Autonomous Task Engine | Complete (`tasks/`) | Verified (11-step loop, idempotency crash guard, recovery, pause/resume) | Pending live multi-step workflow |
| **M7** | Phase 8: Security & Approvals | Complete (`security/` + `ApprovalDialog`) | Verified (prompt-injection suite, nonce/hash replay, hash chain, blocklist) | Pending real blocklisted window & modal UX |
| **M8** | Phase 9: Memory & Recovery | Complete (`memory/` + interrupt banner) | Verified (bounded context, preferences, crash checkpoint, purge) | Pending real `taskkill` + reboot test |
| **M9** | Phase 10: Tests & Benchmarks | Complete (`scripts/benchmark_local.py` + suites) | Verified (mock benchmark + full pytest/ruff/mypy) | Pending Ryzen 5 PRO 7535U benchmark & 2h soak |
| **M10** | Phase 11: Windows Packaging | Complete (`localdesk.spec`, `installer.iss`, `build_windows.ps1`) | Spec/script written & syntax checked | Pending PyInstaller + Inno Setup build & clean install |

## Run Order on Your Windows 11 Laptop

```powershell
# 1. Read-only hardware & dependency inspection
python desktop_assistant\scripts\inspect_windows_env.py

# 2. Non-admin setup (Python 3.12 isolated .venv)
cd desktop_assistant
.\scripts\setup_windows.ps1

# 3. Install optional OCR / Voice when ready
.\.venv\Scripts\pip.exe install -e ".[ocr]"
.\.venv\Scripts\pip.exe install -e ".[voice]" "av>=11,<19"

# 4. Pull recommended default local model (Ollama >= 0.12.7)
ollama pull qwen3-vl:2b

# 5. Launch desktop app
.\scripts\run_dev.ps1

# 6. Run live Notepad E2E + benchmark
.\.venv\Scripts\python.exe tests\windows_manual\verify_notepad_e2e.py
$env:LOCALDESK_BENCH_MODE="windows"
.\.venv\Scripts\python.exe scripts\benchmark_local.py

# 7. Package Windows bundle & optional Inno Setup installer
.\scripts\build_windows.ps1
```
