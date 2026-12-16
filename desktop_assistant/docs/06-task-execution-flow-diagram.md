# 06 — Task-Execution Flow Diagram

## 1. Task Engine State Machine (11-Step Mandatory Cycle)

```text
                             [User Submits Command]
                                       │
                                       ▼
                               ┌──────────────┐
                               │   PENDING    │ (assign task_id, log receipt)
                               └──────┬───────┘
                                      ▼
                        ┌──────────────────────────┐
                        │      UNDERSTANDING       │ (fast-path control check:
                        │  Intent + Goal Parsing   │  stop/pause/unsafe/question)
                        └──────┬────────────┬──────┘
                               │            │
             Read-only/Chat ───┘            └──► Unsafe/Unsupported ──► BLOCKED / REPORTED
                               │
                               ▼ (requires desktop interaction)
                        ┌──────────────┐
                   ┌───►│  OBSERVING   │◄───────────────────────────┐
                   │    │ (Capture +   │  (re-observe after action  │
                   │    │  UIA + OCR   │   or before replan)        │
                   │    │  + Privacy)  │                            │
                   │    └──────┬───────┘                            │
                   │           ▼                                    │
                   │    ┌──────────────┐                            │
                   │    │   PLANNING   │ (bounded plan, step schema │
                   │    │ (LLM/FastPath│  + verification predicate) │
                   │    └──────┬───────┘                            │
                   │           ▼                                    │
                   │    ┌──────────────┐                            │
                   │    │ AUTHORIZING  │ (SecurityGate checks next  │
                   │    │ (AUTO/ASK/   │  step: policy + ledger)    │
                   │    │  BLOCK)      │                            │
                   │    └──┬───┬───┬───┘                            │
                   │       │   │   │                                │
                   │ BLOCK │   │   │ AUTO                           │
                   │       │   │   └───────────────────┐            │
                   │       │   │ ASK                   │            │
                   │       │   ▼                       │            │
                   │       │ ┌───────────────────┐     │            │
                   │       │ │ AWAITING_APPROVAL │     │            │
                   │       │ │ (modal + timeout) │     │            │
                   │       │ └──┬─────────────┬──┘     │            │
                   │       │    │ Deny/Expire │ Approve│ (single-use│
                   │       │    ▼             │ nonce) │  token)    │
                   │       │  CANCELLED /     │        │            │
                   │       │  SKIPPED         ▼        ▼            │
                   │       │              ┌──────────────┐          │
                   │       │              │  EXECUTING   │          │
                   │       │              │ (ActionLedger│          │
                   │       │              │  + StopGate) │          │
                   │       │              └──────┬───────┘          │
                   │       │                     ▼                  │
                   │       │              ┌──────────────┐          │
                   │       │              │  VERIFYING   │          │
                   │       │              │ (Re-observe  │──────────┘ (more steps remain)
                   │       │              │  + Evaluate) │
                   │       │              └──┬───────┬───┘
                   │       │                 │       │
                   │       │       Fail      │       │ All steps verified
                   │       │                 ▼       ▼
                   │       │         ┌────────────┐ ┌───────────┐
                   │       │         │ RECOVERING │ │ COMPLETED │ (final report)
                   │       │         │ (bounded   │ └───────────┘
                   │       │         │  retry ≤2, │
                   │       │         │  refocus / │
                   │       │         │  replan ≤2)│
                   │       │         └──┬──────┬──┘
                   │       │            │      │
                   │       └────────────┼──┐   └──► Retryable ──► back to OBSERVING
                   │                    │  │
                   ▼                    ▼  ▼
             [BLOCKED/FAILED]        [FAILED] (report blocker & evidence clearly)

  Cross-cutting interrupts valid from ANY active state:
    • Emergency Stop (UI / hotkey / voice) ──► IMMEDIATE ABORT ──► STOPPED (checkpoint saved)
    • Pause (at step boundary; never leaves mid-shortcut held) ──► PAUSED ──► Resume (re-observe first!)
    • Monitoring Disabled ──► AUTO-PAUSE (never act blind!)
```

---

## 2. Duplicate-Execution Prevention (`ActionLedger`)

Every action step receives a deterministic `idempotency_key = SHA256(task_id + step_index + action_type + canonical_params)`.

```text
Before executing step:
  1. Look up idempotency_key in SQLite action_ledger.
  2. If status == 'DISPATCHED' (e.g., crash occurred right after click/type):
       -> DO NOT blind-retry!
       -> Re-observe screen first and run step verifier.
       -> If desired post-state already exists -> mark 'VERIFIED_AFTER_CRASH', skip re-execution.
       -> Else if action is non-idempotent (send/submit/delete/pay/type_append) -> ASK user before retry!
  3. If status == 'VERIFIED' -> skip (already complete).
  4. Else -> insert status = 'DISPATCHED', execute action, update to 'EXECUTED', then 'VERIFIED' or 'FAILED'.
```

---

## 3. Bounded Error Recovery Policy

