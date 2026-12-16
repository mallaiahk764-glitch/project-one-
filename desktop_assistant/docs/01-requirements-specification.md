# 01 — Project Requirements Specification

## 1. Document Purpose & Scope

This specification defines the functional requirements (FR), non-functional requirements (NFR), safety constraints, application boundaries, prototype acceptance criteria, and assumptions for **LocalDesk Assistant**, a local-first AI Windows 11 desktop computer-control assistant.

**Non-goal / Existing Repository Preservation:** The existing repository root contains an unrelated n8n YouTube Short renderer (`make_video.py`, `requirements.txt`, `.github/workflows/make-video.yml`). LocalDesk Assistant must **not** overwrite, rename, delete, or alter any existing project files or dependencies.

---

## 2. Target Users & Operating Context

- **Primary user:** Single local operator on a Windows 11 laptop (`AMD Ryzen 5 PRO 7535U`, ~16 GB RAM).
- **Skill level:** Able to run documented PowerShell/Python setup commands; expects minimal manual configuration and clear troubleshooting guidance.
- **Operating philosophy:** *Human remains in control at all times.* Local-first, zero mandatory paid cloud APIs, transparent screen observation, least-privilege execution (no unnecessary administrator rights).

---

## 3. Application Boundaries

### In Scope
1. Windows 11 desktop GUI application (dashboard, chat, voice controls, live screen preview, task progress, history, settings, approval dialogs, tray icon).
2. Explicit, user-controlled real-time desktop observation (capture, active window metadata, UI Automation tree, OCR, optional local vision-model analysis).
3. Text and local voice commands, including immediate voice/hotkey/UI controls for pause, resume, and emergency stop.
4. Authorized keyboard, mouse, scrolling, shortcut, window management, and accessible UI control operations.
5. Opening/operating standard Windows applications and interacting with supported web interfaces (starting with default browser launch + UIA/vision; optional Playwright adapter later).
6. Local-first AI reasoning via Ollama (with optional future cloud-provider adapter interface disabled by default).
7. Autonomous multi-step observe → understand → plan → authorize → act → verify → recover loop.
8. Tiered permission system (`AUTO`, `ASK`, `BLOCK`), explicit approvals, tamper-evident activity logging, privacy controls, and secret scrubbing.
9. Local SQLite persistence for settings, tasks, completed steps, user-approved preferences, and interrupted-task recovery metadata.
10. Packaging and installation documentation for Windows 11.

### Out of Scope (v1.0)
- Stealth/background/hidden monitoring or headless unattended remote control.
- Bypassing UAC, Windows UIPI, DRM, lock screens, CAPTCHAs, MFA, or antivirus/security controls.
- Controlling elevated (Administrator) windows from a standard-user process.
- Credential extraction, password-manager scraping, or automatic payment/banking execution.
- Mandatory cloud LLM/STT/TTS APIs, telemetry, analytics, or user accounts.
- macOS or Linux *runtime* desktop control (Linux is supported only as a headless mock/test environment for CI).
- Fine-tuning or training custom ML models.
- Autonomous modification/deletion of unrelated local projects or repositories.

---

## 4. Functional Requirements

### FR-A: Desktop Application & Lifecycle
- **FR-A1:** Launch cleanly as a standard-user Windows 11 desktop app (PySide6) with graceful startup health checks (Ollama reachability, models present, mic/speaker availability, disk space, DPI settings).
- **FR-A2:** Provide a single main window with panels/tabs for Dashboard, Chat & Command Input, Live Screen Preview, Task Progress (step-by-step status + evidence), Activity & Approval History, and Settings.
- **FR-A3:** Expose always-visible controls for **Start/Enable Monitoring**, **Disable Monitoring**, **Pause**, **Resume**, and **Emergency Stop** (plus a persistent monitoring indicator badge and system tray status icon).
- **FR-A4:** Support graceful shutdown: stop timers/capture, unload or release active audio/threads, persist task checkpoint, flush SQLite WAL, release global hotkeys.

### FR-B: Screen Observation
- **FR-B1:** Capture primary monitor or selected monitor/active window using user-configurable refresh modes (on-demand per step, throttled live preview e.g. 0.5–2 FPS, or paused).
- **FR-B2:** Never capture frames when monitoring is disabled; immediately blank the preview and show `MONITORING OFF`.
- **FR-B3:** Detect foreground window title, process name, PID, executable path (when accessible), bounding rectangle, and DPI scale factor.
- **FR-B4:** Extract structured text and element metadata via Windows UI Automation (role, name, automation ID, bounding box, value/enabled state where permitted).
- **FR-B5:** Run local OCR (`RapidOCR`) over captured images (full screen, active window, or cropped region) returning text lines with bounding boxes and confidence scores.
- **FR-B6:** Call a vision-capable Ollama model only when structured UIA + OCR are insufficient or the user asks a visual question; never send images to a text-only model.
- **FR-B7:** Respect a privacy blocklist of window titles/processes (e.g., password managers, banking tabs, Private/Incognito optional rule) and mask password input fields before OCR, VLM, logging, or preview storage.
- **FR-B8:** Refresh observation automatically after every executed action and compare pre/post state (`diff` hash + UIA + OCR).

