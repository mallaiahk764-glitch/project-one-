"""Unit tests for TOML config loading & local-first safety validators."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from localdesk.core.config import OllamaSettings, is_loopback_url, load_config


def test_default_config_loads_safe_defaults(tmp_path: Path) -> None:
    cfg = load_config(data_dir=tmp_path)
    assert cfg.app.monitoring_on_startup is False
    assert cfg.ollama.base_url == "http://127.0.0.1:11434"
    assert cfg.ollama.active_model == "qwen3-vl:2b"
    assert cfg.ollama.num_ctx == 4096
    assert cfg.ollama.allow_cloud_models is False
    assert cfg.privacy.save_screenshots is False
    assert cfg.privacy.save_audio is False
    assert cfg.voice.mode == "push_to_talk"
    assert cfg.voice.language == "en"


def test_user_override_merges_cleanly(tmp_path: Path) -> None:
    override = tmp_path / "config.toml"
    override.write_text("[app]\npreview_fps = 2.0\n[ollama]\nnum_ctx = 2048\n", encoding="utf-8")
    cfg = load_config(data_dir=tmp_path)
    assert cfg.app.preview_fps == 2.0
    assert cfg.ollama.num_ctx == 2048
    assert cfg.ollama.active_model == "qwen3-vl:2b"


@pytest.mark.parametrize(
    "url,expected",
    [
        ("http://127.0.0.1:11434", True),
        ("http://localhost:11434", True),
        ("http://[::1]:11434", True),
        ("https://ollama.com", False),
        ("http://192.168.1.50:11434", False),
        ("http://0.0.0.0:11434", False),
    ],
)
def test_is_loopback_url(url: str, expected: bool) -> None:
    assert is_loopback_url(url) is expected


def test_non_loopback_ollama_url_rejected() -> None:
    with pytest.raises(ValidationError):
        OllamaSettings(base_url="https://ollama.com")


def test_cloud_model_tag_rejected() -> None:
    with pytest.raises(ValidationError):
        OllamaSettings(active_model="gpt-oss:120b-cloud")
    with pytest.raises(ValidationError):
        OllamaSettings(vision_model="my-model-cloud")


def test_unknown_config_key_rejected(tmp_path: Path) -> None:
    override = tmp_path / "config.toml"
    override.write_text("[app]\nstealth_mode = true\n", encoding="utf-8")
    with pytest.raises(ValidationError):
        load_config(data_dir=tmp_path)