| Failure Class | Automatic Safe Recovery | Max Attempts | Escalation If Exhausted |
|---------------|-------------------------|--------------|-------------------------|
| App still launching / page loading | Poll condition (`wait_until`) with exponential backoff | Up to 15 s (app launch) | Capture error screen + report timeout |
| Wrong window focused / focus stolen | Refocus target window via `WindowManager`, re-observe | 2 attempts | Pause & ask user to clear modal/popup |
| UIA element missing / moved | Refresh UIA tree → fallback to RapidOCR text lookup → fallback to VLM grounding | 1 replan per step | Ask user or fail gracefully |
| Text mismatch after typing (e.g. dropped chars / focus lost) | Clear/re-focus **only** if blank target owned by current task; otherwise ask | 1 retry (never blindly double-type!) | Report exact mismatch (`expected` vs `observed`) |
| Unexpected dialog (Save prompt, UAC, login, update popup) | **Never** auto-click destructive/unknown button; pause & capture | 0 auto-clicks | Show user dialog summary & ask how to proceed |
| Ollama timeout / malformed JSON | Retry w/ strict JSON repair prompt → deterministic fast-path fallback if supported | 2 attempts | Report model error & troubleshooting hint |
| System RAM > 85% / OOM warning | Unload idle STT/TTS/OCR, reduce `num_ctx` | 1 trim | Pause task & notify user |
| Emergency Stop triggered | Release held modifier keys, abort active call, save checkpoint | Immediate | Require explicit user reset before starting next task |

---

## 4. Reference End-to-End Trace: `"Open Notepad and type Hello."`

> **Windows 11 Notepad gotcha handled explicitly:** Windows 11 Notepad is tabbed and restores previous session tabs by default. The assistant must **not** blindly type into a restored document containing the user's prior notes!

```text
Step 0 — Receive & Understand
  Input:  "Open Notepad and type Hello."
  Intent: multi_step_desktop_task (goal: launch/focus Notepad clean tab, enter "Hello", verify)

Step 1 — Observe (Pre-state)
  Check:  monitoring_enabled == True, stop_flag == False
  Capture: MSS frame + foreground window + UIA summary
  Output: e.g., foreground="LocalDesk Assistant", Notepad not focused

Step 2 — Plan (Deterministic fast-path OR Ollama JSON plan)
  [1] open_app(app_id="notepad")
        permission: AUTO | verify: window_exists(process="Notepad.exe")
  [2] focus_window(process="Notepad.exe")
        permission: AUTO | verify: foreground_process == "Notepad.exe"
  [3] ensure_clean_document()  # If restored tab has existing text -> shortcut Ctrl+N
        permission: AUTO | verify: active_editor_text == ""
  [4] type_text(target="document_editor", text="Hello", method="uia_or_sendinput")
        permission: AUTO | verify: uia_document_contains("Hello") OR ocr_contains("Hello")

Step 3 — Authorize & Execute Step 1: open_app("notepad")
  SecurityGate: AUTO (allowlisted system app: notepad.exe) -> AuthToken issued
  Ledger: insert key#1 = DISPATCHED
  ActionExecutor: launch notepad.exe (shell=False)
  Poll: wait up to 10 s for Notepad.exe window -> FOUND!
  Re-observe & Verify: window_exists == True -> key#1 = VERIFIED

Step 4 — Authorize & Execute Step 2: focus_window("Notepad.exe")
  SecurityGate: AUTO -> AuthToken issued
  ActionExecutor: bring Notepad window to foreground
  Re-observe & Verify: foreground_process == "Notepad.exe" -> VERIFIED

Step 5 — Authorize & Execute Step 3: ensure_clean_document()
  Observe UIA `Document` / `Edit` control value:
    - If empty: skip Ctrl+N (no unnecessary tab!).
    - If non-empty (Win11 restored user's previous tab!): press Ctrl+N to open a fresh
      blank tab so user's existing text is NOT modified! Verify editor is now empty.

Step 6 — Authorize & Execute Step 4: type_text("Hello")
  SecurityGate: AUTO (non-sensitive target: Notepad blank buffer, non-submit text)
  Ledger: insert key#4 = DISPATCHED
  ActionExecutor: focus editor element, type "Hello" (stops mid-stream if stop_flag set)
  Wait: 200 ms stabilization
  Re-observe: capture fresh screenshot + read UIA Document text (+ OCR fallback if UIA empty)
  Verify:
    - Primary: UIA text == "Hello" (PASS!)
    - Fallback: OCR finds "Hello" inside Notepad editor bounding box (PASS!)
  Ledger: key#4 = VERIFIED

Step 7 — Report
  Message: "Done. Opened Notepad in a clean tab, typed 'Hello', and verified 'Hello' is visible in the document (verified via UI Automation)."
  Audit: all 4 steps hash-chained in SQLite audit_events.
  Screenshot: in-memory frame discarded (save_screenshots=false).
```

---

## 5. Safe Pause, Resume & Crash Recovery

- **Pause:** Sets `pause_requested`. Finishes the *atomic* current step (or releases held keys immediately), writes `task_checkpoint` to SQLite, enters `PAUSED`.
- **Resume:** Checks `monitoring_enabled == True` and `emergency_stop == False`, **re-observes the desktop** (never assumes the screen stayed unchanged while paused!), verifies preconditions of the next incomplete step, and continues or replans.
- **After Crash / Restart:** On startup, if an unfinished task exists in `tasks` (`status IN ('EXECUTING','PAUSED','AWAITING_APPROVAL')`), LocalDesk **does NOT auto-resume**. It displays a banner: *"Interrupted task found: [title]. Inspect status, re-observe screen, and choose Resume or Discard."*
