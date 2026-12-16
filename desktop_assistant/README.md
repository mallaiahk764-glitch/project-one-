# LocalDesk Assistant

Local-first AI Windows 11 desktop computer-control assistant designed with a strict
safety gate, UIA-first observation, transparent monitoring controls, and zero mandatory
paid cloud services.

> **Status:** **Full M0–M10 codebase implemented** (headless Linux tests passing; live Windows 11 verification checklist ready).  
> Existing repository files (`make_video.py`, `requirements.txt`, `.github/`) are untouched.

## Quick Links

- Release status & Windows 11 run order: [`docs/RELEASE-CHECKLIST.md`](docs/RELEASE-CHECKLIST.md)
- Full planning & architecture package (12 docs): [`docs/README.md`](docs/README.md)
- Installation & troubleshooting (Windows 11, non-admin): [`docs/11-installation-plan.md`](docs/11-installation-plan.md)
- Manual Windows 11 test checklist: [`tests/windows_manual/README.md`](tests/windows_manual/README.md)

## Implemented Subsystems (`src/localdesk/`)

| Module | Capability |
|--------|------------|
| `core/` | Contracts, TOML/Pydantic config (loopback-only + cloud-reject), JSONL secret-redacting logs, `EventBus`, `AppState`, `Orchestrator`, health checks |
| `platform/` | Abstract OS ports + real `windows/` (`dpi`, `capture` MSS, `window` Win32, `uia`, `input`, `apps`, `hotkey`) + headless `mock/` (`FakeDesktop`) |
| `vision/` | `ObservationManager` (strict monitoring-OFF gate), perceptual/pixel diff, `FrameRedactor` (blocklist + password black-box masking), lazy `RapidOCREngine`, VLM JPEG encoder & untrusted-data delimiters |
| `intelligence/` | Loopback `OllamaClient` (cloud-reject + vision capability check + `keep_alive=0` unload), `ModelRouter` (single-model policy), `CommandInterpreter`, `TaskPlanner` (fast-paths + JSON fence/repair), `LLMVerifier`, `ErrorAnalyzer`, disabled cloud stub |
| `control/` | Token-gated `ActionExecutor`, condition polling `wait_until`, deterministic verifiers (UIA + OCR fallback), safe `https://` browser helper + disabled Playwright guard |
| `voice/` | `EnergyVAD`, `VoiceCommandInterceptor` (`stop`/`pause`/`resume` w/ negative guard), `FasterWhisperSTT` (PyAV < 19 check), `KokoroTTS` + `EspeakNGFallbackTTS`, barge-in `VoiceController` |
| `tasks/` | Full 11-step `TaskEngine` state machine, SQLite `ActionLedger` idempotency guard, bounded `RecoveryManager`, safe fast-paths (incl. Win11 Notepad restored-tab `Ctrl+N` protection) |
| `security/` | Atomic `EmergencyStop`, `PrivacyGuard`, immutable `PermissionPolicy` (`BLOCK > ASK > AUTO`), single-use nonce+hash+TTL `ApprovalManager`, hash-chained `AuditLogger` |
| `memory/` | Bounded `WorkingMemory`, `PreferenceStore` (no silent permission escalation), `HistoryService` (purge), `RecoveryCheckpointer` (never auto-resumes!) |
| `storage/` | SQLite WAL engine, forward migrations (`001_initial.sql`), parameterized repos |
| `ui/` | PySide6 desktop app: Dashboard, Live Screen Preview (blank when OFF), Chat & Voice, Task Progress (with interrupt banner), `ApprovalDialog` (default Deny + 500 ms click guard), History & Audit (verify/export/purge), Settings, System Tray, persistent red `EMERGENCY STOP` |
| `packaging/` | PyInstaller one-dir spec (`localdesk.spec`) + Inno Setup per-user non-admin installer (`installer.iss`) |

## Run on Windows 11 (Non-Admin, Smart App Control Safe)

Do **not** disable Windows Smart App Control, Defender, or TLS verification. Always run tools through the signed virtual-environment Python launcher (`.\.venv\Scripts\python.exe -m ...`) instead of unsigned `.venv\Scripts\pip.exe` / `.exe` shims.

```powershell
# 1. Inspect hardware & tools (read-only)
python desktop_assistant\scripts\inspect_windows_env.py

# 2. Setup isolated Python 3.12/3.11 .venv (add -InstallOcr and/or -InstallVoice as needed)
cd desktop_assistant
.\scripts\setup_windows.ps1

# 3. Optional extras (OCR & Voice; always use `python.exe -m pip`, pin av<19 for faster-whisper!)
.\.venv\Scripts\python.exe -m pip install -e ".[ocr]"
.\.venv\Scripts\python.exe -m pip install -e ".[voice]" "av>=11,<19"

# 4. Pull default local model (Ollama >= 0.12.7)
# If winget hits 0x80072f19, download the signed installer from https://ollama.com/download/windows
ollama pull qwen3-vl:2b

# 5. Launch (recommended under strict Smart App Control — runs via signed python.exe)
.\scripts\run_dev.ps1

# 6. Verify tests, Notepad E2E, and Windows benchmark
.\.venv\Scripts\python.exe -m pytest --ignore=tests/windows_manual
.\.venv\Scripts\python.exe tests\windows_manual\verify_notepad_e2e.py
$env:LOCALDESK_BENCH_MODE="windows"
.\.venv\Scripts\python.exe scripts\benchmark_local.py
```

*(Note: `.\scripts\build_windows.ps1` builds a PyInstaller one-dir bundle; unsigned `.exe` binaries may be blocked by Windows Smart App Control unless signed with a trusted certificate. For personal use without changing Windows security settings, run via `.\scripts\run_dev.ps1`.)*
