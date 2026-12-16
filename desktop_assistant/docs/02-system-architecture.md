# 02 — System Architecture

## 1. Architectural Style

LocalDesk Assistant uses a **modular Hexagonal (Ports & Adapters) architecture** driven by a central asynchronous `Orchestrator` and typed `EventBus`.

Key design principles:
1. **Strict isolation of OS-specific code:** Every Windows API call (`pywin32`, `uiautomation`, `pywinauto`, `mss`, `pyautogui`, global hotkeys) lives behind abstract `Protocol` interfaces under `localdesk/platform/`. A `mock/` adapter enables complete unit and integration testing on Linux CI and safe dry-run simulation on Windows.
2. **UI thread stays responsive:** PySide6 runs solely on the main Qt thread. Long-running work (screen capture, OCR, Ollama inference, Whisper STT, Kokoro TTS, action execution) runs on dedicated worker threads/asyncio task pool communicating exclusively via thread-safe events/signals.
3. **Safety sits *outside* the LLM:** The `SecurityGate` (`PermissionPolicy` + `ApprovalManager` + `EmergencyStop`) wraps the `ActionExecutor`. No LLM output can bypass authorization, invoke raw shell commands, or disable monitoring.
4. **Hardware-aware single-model memory policy:** Optimized for **AMD Ryzen 5 PRO 7535U (6C/12T Zen 3+, Radeon 660M iGPU ~2 GB shared VRAM max, ~16 GB RAM)**. Only **one** Ollama model is resident at a time, with bounded context (`num_ctx=4096`) and idle unloading.
5. **Local-first by default:** All inference, OCR, STT, TTS, and storage execute locally; Ollama HTTP client binds strictly to `127.0.0.1:11434`.

---

## 2. High-Level Component Architecture

```text
+-------------------------------------------------------------------------------+
|                      PySide6 Desktop Application (Main Thread)                |
|  Dashboard | Chat | Voice Bar | Live Preview | Task Progress | Approvals |    |
|  Settings  | History | System Tray | Monitoring Badge | EMERGENCY STOP Button |
+---------------------------------------+---------------------------------------+
                                        | Qt Signals / Commands (typed DTOs)
                                        v
+-------------------------------------------------------------------------------+
|                  Central Orchestrator & Typed EventBus (Core)                 |
|  AppState | ConfigManager | ShutdownCoordinator | SessionController           |
+----+-----------+------------+------------+------------+-----------+-----------+
     |           |            |            |            |           |
     v           v            v            v            v           v
+---------+ +----------+ +----------+ +----------+ +---------+ +-----------+
| Vision  | | Intelli- | |   Task   | | Security | |  Voice  | |  Memory   |
| Module  | | gence    | |  Engine  | |   Gate   | | Module  | |  Module   |
+----+----+ +----+-----+ +----+-----+ +----+-----+ +----+----+ +-----+-----+
     |           |            |            |            |            |
     |           |            +-----+------+            |            |
     |           |                  | (AuthorizedAction)|            |
     |           |                  v                   |            |
     |           |            +-----------+             |            |
     |           |            | Computer  |             |            |
     |           |            |  Control  |             |            |
     |           |            +-----+-----+             |            |
     |           |                  |                   |            |
     +-----------+--------+---------+---------+---------+            |
                          |                   |                      |
                          v                   v                      v
         +--------------------------+  +--------------+  +------------------+
         |   Platform Adapters      |  | Local Runtimes|  |  SQLite Storage  |
         | windows/  |   mock/      |  | Ollama       |  |  (WAL mode)      |
         | - MSS     | - Fixtures   |  | (127.0.0.1)  |  |  Settings        |
         | - Win32   | - FakeDesktop|  | RapidOCR ONNX|  |  Tasks & Steps   |
         | - UIA     | - Virtual    |  | faster-whisp.|  |  Approvals       |
         | - PyWinAuto  Inputs      |  | Kokoro/eSpeak|  |  Audit HashChain |
         | - Hotkeys |              |  | (Playwright*)|  |  Preferences     |
         +--------------------------+  +--------------+  +------------------+
         (* optional feature-flagged browser adapter)
```

---

## 3. Module Responsibilities & Contracts

