"""Unit tests for Ollama loopback probing and system health collection."""

from __future__ import annotations

import httpx

from localdesk.core.config import AppConfig
from localdesk.core.health import collect_health, probe_ollama


def test_probe_ollama_rejects_non_loopback() -> None:
    res = probe_ollama("https://ollama.com", "qwen3-vl:2b")
    assert res.ok is False
    assert res.status == "blocked"


def test_probe_ollama_handles_offline_gracefully(monkeypatch: object) -> None:
    def fail_get(self: object, url: str) -> httpx.Response:
        raise httpx.ConnectError("Connection refused")

    monkeypatch.setattr(httpx.Client, "get", fail_get)  # type: ignore[attr-defined]
    res = probe_ollama("http://127.0.0.1:11434", "qwen3-vl:2b")
    assert res.ok is False
    assert res.status == "offline"


def test_probe_ollama_detects_present_and_missing_model(monkeypatch: object) -> None:
    def ok_get(self: object, url: str) -> httpx.Response:
        return httpx.Response(200, json={"models": [{"name": "qwen3-vl:2b"}]})

    monkeypatch.setattr(httpx.Client, "get", ok_get)  # type: ignore[attr-defined]
    present = probe_ollama("http://127.0.0.1:11434", "qwen3-vl:2b")
    assert present.ok is True
    assert present.status == "ready"

    missing = probe_ollama("http://127.0.0.1:11434", "qwen3-vl:4b")
    assert missing.ok is False
    assert missing.status == "model_missing"


def test_collect_health_returns_valid_snapshot(temp_config: AppConfig, monkeypatch: object) -> None:
    def fail_get(self: object, url: str) -> httpx.Response:
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(httpx.Client, "get", fail_get)  # type: ignore[attr-defined]
    snap = collect_health(
        temp_config,
        platform_adapter="mock",
        storage_ok=True,
        storage_detail="ok",
    )
    assert snap.ram_total_gb > 0
    assert snap.disk_free_gb > 0
    assert snap.storage.ok is True
    assert snap.active_model == "qwen3-vl:2b"
