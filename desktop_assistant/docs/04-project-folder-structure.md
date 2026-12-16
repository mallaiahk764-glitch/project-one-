# 04 — Project Folder Structure

## 1. Repository Layout (Preserving Existing Project)

The existing root files remain **completely untouched**. All LocalDesk Assistant documentation, source code, configs, tests, and scripts live inside `desktop_assistant/`.

```text
project-one-/
├── .github/
│   └── workflows/
│       └── make-video.yml          # [EXISTING - DO NOT MODIFY] n8n video workflow
├── make_video.py                   # [EXISTING - DO NOT MODIFY] YouTube Short renderer
├── requirements.txt                # [EXISTING - DO NOT MODIFY] Video renderer deps
│
└── desktop_assistant/              # [NEW] Isolated root for LocalDesk Assistant
    ├── pyproject.toml              # Project metadata, extras: [windows], [ocr], [voice], [browser], [dev]
    ├── requirements-lock.txt       # Pinned lockfile generated & verified on Windows 11 (Py 3.12)
    ├── README.md                   # Quickstart & links to docs
    ├── .gitignore                  # Ignore .venv, __pycache__, *.db, logs, captured frames, dist/
    │
    ├── docs/                       # Phase 1 planning & user documentation
    │   ├── README.md
    │   ├── 01-requirements-specification.md
    │   ├── 02-system-architecture.md
    │   ├── 03-components-and-dependencies.md
    │   ├── 04-project-folder-structure.md
    │   ├── 05-data-flow-diagram.md
    │   ├── 06-task-execution-flow-diagram.md
    │   ├── 07-security-and-permission-design.md
    │   ├── 08-development-roadmap.md
    │   ├── 09-milestone-acceptance-criteria.md
    │   ├── 10-testing-strategy.md
    │   ├── 11-installation-plan.md
    │   └── 12-risks-limitations-and-questions.md
    │
    ├── config/
    │   ├── default_config.toml     # Safe local-first defaults (no secrets)
    │   ├── permissions.default.toml # Default AUTO / ASK / BLOCK rules + app blocklist
    │   └── models.default.toml     # Approved local Ollama model profiles & num_ctx caps
    │
    ├── scripts/
    │   ├── inspect_windows_env.py  # Read-only target hardware/deps diagnostic (M1)
    │   ├── setup_windows.ps1       # Non-admin venv + install helper (M1/M10)
    │   ├── build_windows.ps1       # PyInstaller + optional Inno Setup build (M10)
    │   └── run_dev.ps1             # Dev launcher activating desktop_assistant/.venv
    │
    ├── src/
    │   └── localdesk/
    │       ├── __init__.py
    │       ├── __main__.py         # Entrypoint: python -m localdesk
    │       ├── app.py              # Bootstrapping, DPI init, DI wiring, shutdown
    │       │
    │       ├── core/               # Central orchestration & shared contracts
    │       │   ├── contracts.py    # DTOs: Observation, Action, Plan, StepResult, AuthToken
    │       │   ├── protocols.py    # Module interface Protocols (Ports)
    │       │   ├── events.py       # Typed EventBus + Qt signal bridge
    │       │   ├── config.py       # TOML loader + Pydantic validation
    │       │   ├── logging.py      # Structured JSONL logging w/ secret redactor filter
    │       │   ├── state.py        # AppState (monitoring, paused, emergency_stop, busy)
    │       │   └── orchestrator.py # Wires user input -> task engine -> UI/voice feedback
    │       │
    │       ├── platform/           # OS isolation layer
    │       │   ├── interfaces.py   # ScreenCapturePort, WindowPort, UIAPort, InputPort, HotkeyPort, AudioPort
    │       │   ├── factory.py      # Picks windows/ on win32 or mock/ for tests/dry-run
    │       │   ├── windows/        # Windows 11 adapters (imported ONLY on Windows)
    │       │   │   ├── dpi.py      # DPI awareness + coordinate transforms
    │       │   │   ├── capture.py  # mss wrapper (thread-local instance)
    │       │   │   ├── window.py   # pywin32 foreground/window enumeration & focus
    │       │   │   ├── uia.py      # uiautomation COM STA reader + password field detection
    │       │   │   ├── input.py    # pywinauto primary + pyautogui fallback + failsafe
    │       │   │   ├── apps.py     # Safe app launcher (shell=False, allowlisted targets)
    │       │   │   └── hotkey.py   # Win32 RegisterHotKey emergency stop listener
    │       │   └── mock/           # Headless Linux/CI & dry-run fakes
    │       │       ├── desktop.py  # Simulated desktop (e.g., virtual Notepad window)
    │       │       ├── capture.py  # Synthetic Pillow screenshot frames
    │       │       ├── input.py    # Records actions against FakeDesktop state
    │       │       └── audio.py    # WAV fixture playback & capture recorder
    │       │
    │       ├── vision/             # Screen observation pipeline
    │       │   ├── manager.py      # ObservationManager (enforces monitoring ON & privacy gate)
    │       │   ├── diff.py         # Perceptual hash / pixel change detector
    │       │   ├── ocr.py          # RapidOCR adapter (lazy-loaded ONNX CPU)
    │       │   ├── redactor.py     # Mask password boxes, blocklisted windows, PII patterns
    │       │   └── vlm.py          # Vision-model query builder (resized JPEG + prompt-injection fence)
    │       │
    │       ├── intelligence/       # Local AI brain
    │       │   ├── ollama_client.py # Loopback-only async HTTP client + cloud-reject guard
    │       │   ├── router.py       # Single-active-model policy & capability check
    │       │   ├── interpreter.py  # Intent detection (fast control / query / action / unsafe)
    │       │   ├── planner.py      # Structured JSON task planner + schema repair retry
    │       │   ├── verifier_llm.py # Optional VLM verification fallback
    │       │   ├── error_analyzer.py # Diagnose step failure + propose bounded recovery
    │       │   ├── prompts.py      # Versioned system prompts with untrusted-data delimiters
    │       │   └── cloud_stub.py   # Disabled placeholder interface for optional future cloud AI
    │       │
    │       ├── control/            # Computer interaction (security-token gated)
    │       │   ├── executor.py     # ActionExecutor (requires valid AuthToken + stop check)
    │       │   ├── wait.py         # Condition-based polling (window ready, text changed)
    │       │   ├── verification.py # Deterministic UIA/OCR/window/diff verifiers
    │       │   └── browser.py      # Default-browser opener + optional Playwright adapter
    │       │
    │       ├── voice/              # Speech input/output (optional [voice] extra)
    │       │   ├── controller.py   # Push-to-talk lifecycle + barge-in interrupt
    │       │   ├── audio_io.py     # sounddevice streams + device picker
    │       │   ├── vad.py          # Energy / Silero ONNX VAD
    │       │   ├── stt.py          # faster-whisper (pinned av<19) / fallback interface
    │       │   ├── tts.py          # Kokoro primary / piper-tts optional / eSpeak NG & SAPI5 fallback
    │       │   └── commands.py     # Fast-path stop/pause/resume/cancel keyword matcher
    │       │
    │       ├── tasks/              # Autonomous task engine
    │       │   ├── engine.py       # State machine runner (11-step execution cycle)
    │       │   ├── ledger.py       # Idempotency ledger (prevents duplicate step execution)
    │       │   ├── recovery.py     # Retry/refocus/replan policies with bounded caps
    │       │   └── fast_paths.py   # Safe deterministic helpers (e.g., open app + verify)
    │       │
    │       ├── security/           # Safety & governance
    │       │   ├── policy.py       # PermissionPolicy (AUTO / ASK / BLOCK deterministic rules)
    │       │   ├── approvals.py    # ApprovalManager (single-use SHA-256 action hash + nonce + TTL)
    │       │   ├── emergency.py    # EmergencyStop (atomic Event + listeners + abort callbacks)
    │       │   ├── privacy.py      # Blocklist, secret scrubber, screenshot retention guard
    │       │   └── audit.py        # Append-only hash-chained audit writer
    │       │
    │       ├── memory/             # Working memory & recovery
    │       │   ├── working.py      # Bounded current-task context
    │       │   ├── preferences.py  # User-approved preferences only
    │       │   ├── history.py      # Task summary & query service
    │       │   └── checkpoint.py   # Crash/interrupt recovery + safe resume planner
    │       │
    │       ├── storage/            # Persistence layer
    │       │   ├── database.py     # SQLite WAL engine + migration runner
    │       │   ├── migrations/     # 001_initial.sql, 002_...
    │       │   └── repositories.py # Typed CRUD repos (parameterized SQL only)
    │       │
    │       └── ui/                 # PySide6 Desktop Interface
    │           ├── main_window.py  # Shell, nav, status bar, persistent monitoring indicator
    │           ├── bridge.py       # Thread-safe EventBus -> Qt Signal adapter
    │           ├── tray.py         # System tray icon (live monitoring/stop state)
    │           ├── resources/      # Icons, QSS theme (no remote assets!)
    │           └── widgets/
    │               ├── dashboard.py      # Health indicators, quick actions, RAM/Ollama meter
    │               ├── chat_panel.py     # Text command input, conversation timeline
    │               ├── voice_bar.py      # Push-to-talk, mic meter, TTS mute/stop
    │               ├── screen_preview.py # Live preview (blanked when OFF), ROI overlay
    │               ├── task_panel.py     # Step timeline, evidence thumbnails, pause/resume/stop
    │               ├── approval_dialog.py # Explicit modal showing action, target, risk & Diff
    │               ├── history_panel.py  # Past tasks, audit log viewer, export/wipe
    │               └── settings_dialog.py # Models, permissions, blocklist, retention, hotkeys
    │
    ├── packaging/                  # M10 build scripts (no binaries committed)
    │   ├── localdesk.spec          # PyInstaller one-dir spec
    │   └── installer.iss           # Inno Setup per-user (non-admin) installer script
    │
    └── tests/
        ├── conftest.py             # Shared FakeDesktop, MockOllama, temp SQLite fixtures
        ├── unit/                   # Pure logic: policy, ledger, planner JSON, redactor, audit chain
        ├── integration/            # Full engine loop w/ FakeDesktop + MockOllama + SQLite
        ├── security/               # Prompt injection, blocked actions, token tampering, secret leak
        ├── ui/                     # pytest-qt offscreen UI tests (monitoring toggle, stop button, modal)
        └── windows_manual/         # Opt-in live Windows 11 test scripts (Notepad E2E, OCR, Voice, Perf)
```

