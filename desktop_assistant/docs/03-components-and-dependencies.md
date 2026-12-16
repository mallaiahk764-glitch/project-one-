# 03 — Component and Dependency List

> **Verification note:** Package versions, Python compatibility, maintenance status, and licenses below were checked against PyPI/GitHub/vendor sources on **2026-12-16** via web search. Before locking dependencies on Windows 11, run `pip index` / `pip install --dry-run` inside the Windows 11 venv and generate a pinned lockfile (`requirements.lock` / `uv.lock`).

---

## 1. Runtime & System Components

| Component | Recommended Version | License | Already Reported on Target PC? | Purpose & Notes |
|-----------|---------------------|---------|-------------------------------|-----------------|
| OS | Windows 11 (x64) | Proprietary | Yes | Target runtime environment |
| Python | **3.12.x** (64-bit) | PSF | Yes (version unverified!) | Recommended floor/cap: avoids `faster-whisper` Python 3.14 breakage & satisfies `kokoro` (3.10–3.12) |
| Ollama | **>= 0.12.7** (latest stable) | MIT | Yes (version unverified!) | Required for `qwen3-vl` local vision models; bind strictly to `127.0.0.1:11434`, cloud offload disabled |
| FFmpeg | Latest stable | LGPL/GPL (build dependent) | Yes (version unverified!) | Audio conversion/fallback utility; not mandatory if using `sounddevice` PCM buffers directly |
| eSpeak NG | Latest MSI (Windows) | GPL-3.0 | Yes (version unverified!) | Phonemizer required by `kokoro` and usable standalone as ultra-light TTS fallback |
| Node.js | Existing | MIT | Yes | **Not required** by LocalDesk core (only optional if future JS tooling or Playwright node driver needed) |

---

## 2. Evaluated Python Dependencies

### Core & UI

