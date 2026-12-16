"""Local performance & safety benchmark script (Linux mock or real Windows 11)."""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any

import psutil

from localdesk.core.config import AppConfig, AppSettings
from localdesk.core.contracts import AppMode
from localdesk.core.orchestrator import Orchestrator
from localdesk.vision.diff import mean_pixel_delta


def run_benchmark(*, platform_mode: str = "mock", iterations: int = 10) -> dict[str, Any]:
    proc = psutil.Process(os.getpid())
    with tempfile.TemporaryDirectory() as td:
        cfg = AppConfig(
            app=AppSettings(platform_mode=AppMode(platform_mode), monitoring_on_startup=False),
            data_dir=Path(td),
        )
        t0 = time.perf_counter()
        orch = Orchestrator(cfg)
        health = orch.start()
        startup_ms = (time.perf_counter() - t0) * 1000.0
        idle_rss_mb = proc.memory_info().rss / (1024**2)

        orch.set_monitoring(True)
        capture_times: list[float] = []
        prev = None
        diff_times: list[float] = []
        for _ in range(iterations):
            tc = time.perf_counter()
            bundle = orch.observer.observe(run_ocr=False)
            capture_times.append((time.perf_counter() - tc) * 1000.0)
            if prev is not None:
                td0 = time.perf_counter()
                _ = mean_pixel_delta(prev, bundle.frame)
                diff_times.append((time.perf_counter() - td0) * 1000.0)
            prev = bundle.frame

        # Reference Notepad workflow timing
        te = time.perf_counter()
        report = orch.submit_command("Open Notepad and type Hello.")
        e2e_ms = (time.perf_counter() - te) * 1000.0

        # Emergency stop latency
        ts = time.perf_counter()
        orch.emergency_stop("benchmark")
        stop_latency_ms = (time.perf_counter() - ts) * 1000.0

        peak_rss_mb = proc.memory_info().rss / (1024**2)
        orch.shutdown()

    return {
        "platform_adapter": health.platform_adapter,
        "python_version": health.python_version,
        "system_ram_total_gb": health.ram_total_gb,
        "startup_ms": round(startup_ms, 2),
        "idle_rss_mb": round(idle_rss_mb, 2),
        "peak_rss_mb": round(peak_rss_mb, 2),
        "avg_capture_observe_ms": round(sum(capture_times) / max(1, len(capture_times)), 2),
        "avg_diff_ms": round(sum(diff_times) / max(1, len(diff_times)), 2),
        "notepad_e2e_status": report.status.value,
        "notepad_e2e_ms": round(e2e_ms, 2),
        "emergency_stop_latency_ms": round(stop_latency_ms, 3),
        "ollama_status": health.ollama.status,
    }


def main() -> int:
    mode = os.environ.get("LOCALDESK_BENCH_MODE", "mock")
    print(json.dumps(run_benchmark(platform_mode=mode), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
