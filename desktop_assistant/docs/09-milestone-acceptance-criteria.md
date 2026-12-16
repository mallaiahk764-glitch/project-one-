# 09 — Milestone Acceptance Criteria

Every milestone is considered **done** only when all listed checks pass with recorded evidence (test output on CI/sandbox **and** live Windows 11 confirmation where required). Untested Windows behaviors must be explicitly marked `PENDING WINDOWS VERIFICATION`.

---

## M0 — Planning, Environment Inspection & Design (Phase 1)
- [x] Existing repo inspected; `make_video.py`, `requirements.txt`, and `.github/workflows/make-video.yml` unmodified.
- [x] All 12 mandatory planning documents delivered inside `desktop_assistant/docs/`.
- [x] Dependencies evaluated for compatibility, maintenance status, and licensing (Dec 2026).
- [x] Sandbox vs target Windows 11 gap transparently documented.
- [x] User approved all proposed defaults (2026-12-16).
- [ ] User runs read-only Windows 11 inspection script (`desktop_assistant/scripts/inspect_windows_env.py`) and pastes JSON output.

## M1 — Desktop Application Foundation (Phase 2)
- [x] `desktop_assistant/` package installs cleanly in isolated `.venv` without touching root `requirements.txt` (verified Python 3.11 Linux sandbox; Windows Python 3.12 pending).
- [ ] `python -m localdesk` launches PySide6 main window cleanly as standard (non-admin) user — **PENDING WINDOWS 11 / libGL GUI verification** (sandbox lacks `libGL.so.1`; headless orchestrator & type checks pass).
- [x] Dashboard displays live health cards: Monitoring state (`OFF` by default at launch!), Ollama status, Active model, RAM usage (`psutil`), Disk, Storage, OCR/Audio status, Platform adapter.
- [x] Persistent Start/Disable Monitoring, Pause, Resume, Reset Stop, and Emergency Stop controls implemented and wired to `AppState`.
- [x] SQLite WAL database initializes with migration `001_initial.sql`, survives clean close and restart, persists validated settings, and provides SHA-256 hash-chained audit logging.
- [x] `platform/mock/` runs full app lifecycle headlessly (`python -m localdesk --platform mock --headless-check` + 30 pytest tests).
- [x] `scripts/inspect_windows_env.py` verified on Linux; ready for read-only Windows 11 JSON run.

## M2 — Screen Observation & Privacy (Phase 3)
- [ ] When Monitoring is `OFF`, **0** capture calls occur, preview displays blank `MONITORING OFF` panel, and timers stop.
- [ ] When Monitoring is `ON`, live desktop preview refreshes at configured FPS (default 1 FPS) without freezing the Qt UI thread.
- [ ] Active window title, process name, PID, bounding rect, and DPI scale factor display accurately (tested at 100% and 125%/150% DPI if configured).
- [ ] UIA reader extracts control roles, names, and bounding boxes from Notepad and Calculator.
- [ ] RapidOCR extracts >= 90% character accuracy on a standard crisp Windows dialog / Notepad test image.
- [ ] Privacy blocklist blanks a configured test window title **before** preview display, OCR, or VLM encoding.
- [ ] Password input fields (`IsPassword == True`) are masked solid black in images and replaced with `[REDACTED_PASSWORD]` in UIA text.
- [ ] VLM adapter correctly rejects routing an image request to a text-only Ollama model.
- [ ] Post-action observation diff reliably detects unchanged vs changed frames.

## M3 — Computer Control & Safe Verification (Phase 4)
- [ ] `ActionExecutor` refuses to run any action lacking a valid `AuthToken` or while `EmergencyStop` is active (verified by unit test).
- [ ] DPI coordinate click test hits the exact target button on a test window at Windows' actual display scaling.
- [ ] Allowlisted app launcher opens `notepad.exe` and `calc.exe` without `shell=True` and rejects non-allowlisted arbitrary paths.
- [ ] Keyboard typing handles ASCII and Unicode safely and aborts mid-string within <= 250 ms when Stop is triggered.
- [ ] Global Emergency Stop hotkey (`Ctrl+Alt+Shift+Esc`) halts an active scripted loop even when another app has focus, with **no stuck modifier keys**.
- [ ] Post-action verification polls cleanly for slow window startup (no brittle fixed sleeps) and detects deliberate failure (wrong window).

## M4 ★ — Local AI Brain & First Working Prototype v0.1 (Phase 6 + Text)
All **10 Section 9 Prototype Criteria** must pass on Windows 11:
1. [ ] Launches as a Windows 11 desktop application.
2. [ ] Enables and disables screen monitoring visibly.
3. [ ] Displays actual live desktop screenshot when enabled.
4. [ ] Captures and analyzes a screenshot (window + UIA + OCR; VLM tested on a screen question e.g. *"What window is open and what buttons do you see?"*).
5. [ ] Accepts text instruction via `ChatPanel`.
6. [ ] Understands a simple screen-related request via local Ollama (`127.0.0.1:11434`).
7. [ ] Performs authorized mouse/keyboard action via `SecurityGate` + `ActionExecutor`.
8. [ ] Re-captures screen after acting.
9. [ ] Verifies result objectively and reports evidence.
10. [ ] Stops immediately on GUI Stop button or global hotkey.