| Package | Evaluated Version (Dec 2026) | License | Maintenance / Status | Role & Decision |
|---------|------------------------------|---------|----------------------|-----------------|
| `PySide6` | 6.12.1 (`>=6.8,<7`) | LGPL-3.0 / GPL-2.0 / GPL-3.0 | Active (Qt for Python, Win x64/ARM64 wheels, Py >=3.10,<3.16) | **SELECTED** — Desktop GUI, preview, dialogs, system tray. *(Note LGPL dynamic linking requirements if distributing closed-source.)* |
| `pydantic` | `>=2.10,<3` | MIT | Active | **SELECTED** — Strict JSON schema validation for config, LLM plans, action DTOs, and IPC events |
| `httpx` | `>=0.28,<1` | BSD-3-Clause | Active | **SELECTED** — Async cancellable HTTP client (also used by `ollama`) for timeout/abort control on Ollama calls |
| `ollama` | Latest (`>=0.6`) | MIT | Active ([ollama/ollama-python](https://github.com/ollama/ollama-python)) | **OPTIONAL / WRAP** — Thin adapter behind `OllamaClient`; **disable** `ollama.com` cloud features by hard-allowing only `127.0.0.1` / `localhost` |
| `psutil` | `>=6,<8` | BSD-3-Clause | Active | **SELECTED** — Live RAM/CPU/process monitoring & watchdog budgets |
| `Pillow` | `>=10,<12` | HPND/MIT-CMU | Active | **SELECTED** — Image resize, thumbnail preview, PNG/JPEG encoding for VLM, privacy masking/blur |
| `numpy` | `>=1.26,<3` | BSD-3-Clause | Active | **SELECTED** — Frame buffers, pixel diffing, audio PCM arrays |

### Screen Observation & Windows Automation

| Package | Evaluated Version (Dec 2026) | License | Maintenance / Status | Role & Decision |
|---------|------------------------------|---------|----------------------|-----------------|
| `mss` | 10.2.0 (`>=10,<11`) | MIT | Active (Apr 2026, Py >=3.9, pure Python ctypes, thread-local) | **SELECTED** — Primary fast screen capture. **Import/DPI caveat:** import `mss` / set DPI awareness *before* `pyautogui`/`mouseinfo` |
| `rapidocr` | 3.10.1 (`>=3.0,<4`) | Apache-2.0 | **Active (Dec 2026)**, Py >=3.8,<4 | **SELECTED (OCR primary)** — Replaces deprecated `rapidocr-onnxruntime` (archived/unmaintained)! Uses ONNX Runtime on CPU |
| `rapidocr-onnxruntime` | 1.4.4 (last) | Apache-2.0 | **UNMAINTAINED** (Issue #579 confirms migration to `rapidocr`) | **REJECTED** — Do not install |
| `onnxruntime` | `>=1.19` | MIT | Active | **SELECTED** — CPU inference backend for `rapidocr` (and optional `silero-vad` ONNX). Evaluate `onnxruntime-directml` later for Radeon 660M only if CPU proves too slow |
| `pywin32` | 312 (`>=308`) | PSF | Active (Jun 2026, Win64 cp310–cp315) | **SELECTED (Windows extra)** — Win32 foreground window, process handles, `RegisterHotKey`, DPAPI optional secret helper |
| `comtypes` | 1.4.17 (`>=1.2.1`) | MIT | Active (Sep 2026, Py >=3.9) | **SELECTED (transitive)** — COM layer for UI Automation |
| `uiautomation` | 2.0.29 (`>=2.0`) | Apache-2.0 | Active (Aug 2025, Py <=3.12 classifiers) | **SELECTED (UIA read primary)** — Clean, fast accessibility tree traversal & element inspection |
| `pywinauto` | 0.6.9 (`>=0.6.9,<1.0`) | BSD-3-Clause | Low release cadence (`0.6.9` Jan 2025; `1.0.0b1` Oct 2026 beta) | **SELECTED (Windows control primary)** — Stick to stable `0.6.9` (avoid `1.0.0b1` until `injectlib` license & stability verified); Win32 + UIA control interaction |
| `PyAutoGUI` | 0.9.54 (May 2023) | BSD-3-Clause | Stable/minimal maintenance | **SELECTED (fallback input only)** — Low-level coordinate click/scroll/type fallback with `FAILSAFE=True`. Watch DPI side effects on import |
| `playwright` | 1.66.0 (`>=1.50`) | Apache-2.0 | Very Active (Dec 2026, Py >=3.10) | **OPTIONAL (Phase 7/extra `[browser]`)** — ~390 MB browser download if Chromium managed by Playwright; not installed in minimal prototype |
| Windows OCR (`winrt`) / Tesseract | Optional | Various | Variable Python wheel maintenance | **FALLBACK / EVALUATE** — RapidOCR is cross-platform, self-contained, and avoids external Tesseract MSI; WinRT OCR can be benchmarked in M9 |

### Voice (Optional Extra `[voice]`, Enabled in M5)

| Package | Evaluated Version (Dec 2026) | License | Maintenance / Status | Role & Decision |
|---------|------------------------------|---------|----------------------|-----------------|
| `sounddevice` | 0.5.6 (`>=0.5,<1`) | MIT | Active (Aug 2026, PyPI provenance verified) | **SELECTED** — Low-latency PortAudio mic capture & audio output |
| `soundfile` | `>=0.12` | BSD-3-Clause | Active | **SELECTED** — WAV read/write for Kokoro & test fixtures |
| `silero-vad` | Latest (Nov 2026) | MIT | Active (requires AVX/AVX2 CPU — supported by 7535U!) | **SELECTED (optional ONNX mode preferred)** — Avoid heavy PyTorch install if using raw ONNX model with `onnxruntime`! Note `silero-vad[audio]` pulls `torchaudio`+`torchcodec`+FFmpeg |
| `faster-whisper` | 1.2.1 (Oct 2025) | MIT | **STALLED maintenance** (last commit Nov 2025; PyAV 19 breaks `av.open`; Py 3.14 broken) | **SELECTED WITH PIN (`av>=11,<19` + Py 3.12)** — Strongest Python CPU int8 Whisper wrapper today (`CTranslate2` underneath is actively maintained at v4.8.2); track `whisper.cpp`/`pywhispercpp` as migration contingency |
| `kokoro` | 0.9.4 (`>=0.9.4`) | **Apache-2.0** (code + weights) | Active (Py **3.10–3.12**, uses `espeak-ng`, ~82M params, <1 GB CPU RAM) | **SELECTED (TTS primary)** — High naturalness, Apache-2.0 clean, leverages user's already-installed `espeak-ng`! *(Check torch CPU wheel size vs RAM/disk during M5 install.)* |
| `piper-tts` | 1.9.1 (Dec 2026) | **GPL-3.0** (`OHF-Voice/piper1-gpl`; package renamed `piper_tts`) | Active (old MIT `rhasspy/piper` archived Oct 2025!) | **OPTIONAL ALTERNATIVE** — Very fast ONNX CPU (~16M params, zero PyTorch!). **Caution:** engine is GPL-3.0 and **per-voice dataset licenses vary** (e.g., `lessac` is research-only!). Verify `MODEL_CARD` before bundling |
| `espeak-ng` CLI / `pyttsx3` (SAPI5) | System / MIT | GPL-3.0 (CLI subprocess) / MPL-2.0 | Stable | **SELECTED (zero-download fallback)** — Immediate voice output during M5 setup or low-RAM mode |

### Development, Testing & Packaging

| Package / Tool | Evaluated Version (Dec 2026) | License | Role |
|----------------|------------------------------|---------|------|
| `pytest` | 9.2.0 (`>=8,<10`) | MIT | Unit, integration, contract, and safety test suite |
| `pytest-qt` | `>=4.4` | MIT | Headless PySide6 widget/signal testing |
| `pytest-cov` | `>=5` | MIT | Coverage gates |
| `ruff` | Latest | MIT | Fast linter & formatter |
| `mypy` | Latest | MIT | Static type checking |
| `PyInstaller` | Latest (Sep 2026) | GPLv2 w/ bootloader exception (allows non-GPL apps) | **M10 packaging** — Bundle desktop app (one-dir recommended over one-file for faster launch & AV false-positive reduction) |
| **Inno Setup** | 7.1.1 / 6.7.4 (Oct 2026) | Free for non-commercial; commercial license requested since v6.5.0 (EUR 145 single user) | **M10 Windows installer** — Supports non-admin per-user `%LOCALAPPDATA%` install & clean uninstall. Confirm non-commercial vs commercial status (Doc 12) |

---

## 3. Recommended Local Ollama Models (AMD Ryzen 5 PRO 7535U / 16 GB RAM)

> **Never send an image to a text-only model.** `ModelRouter` inspects Ollama `/api/show` capabilities (`vision` vs text-only) at startup and blocks invalid routing.

| Profile | Model Tag | Download Size (est.) | Est. RAM (`num_ctx=4096`) | Capabilities | License / Notes | Recommended Role |
|---------|-----------|---------------------|---------------------------|--------------|-----------------|------------------|
| **A — Default Balanced Unified** | `qwen3-vl:2b` | ~1.9 GB | ~3.9 GB | Text + Vision | Apache-2.0 (Ollama >= 0.12.7) | **Default starting model** — leaves huge RAM headroom, fast CPU/iGPU turnaround |
| **B — Higher-Accuracy Unified** | `qwen3-vl:4b` | ~3.3 GB | ~5.3 GB | Text + Vision | Apache-2.0 (Ollama >= 0.12.7) | Upgrade if 2B struggles with complex planning or visual grounding; benchmark tok/s in M4/M9 |
| **C — Split Text / Vision** | `qwen3:4b` + `qwen2.5vl:3b` (or `gemma3:4b`) | ~2.5 GB + ~3.2 GB | ~4.5 GB *or* ~5.2 GB (swapped!) | Text-only + Vision | Qwen: Apache-2.0; Gemma: Gemma Terms | Better text planning; **never load both concurrently** — swap overhead ~5–15 s per switch |
| **D — Ultra-Light Vision** | `moondream` (1.8B) | ~1.7 GB | ~2.5–3.0 GB | Vision (weak planner) | Apache-2.0 | Emergency fallback for low-RAM states only; weak structured JSON planning |
| **Avoid on 16 GB CPU/iGPU** | `llama3.2-vision:11b`, `qwen2.5vl:7b`, `gemma3:12b` | 6–8+ GB | 8–12+ GB | Text + Vision | Various | Too slow/tight on 16 GB shared memory; risk paging Windows apps |

*Note:* Actual download sizes, quantization tags, and token speeds must be verified with `ollama show` and `ollama ps` on the target Windows 11 laptop.

---

## 4. Compatibility & Security Watchlist

1. **PyAV 19 breakage:** Pin `av>=11,<19` wherever `faster-whisper` is installed until upstream fixes `metadata_errors`.
2. **`rapidocr-onnxruntime` deprecation:** Use `rapidocr` (v3.x) exclusively.
3. **PyTorch bloat for Voice:** `kokoro` pulls PyTorch CPU wheels (~500 MB–1.5 GB disk). Keep Voice in optional extra `.[voice]` so the core prototype (M1–M4) stays lean! Benchmark `piper-tts` (ONNX, no PyTorch) if disk/RAM/startup proves too heavy — honoring GPL-3.0 & per-voice dataset license review.
4. **Ollama cloud opt-in trap:** Modern `ollama-python` supports `ollama.com` cloud offloading (`OLLAMA_API_KEY` / `:cloud` models). Our `OllamaClient` explicitly validates host is loopback (`127.0.0.1`, `::1`, or `localhost`) and rejects remote/cloud model tags unless a future explicit user setting enables Cloud Mode.
5. **High-DPI import order:** Always configure DPI awareness and import `mss` prior to importing `pyautogui`.
6. **Zero-copy repo safety:** All LocalDesk dependencies install inside `desktop_assistant/.venv` — never into the global Python or the repo root `requirements.txt`.