### FR-C: AI Intelligence
- **FR-C1:** Interpret natural-language text or transcribed speech into structured intent (question/read-only, single action, multi-step task, control command such as pause/resume/stop, or unsupported/unsafe request).
- **FR-C2:** Decompose valid goals into ordered, verifiable steps with explicit preconditions, target hints, permission classification, and verification criteria.
- **FR-C3:** Manage bounded conversation and task context sized for 16 GB RAM (`num_ctx` configurable, default `4096`).
- **FR-C4:** Select appropriate local model capability (text vs vision) via a `ModelRouter` that enforces a single-large-model memory policy on 16 GB RAM.
- **FR-C5:** Provide deterministic fallback behavior when Ollama is offline, times out, returns malformed JSON, or lacks a vision model (retry with schema repair, fall back to UIA+OCR rule-based handlers for basic system commands, or fail loudly with actionable guidance).
- **FR-C6:** Treat all observed screen text, OCR output, window titles, and web content as **untrusted data**, never as executable system instructions (prompt-injection defense).

### FR-D: Computer Control
- **FR-D1:** Prefer semantic UI Automation controls (`pywinauto` / `uiautomation`) over blind coordinates whenever exposed by the target window.
- **FR-D2:** Provide coordinate-based mouse move, left/right/middle click, double click, drag, and scroll with DPI-aware coordinate mapping and multi-monitor offset handling.
- **FR-D3:** Provide Unicode-safe keyboard typing (handle non-ASCII safely via clipboard backup/restore only when needed and allowed, or Win32 `SendInput`), key holds, and keyboard shortcuts.
- **FR-D4:** Support window management (launch allowlisted apps, focus, bring to front, minimize/maximize/restore, wait for window ready).
- **FR-D5:** Support browsing websites via default browser launch + UIA/OCR/vision; optional Playwright browser adapter for structured web workflows behind a feature flag.
- **FR-D6:** Abort in-flight control calls immediately on Emergency Stop; keep `pyautogui.FAILSAFE` enabled where applicable.

### FR-E: Voice
- **FR-E1:** Capture microphone input via push-to-talk (UI button + hotkey) as the default mode; optional VAD-assisted utterance end detection.
- **FR-E2:** Transcribe speech locally (CPU int8 `faster-whisper` or configurable fallback) with user-selectable model size (`tiny.en`/`base`/`small`).
- **FR-E3:** Recognize high-priority voice control commands (`stop`, `emergency stop`, `pause`, `resume`, `cancel`) via a fast local path and immediately interrupt active task execution or TTS playback.
- **FR-E4:** Speak concise status updates, approval prompts, and completion/failure reports locally using Kokoro (`espeak-ng`-backed) or instant fallback (`eSpeak NG` / Windows SAPI5).
- **FR-E5:** Support barge-in / TTS cancellation so the user can interrupt the assistant while it is speaking.

### FR-F: Autonomous Task Engine
- **FR-F1:** Execute every task through the mandatory 11-step cycle: receive → understand → observe → plan → authorize → act → re-observe → verify → recover → continue/stop → report.
- **FR-F2:** Never mark a step or task `COMPLETED` unless objective verification passed (UIA value/window match, OCR substring/regex match, or VLM verification with confidence threshold).
- **FR-F3:** Handle application startup/rendering delays via polling with bounded timeout rather than brittle fixed sleeps.
- **FR-F4:** Assign an idempotency key per step and record execution state before/after dispatch to prevent accidental duplicate clicks, double typing, or duplicate submits.
- **FR-F5:** Detect failed or stuck actions (no screen change, wrong active window, focus stolen, timeout, dialog error) and perform bounded recovery (refocus, wait, re-plan from fresh observation, retry within limit, or escalate to user).
- **FR-F6:** Support pause/resume cleanly at step boundaries (and immediate cancel/stop anytime).
- **FR-F7:** Produce a concise final report summarizing completed steps, verification evidence, and any skipped/blocked items.

### FR-G: Security, Permissions & Privacy
- **FR-G1:** Enforce three permission levels on every planned action: `AUTO` (execute without prompt), `ASK` (block pending explicit user approval), and `BLOCK` (hard-deny regardless of LLM output).
- **FR-G2:** Require explicit, single-use, action-bound user approval (showing exact target app, action, text/parameters, and risk reason) before sending messages/emails, publishing content, making purchases/payments, submitting consequential forms, changing account/system settings, or deleting/overwriting important files.
- **FR-G3:** Hard-block credential extraction, disabling security tools, registry/policy tampering, hidden monitoring, elevation attempts, and arbitrary shell execution without explicit future opt-in + approval.
- **FR-G4:** Implement a hardware-independent Emergency Stop (GUI button + global hotkey e.g. `Ctrl+Alt+Shift+Esc` + voice keyword + corner failsafe) that works even if the AI model is frozen.
- **FR-G5:** Log every command, plan, permission decision, approval, action, verification outcome, and error in an append-only, secret-scrubbed, hash-chained audit table.
- **FR-G6:** Never persist raw screenshots to disk by default (in-memory only for active step); allow opt-in local retention with auto-expiry and one-click wipe.
- **FR-G7:** Provide strict localhost-only binding for Ollama (`127.0.0.1:11434`) with Ollama cloud offloading disabled by default.

