# 12 — Risks, Limitations & Unresolved Questions

## 1. Risk Register

| ID | Risk | Likelihood | Impact | Mitigation |
|----|------|------------|--------|------------|
| R-01 | **Slow VLM inference on Ryzen 5 PRO 7535U (CPU / 660M iGPU)** | High | High | UIA-first / OCR-second / VLM-last architecture; default `qwen3-vl:2b` + `num_ctx=4096`; benchmark `2b` vs `4b` vs Vulkan/CPU in M9; transparent progress indicator |
| R-02 | **16 GB RAM exhaustion / Windows paging** | Medium | High | Single-model policy (`OLLAMA_MAX_LOADED_MODELS=1`), lazy-loaded OCR/STT/TTS, `psutil` watchdog (>85% warning), unload idle models |
| R-03 | **LLM hallucinations / mis-targeted clicks or bad JSON** | High | High | Deterministic UIA controls preferred; Pydantic schema repair; mandatory post-action verification; `SecurityGate` blocks risky targets; step cap |
| R-04 | **Prompt injection via malicious web/PDF/email text** | Medium | Critical | Untrusted data delimiters; strict tool schema; no raw shell tool; mandatory human approval for `ASK` actions; hard `BLOCK` rules; adversarial test suite |
| R-05 | **High-DPI / multi-monitor coordinate mismatch** | Medium | Medium | Initialize Per-Monitor-V2 DPI awareness before `pyautogui`/`Qt`; import `mss` first; prefer UIA controls over raw pixels; test at actual scaling |
| R-06 | **Windows 11 Notepad session restore / Electron apps w/ poor UIA** | High | Medium | Detect non-empty Notepad tab & press `Ctrl+N` safely; RapidOCR + VLM fallback for Electron/canvas apps lacking UIA |
| R-07 | **`faster-whisper` stalled maintenance & PyAV 19 breakage** | Medium | Medium | Pin Python 3.12 + `av>=11,<19`; wrap STT behind `STTPort` so we can swap to `whisper.cpp`/`pywhispercpp` without rewriting callers |
| R-08 | **PyTorch disk/RAM bloat from `kokoro`** | Medium | Low | Keep Voice inside optional `.[voice]` extra; benchmark CPU RAM; offer `piper-tts` (ONNX, GPL-3.0, voice license check) or `espeak-ng`/SAPI5 fallback |
| R-09 | **Accidental duplicate execution (double click/type/send)** | Medium | High | `ActionLedger` idempotency keys; verify-before-retry; non-idempotent actions require user confirmation |
| R-10 | **Linux sandbox vs Windows 11 verification gap** | Certain | Medium | Explicit dual-tier test reporting; mock adapters for CI; user executes Windows verification checklists at M1–M10 |
| R-11 | **Antivirus / SmartScreen false positives on PyInstaller EXE** | Medium | Low | Use PyInstaller one-dir layout (not one-file); document source build option; note code signing certificate costs money if distributing publicly |
| R-12 | **License mismatch (GPL-3.0 / Inno Setup commercial)** | Low | Medium | Default to MIT/Apache-2.0/BSD/LGPL stack (`kokoro`, `rapidocr`, `PySide6`, `mss`, `pywinauto`); flag `piper-tts` (GPL-3.0 + per-voice terms) and Inno Setup (> $5k commercial revenue) before bundling |
| R-13 | **Accidental interference with existing `project-one-` video renderer** | Low | High | Isolate everything in `desktop_assistant/`; verify `git diff` after every milestone |

---

## 2. Technical & Platform Limitations (Honest Boundaries)

