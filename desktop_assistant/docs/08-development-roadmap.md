# 08 — Development Roadmap

## 1. Phase-to-Milestone Mapping

The 11 required development phases map cleanly onto **Milestones M0–M10**. We prioritize reaching the **Section 9 First Working Prototype** at **M4** (using text commands first so voice installation complexity does not delay proving the core observe→plan→authorize→act→verify loop!), then complete Voice in **M5** and full autonomy/hardening in **M6–M10**.

> **Rule for every milestone:** Explain scope → Implement code → Run automated (+ manual Windows when applicable) tests → Show results → Fix failures → Confirm acceptance criteria → Obtain user approval before consequential changes.

---

## 2. Roadmap Overview

```text
M0 (Ph 1)  Planning & Env Inspection         [CURRENT — Docs v1.0 + Windows inspection pending]
   │
   ▼
M1 (Ph 2)  Desktop App Foundation            [PySide6 shell, DI, EventBus, SQLite, MockDesktop, Win Inspector]
   │
   ▼
M2 (Ph 3)  Screen Observation & Privacy      [MSS capture, Win32 window, UIA tree, RapidOCR, redactor, VLM port]
   │
   ▼
M3 (Ph 4)  Computer Control & Verification   [pywinauto/pyautogui, DPI coords, allowlisted launcher, Stop gate]
   │
   ▼
M4 (Ph 6*) Local AI Brain + Text Prototype   [Ollama loopback, ModelRouter, Planner, Verifier]
   │         ★ FIRST PROTOTYPE GATE v0.1 ★   ("Open Notepad and type Hello." verified on Windows 11!)
   ▼
M5 (Ph 5)  Voice Input, Output & Controls    [sounddevice, VAD, faster-whisper, Kokoro/eSpeak, stop/pause voice]
   │
   ▼
M6 (Ph 7)  Autonomous Multi-Step Task Engine [Full state machine, ActionLedger, RecoveryManager, Playwright*]
   │
   ▼
M7 (Ph 8)  Full Security & Approval Hardening[Hash-chained audit, ApprovalDialog UX, injection suite, DPAPI*]
   │
   ▼
M8 (Ph 9)  Memory & Recovery                 [Working memory, approved preferences, crash-resume re-observe]
   │
   ▼
M9 (Ph 10) Testing, Benchmarking & Tuning    [RAM/CPU/tok/s on 7535U, OCR/STT accuracy, soak & failure tests]
   │
   ▼
M10 (Ph 11) Windows Packaging & Release      [PyInstaller one-dir, Inno Setup per-user, runbooks, clean-PC test]

(* = Phase 6 pulled ahead of full Phase 5 so Prototype v0.1 proves end-to-end computer control first;
     Playwright browser adapter & DPAPI are optional feature-flagged items.)
```

---

## 3. Detailed Milestone Breakdown