| Module | Core Responsibility | Depends On (Interfaces) | Must NOT Do |
|--------|---------------------|-------------------------|-------------|
| `ui` | Render state, live preview, approvals, settings; emit user intents & stop signals | `core.contracts`, `EventBus` | Call Ollama, Win32, MSS, SQLite, or PyAutoGUI directly |
| `core` | Coordinate lifecycle, route events, manage config & clean shutdown | All module `Protocol`s | Contain Windows-specific imports |
| `vision` | Capture desktop (only when enabled), inspect active window, read UIA tree, run OCR, invoke VLM, redact sensitive regions | `platform.Capture`, `platform.Window`, `platform.UIA`, `intelligence.VisionModel`, `security.PrivacyGuard` | Execute clicks/keys or ignore monitoring flag |
| `intelligence` | Intent detection, task planning, structured JSON parsing, error analysis, model selection, context trimming | `OllamaClient`, `core.contracts` | Execute actions or bypass `SecurityGate` |
| `tasks` | Run the observe→understand→plan→authorize→act→verify→recover state machine, enforce idempotency ledger, checkpoints | `vision`, `intelligence`, `security`, `control`, `memory` | Dispatch raw unverified actions or run infinite retries |
| `security` | Classify actions (`AUTO`/`ASK`/`BLOCK`), manage single-use approval tokens, atomic Emergency Stop, privacy masking, hash-chained audit log | `storage.AuditRepo`, `platform.Hotkey` | Trust LLM-declared risk labels |
| `control` | Execute authorized UIA/mouse/keyboard/window/browser operations, post-action stabilization wait | `platform.Input`, `platform.Window`, `platform.UIA`, `security.EmergencyStop` | Run any action without valid `AuthorizationToken` |
| `voice` | Push-to-talk mic capture, VAD, STT, fast-path stop/pause/resume keyword detection, TTS with cancellation | `platform.Audio`, `EventBus` | Block GUI or leave microphone hot when disabled |
| `memory` | Active task context, verified step summaries, user-approved preferences, crash recovery snapshots | `storage.*Repo` | Persist secrets/passwords or auto-approve permissions |
| `storage` | SQLite WAL schema, migrations, parameterized queries, atomic transactions, config TOML validation | stdlib `sqlite3`, `tomllib` | Perform network calls or business policy decisions |
| `platform` | OS abstraction Protocols + `windows/` real adapters + `mock/` headless adapters | OS SDKs (only inside `windows/`) | Leak Win32 types into upper layers |

---

## 4. Concurrency & Threading Model

To keep the Qt UI responsive and **Emergency Stop <= 250 ms** even during heavy CPU/iGPU inference:

| Thread / Worker | Workload | Priority & Isolation |
|-----------------|----------|----------------------|
| **Main (Qt GUI Thread)** | Painting, user clicks, preview scaling, approval dialog, tray icon | Never sleeps or blocks on I/O |
| **Hotkey / Stop Listener** | Dedicated lightweight OS hotkey listener (Windows `RegisterHotKey` message loop) | Highest responsiveness; flips `threading.Event` (`stop_flag`) immediately with zero lock contention |
| **Task Worker (asyncio loop thread)** | Task engine state machine, step sequencing, HTTP calls to Ollama (`httpx.AsyncClient` with cancellation) | Checks `stop_flag` before/after every await and inside loops |
| **Vision / Capture Thread** | Single-threaded MSS capture (`mss` instances are created per thread to remain thread-safe!), active window check, UIA COM worker (`CoInitialize` STA!), RapidOCR CPU inference | Bounded queue (`maxsize=1`, drop stale frames) to prevent RAM buildup |
| **Control Worker (STA thread)** | `pywinauto` UIA/Win32 calls and `pyautogui` input dispatch — **dedicated STA COM thread** to avoid cross-thread COM errors | Checks `stop_flag` immediately before every input event; aborts typing mid-string if triggered |
| **Audio / Voice Thread** | `sounddevice` callback (ring buffer only), VAD, STT worker (subprocess or thread), TTS playback worker (cancellable stream) | Never blocks Task Worker or UI |
| **Storage Writer Queue** | Serialized SQLite WAL writer (single connection owner or thread-local connections with short transactions) | Avoids `database is locked` contention |

