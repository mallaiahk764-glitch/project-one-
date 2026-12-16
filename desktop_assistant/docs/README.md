# LocalDesk Assistant — Planning & Design Package

> **Status:** Phase 1 (Planning & Design) — **Draft v1.0 awaiting user review and Windows 11 environment report**  
> **Repository location:** `desktop_assistant/` (existing repository files `make_video.py`, `requirements.txt`, and `.github/workflows/make-video.yml` are preserved untouched)  
> **Date:** 2026-12-16

## Purpose

This directory contains the 12 mandatory planning documents required before implementation of **LocalDesk Assistant**, a local-first Windows 11 AI computer-control assistant designed to observe the screen transparently, understand UI state and user intent, plan and execute authorized multi-step tasks, verify outcomes, recover safely from errors, and keep the user in complete control at all times.

---

## Document Index

| # | Document | Covers |
|---|----------|--------|
| 01 | [01-requirements-specification.md](01-requirements-specification.md) | Functional & non-functional requirements, prototype criteria, user stories, out-of-scope boundaries, assumptions |
| 02 | [02-system-architecture.md](02-system-architecture.md) | Layered/hexagonal module architecture, hardware budget (Ryzen 5 PRO 7535U / 16 GB RAM), IPC/threading, diagram |
| 03 | [03-components-and-dependencies.md](03-components-and-dependencies.md) | Technology evaluation, verified late-2026 versions, licenses, maintenance status, Python 3.12 pinning, Ollama model matrix |
| 04 | [04-project-folder-structure.md](04-project-folder-structure.md) | Full repo & runtime data layout, isolation from existing n8n video renderer, config & schema layout |
| 05 | [05-data-flow-diagram.md](05-data-flow-diagram.md) | End-to-end data flows (capture→vision→LLM→policy→action→verify, voice pipeline, memory/storage, privacy scrubbing) |
| 06 | [06-task-execution-flow-diagram.md](06-task-execution-flow-diagram.md) | Autonomous task engine state machine, idempotency ledger, recovery loops, full "Open Notepad and type Hello" trace |
| 07 | [07-security-and-permission-design.md](07-security-and-permission-design.md) | Trust boundaries, AUTO/ASK/BLOCK policy matrix, approval nonces, emergency stop, prompt-injection defense, privacy & secrets |
| 08 | [08-development-roadmap.md](08-development-roadmap.md) | Phased delivery roadmap (Phases 1–11 mapped to Milestones M0–M10), prototype-first sequencing, dependencies |
| 09 | [09-milestone-acceptance-criteria.md](09-milestone-acceptance-criteria.md) | Objective, testable exit gates for every milestone M0–M10 and the Section 9 prototype checklist |
| 10 | [10-testing-strategy.md](10-testing-strategy.md) | Dual-environment test pyramid (headless Linux CI + Windows 11 target), mocks, safety suite, benchmarks, accuracy metrics |
| 11 | [11-installation-plan.md](11-installation-plan.md) | Step-by-step non-admin Windows 11 installation, venv isolation, Ollama setup, troubleshooting, read-only inspection script |
| 12 | [12-risks-limitations-and-questions.md](12-risks-limitations-and-questions.md) | Risk register, platform/hardware limitations, unverified target details, sensible defaults, and blocking decisions for the user |

---

## Environment Inspection Report (Honest Scope)

### 1. Coding Sandbox Inspected Directly (Linux — NOT the target PC)