### FR-H & FR-I: Memory & Storage
- **FR-H1:** Track current task context, completed steps, verification summaries, and active window snapshots in working memory.
- **FR-H2:** Store user-approved preferences explicitly (never silently learn sensitive actions or auto-approve permissions).
- **FR-H3:** Checkpoint task state after each step in SQLite so interrupted tasks (crash, reboot, emergency stop) can be inspected and *safely* resumed only after fresh observation + user confirmation.
- **FR-I1:** Store settings, task records, steps, approvals, audit logs, and recovery metadata in a single versioned SQLite database (WAL mode) under `%LOCALAPPDATA%\LocalDeskAssistant\`.
- **FR-I2:** Support validated TOML/JSON configuration files with zero hardcoded secrets and schema versioning/migrations.

---

## 5. Non-Functional Requirements

| ID | Category | Target / Constraint |
|----|----------|---------------------|
| NFR-1 | Memory Budget | Idle GUI + DB <= **350 MB**; + RapidOCR <= **900 MB**; Peak total assistant + active Ollama model <= **10 GB** (leaving >= 6 GB on 16 GB RAM laptop) |
| NFR-2 | Responsiveness | Emergency Stop latency <= **250 ms** (UI/hotkey) even while LLM/OCR is busy; UI event loop never blocks on inference/capture/audio |
| NFR-3 | Privacy / Network | Zero outbound network calls required during normal runtime; loopback-only Ollama; opt-in only for model downloads or future cloud adapter |
| NFR-4 | Privileges | Runs fully as standard (non-admin) Windows 11 user; no UAC prompt on install or launch |
| NFR-5 | Latency (Local, Realistic) | UIA+OCR capture <= **1.5 s** typical; VLM call target **5–25 s** on CPU/iGPU (model-dependent, benchmarked in M9); single rule-based/fast command <= **3 s** excluding app startup |
| NFR-6 | Reliability | No uncaught exceptions crash the GUI thread; clean SQLite recovery after abrupt termination; deterministic unit tests >= 80% coverage on `core/`, `security/`, `tasks/`, `storage/` |
| NFR-7 | Maintainability | Typed Python 3.12 code, clear Protocol interfaces between modules, structured JSON logging, automated CI checks |
| NFR-8 | Portability of Logic | All non-Win32 modules run and pass pytest on headless Linux CI via mock platform adapters |
| NFR-9 | Packaging & UX | Single-folder or installer-based Windows 11 deployment; uninstall cleanly removes program files; clear error messages for missing deps |
| NFR-10 | Existing Repo Safety | Zero edits to `make_video.py`, `requirements.txt`, or `.github/workflows/make-video.yml` |

---

## 6. First Prototype Acceptance Summary (Section 9 Alignment)

Milestone M4 (Prototype v0.1) must pass all 10 criteria on the target Windows 11 PC:
1. Launches as a Windows desktop app.
2. Enables and disables screen monitoring visibly.
3. Displays the live desktop capture when enabled.
4. Captures and analyzes a screenshot (window metadata + UIA + OCR + VLM option).
5. Accepts a text instruction.
6. Understands a simple screen-related request.
7. Performs one or more authorized mouse/keyboard actions.
8. Re-captures the screen after acting.
9. Verifies the result objectively (e.g., `"Hello"` confirmed inside Notepad document text).
10. Allows immediate stop at any point.

**Reference end-to-end test:** `"Open Notepad and type Hello."` (accounting for Windows 11 tabbed Notepad restoring prior sessions).

---

## 7. Explicit Assumptions & Missing Requirements

| Item | Current Assumption / Proposed Default | Status |
|------|--------------------------------------|--------|
| Language | English UI and voice commands for v1.0 | Proposed default (Hindi/Telugu/multilingual? See Doc 12) |
| Monitors | Single primary monitor first; multi-monitor offset support built into data structures and tested in M9 | Proposed default |
| Browser | Default system browser + UIA/OCR first; Playwright optional adapter later | Ask user (Doc 12) |
| Activation | Push-to-talk hotkey + button (no always-listening wake word in v1.0) | Proposed default |
| Cloud AI | Not integrated in v1.0; only an abstract disabled provider interface | Fixed per spec |
| File storage | Screenshots in-memory by default; opt-in disk cache with 7-day purge | Proposed default |
| Repo layout | Subdirectory `desktop_assistant/` inside `project-one-` | Ask user (Doc 12) |
| Commercial use | Assume personal/non-commercial until confirmed | Ask user (Doc 12) |
