# LocalDesk Assistant — Build & Release Status

> **Honest verification policy:** Code implemented and tested against `FakeDesktop` / `MockOllama` / Linux CI is marked **Verified (Headless)**. Real Windows 11 hardware, Win32/UIA, mic/speaker, Ollama GPU/CPU throughput, and Inno Setup EXE builds remain **Pending Windows 11 Verification** until executed on the target laptop.

| Milestone | Phase | Code Status | Headless CI Verification | Windows 11 Target Verification |
|-----------|-------|-------------|--------------------------|-------------------------------|
| **M0** | Phase 1: Planning & Design | Complete (12 docs) | N/A | Inspection script ready |
| **M1** | Phase 2: App Foundation | Complete | Verified (`pytest`, `ruff`, `mypy`, headless check) | **Verified** (`adapter=windows`, PySide6 GUI launch, 78/78 `pytest`) |
| **M2** | Phase 3: Screen Observation & Privacy | Complete (`vision/` + `platform/windows/{dpi,capture,window,uia}`) | Verified (redactor, diff, OCR mock, VLM framing, monitoring gate) | Observe **91.95 ms** / diff **5.57 ms** live; pending live RapidOCR accuracy |
| **M3** | Phase 4: Computer Control & Verification | Complete (`control/` + `platform/windows/{input,apps,hotkey}`) | Verified (token gate, wait polling, Notepad/URL/abort) | **Verified** live Notepad typing (`1271.05 ms`, `COMPLETED`); hotkey fallback added |
| **M4 ★** | Phase 6 + Text Prototype | Complete (`intelligence/` + `ChatPanel`) | Verified (fast-path + mock Ollama JSON repair + cloud reject) | Fast-path Notepad verified live; pending live `qwen3-vl:2b` install & Q&A |
| **M5** | Phase 5: Voice | Complete (`voice/`) | Verified (VAD, stop/pause/resume guard, barge-in, PyAV check) | Pending `.[voice]` install (`python.exe -m pip`), mic/WER, Kokoro/eSpeak |
| **M6** | Phase 7: Autonomous Task Engine | Complete (`tasks/`) | Verified (11-step loop, idempotency crash guard, recovery, pause/resume) | Pending live multi-step workflow w/ Ollama |
| **M7** | Phase 8: Security & Approvals | Complete (`security/` + `ApprovalDialog`) | Verified (prompt-injection suite, nonce/hash replay, hash chain, blocklist) | Pending real blocklisted window & modal UX; Smart App Control kept ON |
| **M8** | Phase 9: Memory & Recovery | Complete (`memory/` + interrupt banner) | Verified (bounded context, preferences, crash checkpoint, purge) | Pending real `taskkill` + reboot test |
| **M9** | Phase 10: Tests & Benchmarks | Complete (`scripts/benchmark_local.py` + suites) | Verified (mock benchmark + full pytest/ruff/mypy) | **Verified** Ryzen/15.25 GB (Py 3.12.10): 78/78 passed, 51.5 MB idle / 110.4 MB peak, stop 1.07 ms |
| **M10** | Phase 11: Windows Packaging | Complete (`localdesk.spec`, `installer.iss`, `build_windows.ps1`) | Spec/script written & syntax checked | Pending PyInstaller / Inno Setup build (unsigned `.exe` requires signing under Smart App Control) |

## Run Order on Your Windows 11 Laptop (Smart App Control Safe)

Do **not** disable Windows Smart App Control, Defender, or TLS checks. Always use `.\.venv\Scripts\python.exe -m ...` instead of unsigned `.venv\Scripts\pip.exe` shims.

```powershell
# 1. Read-only hardware & dependency inspection
python desktop_assistant\scripts\inspect_windows_env.py

# 2. Non-admin setup (Python 3.12/3.11 isolated .venv)
cd desktop_assistant
.\scripts\setup_windows.ps1

# 3. Install optional OCR / Voice when ready (use python.exe -m pip, NOT pip.exe)
.\.venv\Scripts\python.exe -m pip install -e ".[ocr]"
.\.venv\Scripts\python.exe -m pip install -e ".[voice]" "av>=11,<19"

# 4. Pull recommended default local model (Ollama >= 0.12.7)
# If winget hits 0x80072f19, download the signed installer from https://ollama.com/download/windows
ollama pull qwen3-vl:2b

# 5. Launch desktop app (via signed python.exe)
.\scripts\run_dev.ps1

# 6. Run live tests + Notepad E2E + benchmark
.\.venv\Scripts\python.exe -m pytest --ignore=tests/windows_manual
.\.venv\Scripts\python.exe tests\windows_manual\verify_notepad_e2e.py
$env:LOCALDESK_BENCH_MODE="windows"
.\.venv\Scripts\python.exe scripts\benchmark_local.py
```

*(Packaging note: `.\scripts\build_windows.ps1` works for signed deployments; under Smart App Control without a code-signing certificate, keep running from source via `.\scripts\run_dev.ps1` so Windows security stays untouched.)*