1. **Elevated (Admin) Windows:** Windows **UIPI** prevents a standard-user assistant from observing input or sending keystrokes/clicks to Administrator windows (Task Manager, elevated Terminal, UAC prompts, Registry Editor). This is a Windows security feature, not a bug.
2. **DRM & Secure Desktop:** Windows Lock Screen, UAC secure desktop, and DRM-protected streaming video appear black to `mss` / screen capture APIs.
3. **Custom-Rendered / Game / Canvas UIs:** Apps without Windows UI Automation trees fall back to OCR + small 2–4B VLM, which has lower precision than semantic controls and higher latency.
4. **Small Local Model Reasoning Limits:** A 2B–4B quantized model will not match frontier cloud models on ambiguous 15-step planning or subtle visual reading; tasks should be decomposed clearly with strong verification and human escalation when stuck.
5. **AMD Radeon 660M Acceleration:** Ollama on Windows AMD iGPUs may run CPU-only or via Vulkan depending on exact driver & Ollama release — actual throughput must be measured on the target laptop (do not assume discrete-GPU speeds).
6. **Always-On Background Wake Word:** Excluded from v1.0 defaults due to continuous CPU/mic usage and privacy concerns; push-to-talk is safer and leaner.
7. **Unverified Target Machine Details:** Exact Python version, Ollama version, pulled models, free SSD space, display scaling, Windows 11 edition/build, Notepad version, mic device, and RAM speed are **unknown** until the Doc 11 inspection script runs on the user's PC.

---

## 3. Sensible Defaults Proposed (Non-Blocking — Easy to Change Later)

| Area | Proposed Default | Rationale |
|------|------------------|-----------|
| Working app name | `LocalDesk Assistant` (`localdesk`) | Clear, neutral, easy to rename before M10 |
| Target Python | `3.12.x` (64-bit) | Broadest wheel compatibility (`PySide6`, `kokoro`, `faster-whisper`, `rapidocr`) |
| Default monitoring state at launch | `OFF` | Prevents accidental/unexpected capture immediately on boot |
| Default Emergency Stop hotkey | `Ctrl+Alt+Shift+Esc` | Unlikely to collide with standard Windows/app shortcuts; user-editable |
| Default preview refresh rate | `1 FPS` (configurable 0.2–5 FPS) | Smooth enough to monitor without burning CPU/battery |
| Default `num_ctx` | `4096` tokens | Protects 16 GB RAM from KV-cache expansion |
| Default screenshot/audio retention | **Off** (in-memory only) | Maximum privacy, zero disk bloat |
| Default UI & voice language | English | Best accuracy on `tiny.en`/`base.en`/`kokoro` in v1.0 |
| Default `max_steps` per task | `25` steps | Stops runaway loops safely |
| Default approval timeout | `60 s` (defaults to **Deny** on expiry) | Fail-closed safety |
| Default shell/terminal execution | `BLOCK` in v1.0 | Eliminates biggest prompt-injection & destructive-command risk while delivering full desktop control |
| Packaging format (M10) | PyInstaller one-dir | Faster launch & fewer AV false positives than one-file |

---

## 4. Open Questions — Resolved Defaults (2026-12-16)

User approved proceeding with all proposed defaults:
1. **Repository placement:** `project-one-/desktop_assistant/` (leaving `make_video.py`, `requirements.txt`, and `.github/` untouched).
2. **Default local model profile:** Unified **`qwen3-vl:2b`** (`num_ctx=4096`, loopback-only `127.0.0.1:11434`, cloud tags blocked).
3. **Browser automation scope:** Default browser launch + UIA/OCR/vision (Playwright deferred as optional extra).
4. **Terminal / PowerShell permission:** Hard **`BLOCK`** in v1.0.
5. **Screenshot & audio retention:** **In-memory only** (`save_screenshots = false`, `save_audio = false`).
6. **Voice activation & language:** **Push-to-talk**, **English** (implemented in M5).
7. **Intended use / licensing:** Personal non-commercial default (MIT/Apache-2.0/BSD/LGPL core stack).

---

## 5. Pending Target Verification

Milestone **M1** foundation is implemented and headless-tested in Linux. Before/during **M2 (Screen Observation & Privacy)**, please share the JSON output from:

```powershell
python desktop_assistant\scripts\inspect_windows_env.py
```

And confirm approval to proceed to **Milestone M2** (implementing `platform/windows/{dpi,capture,window,uia}.py` + `vision/{manager,diff,ocr,redactor,vlm}.py`).