| Property | Observed Value |
|----------|---------------|
| OS / Kernel | `Linux e2b.local 6.1.158+ x86_64` |
| CPU | Intel Xeon @ 2.60 GHz (2 vCPU) |
| Memory / Disk | 3.8 GiB RAM (3.6 GiB available), 20 GiB free on `/` |
| Repository branch | `arena/ebb3ed40-project-one` (clean, branched from `aecfdd3`) |
| Existing repo files | `make_video.py` (286 lines — n8n YouTube Short video renderer), `requirements.txt` (`Pillow>=10`, `edge-tts>=6.1`, `gTTS>=2.5`), `.github/workflows/make-video.yml` |
| Installed runtimes | `python3` **3.11.2**, `node` **v22.22.3**, `npm`, `pip` **23.0.1**, `git`, `gh` |
| Python packages present | `pip`, `setuptools`, `wheel` only |
| Missing in sandbox | `ollama`, `ffmpeg`, `espeak-ng`, `tesseract`, `pytest`, Windows Win32/UIA APIs, GPU, audio input/output devices |
| Network restrictions | Sandbox outbound limited to GitHub, npm, and PyPI (cannot download Ollama models) |

**Implication:** Windows desktop capture, UI Automation, real mouse/keyboard input, microphone recording, eSpeak NG/Kokoro audio playback, Ollama GPU/CPU inference speed, and Notepad verification **cannot** be run or claimed as verified inside this Linux sandbox. They must be verified on the target Windows 11 laptop. Platform-agnostic core logic, schemas, security policy, task engine, SQLite storage, and headless Qt UI logic *can* be built and tested in this sandbox via strict OS adapter interfaces and fakes.

### 2. Target Environment (Reported by User — Pending On-Device Inspection)

| Property | Reported / Verified Reference Spec | Still Needs Live Verification |
|----------|-----------------------------------|-------------------------------|
| OS | Windows 11 | Exact build/edition (Home vs Pro), Windows 11 Notepad version, display scaling (100/125/150%), monitor count/resolution, UAC setting |
| CPU | AMD Ryzen 5 PRO 7535U (Zen 3+, 6 cores / 12 threads, 2.9–4.55 GHz, AVX2, 15–30 W TDP) | Power profile (plugged in vs battery), thermal throttling under sustained LLM load |
| iGPU | AMD Radeon 660M (6 CUs, up to ~2 GB shared memory, DirectX 12 / OpenCL 2.2) | Driver version, dedicated UMA buffer size, whether Ollama uses CPU or Vulkan/ROCm |
| RAM | ~16 GB | Total usable RAM, DDR5-4800 vs LPDDR5-6400 speed, idle usage before assistant starts |
| Storage | Unknown | Free NVMe/SSD space (need >= 15–20 GB free for venv + models + logs/screenshots) |
| Existing software | Python, Node.js, Ollama, FFmpeg, eSpeak NG | Exact versions, `PATH` locations, already-pulled Ollama models (`ollama list`), microphone/speaker devices, installed browsers |

A read-only diagnostic command/script to collect the missing Windows 11 facts safely (without modifying any system settings) is provided in [11-installation-plan.md](11-installation-plan.md#1-pre-install-read-only-windows-11-inspection).

---

## Key Decisions Needed Before Coding Starts

See [12-risks-limitations-and-questions.md](12-risks-limitations-and-questions.md#4-open-questions-requiring-user-decision) for full context. In short:
1. **Repository placement:** Keep `desktop_assistant/` inside `project-one-` alongside the n8n video renderer, or create a separate repository?
2. **Default local model profile:** Unified small VLM (`qwen3-vl:2b` or `qwen3-vl:4b`) vs split text + vision (`qwen2.5:3b`/`qwen3:4b` + `qwen2.5vl:3b`, swapped on demand)?
3. **Browser automation scope:** Start with native desktop/UI control only (opening default browser via URL + UIA/vision), or include optional Playwright browser control early?
4. **Screenshot retention & privacy defaults:** In-memory only after task verification (default recommended) vs opt-in encrypted/local disk history with auto-purge?
5. **Voice activation mode:** Push-to-talk hotkey + GUI button (default recommended for privacy/CPU) vs always-on wake word?
6. **Future distribution / licensing:** Personal non-commercial use (allows Inno Setup free tier + GPL-3.0 `piper-tts` if desired), or potential commercial distribution (favor Apache-2.0 `kokoro` + MIT/BSD stack)?