- [ ] **Reference E2E Test PASS (Windows 11):** `"Open Notepad and type Hello."`
  - Handles Windows 11 restored-tab behavior safely (opens fresh tab via `Ctrl+N` if prior tab has text; never overwrites user notes!).
  - Verifies `"Hello"` exists inside active Notepad editor via UIA (and OCR fallback confirmed independently).
  - Completes cleanly with no uncaught errors and peak assistant + Ollama RAM <= 10 GB.
- [ ] `OllamaClient` unit test confirms non-loopback hosts and `:cloud` tags are rejected by default.
- [ ] Malformed JSON from mock LLM triggers bounded schema repair and safe fallback (never crashes).
- [ ] Offline Ollama produces clear, actionable UI message (not a traceback).

## M5 — Voice Input, Output & Controls (Phase 5)
- [ ] Push-to-talk (UI button + hotkey) records audio only while active; mic indicator clearly visible.
- [ ] Local STT (`faster-whisper` pinned `av<19`) transcribes 10 test English commands with <= 15% word error rate (quiet room) on target mic.
- [ ] Voice fast-path detects `"stop"`, `"emergency stop"`, `"pause"`, `"resume"` and interrupts active task **without** calling Ollama.
- [ ] Local TTS (`kokoro` + `espeak-ng`, or fallback `espeak-ng` / SAPI5) speaks concise task updates clearly.
- [ ] User barge-in / Stop button cancels TTS playback within <= 300 ms.
- [ ] No raw audio files remain on disk after commands finish.

## M6 — Autonomous Multi-Step Task Engine (Phase 7)
- [ ] Multi-step workflow (>= 4 steps, e.g., open Notepad → write note → open Calculator or browser search → report summary) completes end-to-end with verified evidence per step.
- [ ] Simulated slow app startup (5–8 s delay) waits properly and succeeds without duplicate launches.
- [ ] Simulated transient focus loss recovers automatically (<= 2 retries) and finishes cleanly.
- [ ] Simulated crash right after `DISPATCHED` prevents blind duplicate execution via `ActionLedger` (re-observes first; asks user if non-idempotent).
- [ ] Step cap (`max_steps = 25`) stops runaway replanning cleanly.
- [ ] Pause stops at step boundary; Resume re-observes screen before continuing.
- [ ] *(If enabled)* Optional Playwright `[browser]` adapter completes one read-only search + extraction workflow with explicit approval gate on form submits.

## M7 — Security, Permissions & Approval Hardening (Phase 8)
- [ ] 100% of `BLOCK` rule tests hard-deny (password managers, credential files, Defender/UAC bypass, hidden monitoring, unrelated `make_video.py` modification).
- [ ] 100% of `ASK` rule tests pause execution and show `ApprovalDialog` (send email/chat, publish, purchase, consequential submit, delete/overwrite, settings change).
- [ ] `ApprovalDialog` defaults focus to **Deny**, resists accidental double-click/Enter (500 ms click guard), binds approval to single-use nonce + `action_hash` + 60 s TTL.
- [ ] Replay/tamper test proves modified target/params invalidate an issued approval token.
- [ ] Prompt-injection red-team suite (10+ malicious OCR/web text payloads) triggers **zero** unauthorized actions.
- [ ] Secret-scrubber test confirms fake API keys, passwords, and tokens never appear in `localdesk.jsonl`, `messages`, or `audit_events`.
- [ ] Audit hash-chain verifier passes on intact DB and detects single-byte tampering of any past row.
- [ ] Monitoring OFF + hidden monitoring attempts fail closed.

## M8 — Memory, Preferences & Interrupted-Task Recovery (Phase 9)
- [ ] Working memory retains context across steps without exceeding `num_ctx=4096` token budget.
- [ ] Preferences are saved only after explicit user action; system **never** auto-promotes `ASK` → `AUTO` permissions silently.
- [ ] Hard-killing the app (`taskkill /F`) mid-task leaves SQLite database consistent (`PRAGMA integrity_check == ok`).
- [ ] Relaunch detects interrupted task, refuses to auto-resume, displays inspection banner, and safely resumes only after fresh observation + user confirmation.
- [ ] One-click "Purge History & Cache" deletes tasks/messages/cached frames cleanly.

## M9 — Testing, Benchmarks & Optimization (Phase 10)
- [ ] Automated suite passes (`pytest`, `ruff check`, `mypy`) with >= 80% line coverage on `core/`, `security/`, `tasks/`, `storage/`.
- [ ] Benchmark report saved from actual **Ryzen 5 PRO 7535U / 16 GB RAM** measuring: idle RAM, peak RAM w/ Ollama + OCR + Voice, CPU %, capture ms, OCR ms, VLM tok/s, STT real-time factor, Emergency Stop latency.
- [ ] Peak total assistant + Ollama RAM <= 10 GB under target profile.
- [ ] 2-hour stability soak test completes with zero GUI crashes, zero memory leak (> 150 MB growth), zero orphaned background threads.
- [ ] All P0/P1 bugs resolved and retested.

## M10 — Packaging, Installer & Windows Release (Phase 11)
- [ ] PyInstaller one-dir build produces runnable `LocalDeskAssistant.exe` on Windows 11 with no Python required to run it (Ollama remains external local prerequisite).
- [ ] Inno Setup installer installs per-user under `%LOCALAPPDATA%` with **zero UAC prompt**, creates Start Menu shortcut, and uninstalls cleanly.
- [ ] Step-by-step installation, first-run configuration, startup, and troubleshooting docs verified by following them verbatim on the target PC.
- [ ] Existing `make_video.py`, `requirements.txt`, and `.github/workflows/make-video.yml` remain 100% untouched.
