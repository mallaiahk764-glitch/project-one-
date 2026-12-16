"""Read-only system and local service health checks."""

from __future__ import annotations

import platform
import shutil
from pathlib import Path

import httpx
import psutil

from localdesk.core.config import AppConfig, is_loopback_url
from localdesk.core.contracts import HealthSnapshot, ServiceHealth


def probe_ollama(base_url: str, active_model: str, timeout: float = 2.0) -> ServiceHealth:
    """Check loopback Ollama server reachability and whether the active model is pulled."""
    if not is_loopback_url(base_url):
        return ServiceHealth(
            name="Ollama",
            ok=False,
            status="blocked",
            detail="Non-loopback URL rejected by local-first policy.",
        )
    tags_url = f"{base_url.rstrip('/')}/api/tags"
    try:
        with httpx.Client(timeout=timeout, trust_env=False) as client:
            resp = client.get(tags_url)
        if resp.status_code != 200:
            return ServiceHealth(
                name="Ollama",
                ok=False,
                status="error",
                detail=f"HTTP {resp.status_code} from {tags_url}",
            )
        data = resp.json()
        names = [str(m.get("name", "")) for m in data.get("models", []) if isinstance(m, dict)]
        matched = any(n == active_model or n.startswith(f"{active_model}:") for n in names)
        if matched:
            return ServiceHealth(
                name="Ollama",
                ok=True,
                status="ready",
                detail=f"Online — '{active_model}' present ({len(names)} local model(s)).",
            )
        return ServiceHealth(
            name="Ollama",
            ok=False,
            status="model_missing",
            detail=f"Online, but '{active_model}' not pulled. Run: ollama pull {active_model}",
        )
    except (httpx.RequestError, ValueError) as exc:
        return ServiceHealth(
            name="Ollama",
            ok=False,
            status="offline",
            detail=f"Not reachable at {base_url} ({type(exc).__name__}). Start Ollama app.",
        )


def collect_health(
    config: AppConfig,
    *,
    platform_adapter: str,
    storage_ok: bool,
    storage_detail: str = "",
    audio_available: bool = False,
    audio_detail: str = "Voice subsystem scheduled for M5",
) -> HealthSnapshot:
    """Assemble a full HealthSnapshot without modifying system state."""
    vm = psutil.virtual_memory()
    gb = 1024**3
    disk_target = Path(config.data_dir)
    if not disk_target.exists():
        disk_target = Path.home()
    disk = shutil.disk_usage(disk_target)

    ollama_health = probe_ollama(config.ollama.base_url, config.ollama.active_model)
    warnings: list[str] = []
    if vm.percent >= config.memory_budget.ram_warning_percent:
        warnings.append(f"High system RAM usage: {vm.percent:.1f}%")
    if disk.free / gb < 5.0:
        warnings.append(f"Low disk space: {disk.free / gb:.1f} GB free")
    if not ollama_health.ok:
        warnings.append(f"Ollama: {ollama_health.detail}")

    return HealthSnapshot(
        platform_adapter=platform_adapter,
        python_version=platform.python_version(),
        ram_total_gb=round(vm.total / gb, 2),
        ram_available_gb=round(vm.available / gb, 2),
        ram_percent_used=round(vm.percent, 1),
        disk_free_gb=round(disk.free / gb, 2),
        ollama=ollama_health,
        audio=ServiceHealth(
            name="Voice / Audio",
            ok=audio_available,
            status="ready" if audio_available else "planned_m5",
            detail=audio_detail,
        ),
        ocr=ServiceHealth(
            name="Screen / OCR",
            ok=False,
            status="planned_m2",
            detail="Live MSS + UIA + RapidOCR integration scheduled for M2.",
        ),
        storage=ServiceHealth(
            name="SQLite Storage",
            ok=storage_ok,
            status="ready" if storage_ok else "error",
            detail=storage_detail,
        ),
        active_model=config.ollama.active_model,
        warnings=warnings,
    )