---

## 2. Runtime User Data Layout (Outside Git Repo!)

All mutable runtime files live under `%LOCALAPPDATA%\LocalDeskAssistant\` (standard non-admin user writable path; never inside `Program Files` or the Git repository):

```text
%LOCALAPPDATA%\LocalDeskAssistant\
├── config.toml                     # User overrides (merged on top of default_config.toml)
├── permissions.toml                # User-edited AUTO/ASK/BLOCK overrides (cannot weaken hard BLOCKs)
├── data\
│   └── localdesk.db                # SQLite WAL database (+ .db-wal, .db-shm)
├── logs\
│   └── localdesk.jsonl             # Rotating structured logs (secret-scrubbed, max 10 MB × 5)
├── cache\
│   ├── screenshots\                # EMPTY by default (only populated if retention opt-in enabled)
│   └── models\                     # Optional local RapidOCR/VAD/TTS weights cache (Ollama uses its own dir)
└── tmp\                            # Ephemeral scratch (cleared on startup and shutdown)
```

---

## 3. Repository Design Notes

1. **No giant assets in Git:** Model weights, `.venv`, screenshots, `.db`, and build outputs (`dist/`, `build/`) are strictly gitignored.
2. **Optional extras in `pyproject.toml`:**
   - Base install: core, UI (`PySide6`), SQLite, `pydantic`, `httpx`, `Pillow`, `numpy`, `psutil`, `mss`.
   - `.[windows]`: `pywin32`, `uiautomation`, `pywinauto`, `PyAutoGUI`.
   - `.[ocr]`: `rapidocr`, `onnxruntime`.
   - `.[voice]`: `sounddevice`, `soundfile`, `faster-whisper`, `av>=11,<19`, `kokoro` (optional `piper-tts`).
   - `.[browser]`: `playwright`.
   - `.[dev]`: `pytest`, `pytest-qt`, `pytest-cov`, `ruff`, `mypy`, `pyinstaller`.
3. **Why `src/` layout?** Prevents accidental imports of un-installed local code during `pytest` and ensures clean PyInstaller bundling.