> **Critical Windows technical detail:** Windows UI Automation / `comtypes` requires **COM initialization (`CoInitialize`)** on the thread accessing UIA objects, and `mss` + `pyautogui` have DPI-awareness import ordering rules (import `mss` / call `SetProcessDpiAwarenessContext(PER_MONITOR_AWARE_V2)` once at startup *before* creating Qt/PyAutoGUI objects, or align with Qt's DPI policy). This will be verified directly on Windows 11 in M1–M2.

---

## 5. Hardware Resource & Model Execution Budget (Ryzen 5 PRO 7535U / 16 GB RAM)

From verified AMD reference specs ([AMD Ryzen 5 PRO 7535U](https://www.amd.com/en/products/processors/laptop/ryzen-pro/7000-series/amd-ryzen-5-pro-7535u.html)):
- **CPU:** Zen 3+, 6 cores / 12 threads, AVX2 (no AVX-512), 15–30 W TDP.
- **iGPU:** Radeon 660M, 6 CUs, up to ~2 GB shared GPU memory.
- **Memory:** Dual-channel DDR5-4800 or LPDDR5-6400 (max theoretical 76.8–102.4 GB/s shared between CPU and iGPU).

### Memory Budget Allocation (Total: 16 GB)

| Consumer | Idle RAM | Active Task Peak RAM | Notes |
|----------|----------|----------------------|-------|
| Windows 11 OS + background apps | 4.5–5.5 GB | 5.0–6.0 GB | Target user's browser/apps share remainder |
| PySide6 GUI + core + SQLite | 0.25–0.35 GB | 0.35–0.50 GB | Preview frame kept scaled in memory |
| RapidOCR (ONNX CPU, lazy-loaded) | 0 GB (lazy) | 0.35–0.65 GB | Optional auto-unload after idle |
| faster-whisper (`base`/`small` int8, lazy) | 0 GB (lazy) | 0.35–0.95 GB | Loaded on demand during voice mode |
| Kokoro-82M TTS (lazy) | 0 GB (lazy) | 0.50–0.90 GB | Falls back to ~15 MB `espeak-ng`/SAPI5 if low RAM |
| Ollama active model (`num_ctx=4096`) | 0 GB (unloaded) | **3.5–5.5 GB** | Single model policy (`OLLAMA_MAX_LOADED_MODELS=1`) |
| **Total Assistant + Ollama** | **~0.3 GB** | **~5.2–8.5 GB** | Leaves **>= 7 GB** headroom during normal use |
| **Combined w/ Windows** | **~5.0–5.8 GB** | **~10.2–14.5 GB** | Hard watchdog warning at >85% system RAM |

### Model Selection Policy (`ModelRouter`)
- **Single-model rule:** Enforce `keep_alive="5m"` and explicit model swap (`keep_alive=0` on previous model) whenever switching between a text model and a vision model.
- **Context cap:** Default `num_ctx=4096` (do *not* leave Ollama VLM models at default 128K–256K context, which would blow through 16 GB RAM).
- **Vision-last escalation:** Always run fast, cheap **UIA + Active Window + Diff** first; run **OCR** second if UIA lacks text; invoke **VLM** only when spatial/visual understanding is genuinely needed or explicitly requested.

---

## 6. Process Boundary & Future Isolation Options

For **v1.0**, LocalDesk runs as a **single standard-user desktop process** (with dedicated worker threads) communicating over loopback HTTP to the user's existing Ollama daemon, plus optional short-lived subprocesses for `espeak-ng` or app launching (`subprocess.Popen` with `shell=False` and allowlisted paths).

Why not microservices in v1.0?
- Lower idle RAM overhead on a 16 GB laptop.
- Simpler Windows packaging (PyInstaller) and startup/shutdown lifecycle.
- Easier debugging and zero IPC serialization latency for frame previews.

Optional process-isolation upgrade path (post-v1.0): Run OCR / STT inference in a restartable child worker process if any native ONNX/CTranslate2 library exhibits memory leaks or crashes.

---

## 7. Key Architecture Decision Records (ADRs)

| ADR | Decision | Rationale | Alternative Rejected |
|-----|----------|-----------|----------------------|
| ADR-01 | PySide6 desktop shell | Native Qt 6 widgets, system tray, LGPLv3, Python 3.12 Win64 wheels, low RAM vs Electron | Electron/Tauri (heavier RAM or extra Rust/Node complexity alongside Python control stack) |
| ADR-02 | UIA-first, Vision-second, Coordinate-last | Dramatically faster, deterministic, lower CPU/RAM on Ryzen 7535U, immune to slight theme/resize shifts | Pure screenshot-to-VLM mouse guessing (slow & error-prone at 2–4B scale) |
| ADR-03 | Strict `SecurityGate` with cryptographic single-use approval tokens | Prevents prompt-injection or LLM bugs from executing consequential actions | Prompt-only safety instructions |
| ADR-04 | Single active Ollama model + `num_ctx=4096` | Prevents paging/OOM on 16 GB shared CPU/iGPU RAM | Loading 7B–11B + separate LLM simultaneously |
| ADR-05 | Subdirectory `desktop_assistant/` with isolated venv | Preserves existing `make_video.py` / n8n CI workflow untouched | Modifying root `requirements.txt` |
| ADR-06 | Python 3.12 target runtime | Avoids Python 3.14 incompatibilities in `faster-whisper`, supports `kokoro` (3.10–3.12), `PySide6`, `rapidocr` | Python 3.14 (bleeding edge breaks audio/ML wheels) |