| Milestone | Phase | Key Deliverables | Can Verify in Linux Sandbox? | Requires Windows 11 Target PC? |
|-----------|-------|------------------|------------------------------|-------------------------------|
| **M0** | Phase 1 | 12 planning docs (`docs/01–12`), sandbox inspection, read-only Windows inspection command, user decisions | Yes (docs only) | Yes (to run inspection command & confirm specs) |
| **M1** | Phase 2 | `pyproject.toml`, `core/`, `storage/` (SQLite WAL + migrations), `platform/mock/`, PySide6 shell (dashboard, empty preview, status badges, Emergency Stop button, settings stub), `scripts/inspect_windows_env.py` | **Yes** (`pytest` + `pytest-qt` offscreen) | Yes (verify launch, tray icon, DPI look, capture env JSON) |
| **M2** | Phase 3 | `platform/windows/{dpi,capture,window,uia}.py`, `vision/{manager,diff,ocr,redactor,vlm}.py`, live preview toggle, monitoring OFF blanking, blocklist & password masking | Partial (mock capture + redactor + RapidOCR unit tests) | **Yes** (real desktop capture, UIA tree, DPI scaling, blocklist test) |
| **M3** | Phase 4 | `platform/windows/{input,apps,hotkey}.py`, `control/{executor,wait,verification}.py`, Notepad & Calculator deterministic safe tests, global Emergency Stop hotkey | Partial (`FakeDesktop` actions + Stop flag + wait tests) | **Yes** (real Notepad launch, typing, focus, hotkey latency <=250 ms) |
| **M4 ★** | Phase 6 + Text part of Ph 5 | `intelligence/{ollama_client,router,interpreter,planner,verifier_llm,prompts}.py`, ChatPanel wired to TaskEngine (text-only v0.1), **Prototype v0.1 release** | Partial (mock Ollama JSON repair, cloud-reject, routing tests) | **Yes** (real Ollama `qwen3-vl:2b`/`4b`, E2E `"Open Notepad and type Hello."`) |
| **M5** | Phase 5 | `voice/{controller,audio_io,vad,stt,tts,commands}.py`, VoiceBar UI, push-to-talk hotkey, instant voice `stop`/`pause`/`resume`, Kokoro + `espeak-ng`/SAPI5 fallback | Partial (WAV fixtures + command matcher + mock playback) | **Yes** (real mic, WER check, latency, barge-in TTS interrupt) |
| **M6** | Phase 7 | Full `tasks/{engine,ledger,recovery}.py`, multi-step orchestration, slow-app polling, duplicate-prevention crash tests, optional Playwright `[browser]` adapter | **Yes** (rich `FakeDesktop` fault-injection tests) | **Yes** (real multi-step workflow: Notepad + browser search + folder nav) |
| **M7** | Phase 8 | Full `security/{policy,approvals,emergency,privacy,audit}.py`, `ApprovalDialog` (click-guard, default Deny, crop preview), prompt-injection test suite, secret scrubber, hash-chain verifier | **Yes** (security suite + UI tests) | **Yes** (real blocklisted window, password field masking, hotkey under load) |
| **M8** | Phase 9 | `memory/{working,preferences,history,checkpoint}.py`, `HistoryPanel`, interrupted-task safe resume banner (never auto-resumes!) | **Yes** (simulated crash & restart tests) | **Yes** (real kill/relaunch + Windows reboot recovery check) |
| **M9** | Phase 10 | Full test run, Ryzen 7535U benchmark report (RAM, CPU, model tok/s, OCR ms, STT RTF, Stop latency), bug fixes, model/context tuning | Partial (coverage, ruff, mypy, CI matrix) | **Yes** (full live benchmark & 2-hour soak test on 16 GB laptop) |
| **M10** | Phase 11 | `packaging/localdesk.spec` (PyInstaller one-dir), `packaging/installer.iss` (non-admin per-user Inno Setup), end-user guide, troubleshooting FAQ, clean-directory install test | Partial (spec syntax & docs) | **Yes** (build EXE/installer & verify fresh install/uninstall) |

---

## 4. Effort & Sequencing Guidance (Indicative, Not Fixed Deadlines)

Actual duration depends on Windows testing turnaround, Ollama model performance on the Radeon 660M/Ryzen 7535U, and optional scope choices (Playwright, multilingual voice, commercial licensing). Indicative build effort for solo agent + user testing:
- **M0:** Complete (pending user review).
- **M1–M4 (First Prototype v0.1):** Core focus — smallest vertical slice that proves real, safe, verified desktop control.
- **M5 (Voice):** Independent module once M4 works; zero risk of breaking text control.
- **M6–M8 (Autonomy, Security, Memory):** Highest engineering rigor — thorough fault-injection & red-team testing.
- **M9–M10 (Optimize & Package):** Performance tuning against real hardware measurements + clean Windows install.

---

## 5. Change Control & Existing Repo Protection

- Every milestone works inside `desktop_assistant/` on the active working branch.
- Zero modifications to `make_video.py`, `requirements.txt`, or `.github/workflows/make-video.yml`.
- Any dependency addition, permission rule relaxation, or architecture shift requires explicit review before merging.
