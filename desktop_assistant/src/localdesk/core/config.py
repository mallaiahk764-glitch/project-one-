"""TOML configuration loader & Pydantic validation enforcing local-first safety defaults."""

from __future__ import annotations

import os
import sys
import tomllib
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator

from localdesk.core.contracts import AppMode

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def resolve_project_root() -> Path:
    """Locate desktop_assistant/ root directory relative to this source file."""
    return Path(__file__).resolve().parents[3]


def resolve_user_data_dir(app_dir_name: str = "LocalDeskAssistant") -> Path:
    """Return a non-admin user-writable runtime data directory outside the Git repo."""
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / app_dir_name
    xdg = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(xdg) / app_dir_name


def is_loopback_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme in {"http", "https"} and (parsed.hostname or "").lower() in LOOPBACK_HOSTS


class AppSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = "LocalDesk Assistant"
    platform_mode: AppMode = AppMode.AUTO
    monitoring_on_startup: bool = False
    start_in_background: bool = True
    hide_to_icon_on_close: bool = True
    preview_fps: float = Field(default=1.0, ge=0.2, le=5.0)
    emergency_stop_hotkey: str = "Ctrl+Alt+Shift+Esc"
    log_level: str = "INFO"


class OllamaSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base_url: str = "http://127.0.0.1:11434"
    active_model: str = "qwen3-vl:2b"
    vision_model: str = "qwen3-vl:2b"
    num_ctx: int = Field(default=4096, ge=512, le=32768)
    keep_alive: str = "5m"
    max_loaded_models: int = Field(default=1, ge=1, le=2)
    timeout_seconds: float = Field(default=180.0, gt=0, le=600.0)
    allow_cloud_models: bool = False

    @field_validator("base_url")
    @classmethod
    def _validate_loopback(cls, value: str) -> str:
        if not is_loopback_url(value):
            msg = f"Ollama base_url must be loopback-only (127.0.0.1/localhost/::1), got: {value}"
            raise ValueError(msg)
        return value.rstrip("/")

    @field_validator("active_model", "vision_model")
    @classmethod
    def _reject_cloud_tag(cls, value: str) -> str:
        if ":cloud" in value.lower() or value.lower().endswith("-cloud"):
            msg = f"Cloud model tags are disabled in local-first mode: {value}"
            raise ValueError(msg)
        return value.strip()


class MemoryBudgetSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ram_warning_percent: float = Field(default=85.0, ge=50.0, le=98.0)
    ram_critical_percent: float = Field(default=92.0, ge=60.0, le=99.0)
    max_task_steps: int = Field(default=25, ge=1, le=100)


class PrivacySettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    save_screenshots: bool = False
    save_audio: bool = False
    retention_days: int = Field(default=7, ge=1, le=90)
    mask_password_fields: bool = True
    redact_logs: bool = True


class VoiceSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    mode: str = "push_to_talk"
    language: str = "en"
    stt_model: str = "base.en"
    tts_engine: str = "kokoro"
    espeak_path: str = ""


class CloudSettings(BaseModel):
    """Optional BYO OpenAI-compatible cloud brain (OFF by default; NO API keys stored here)."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    base_url: str = "https://api.openai.com/v1"
    model: str = "gpt-4o-mini"
    timeout_seconds: float = Field(default=45.0, gt=0, le=300.0)


class AppConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    app: AppSettings = Field(default_factory=AppSettings)
    ollama: OllamaSettings = Field(default_factory=OllamaSettings)
    cloud: CloudSettings = Field(default_factory=CloudSettings)
    memory_budget: MemoryBudgetSettings = Field(default_factory=MemoryBudgetSettings)
    privacy: PrivacySettings = Field(default_factory=PrivacySettings)
    voice: VoiceSettings = Field(default_factory=VoiceSettings)
    data_dir: Path = Field(default_factory=resolve_user_data_dir)


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, val in override.items():
        if isinstance(val, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], val)
        else:
            merged[key] = val
    return merged


def load_config(
    *,
    default_path: Path | None = None,
    user_override_path: Path | None = None,
    data_dir: Path | None = None,
) -> AppConfig:
    """Load default_config.toml, merge optional user config.toml, validate with Pydantic."""
    resolved_data_dir = data_dir or resolve_user_data_dir()
    cfg_default = default_path or (resolve_project_root() / "config" / "default_config.toml")
    cfg_user = user_override_path or (resolved_data_dir / "config.toml")

    raw: dict[str, Any] = {}
    if cfg_default.exists():
        raw = tomllib.loads(cfg_default.read_text(encoding="utf-8"))
    if cfg_user.exists():
        override = tomllib.loads(cfg_user.read_text(encoding="utf-8"))
        raw = _deep_merge(raw, override)

    raw["data_dir"] = resolved_data_dir
    return AppConfig.model_validate(raw)


def ensure_data_dirs(data_dir: Path) -> dict[str, Path]:
    """Create non-admin runtime subdirectories (outside Git repo)."""
    dirs = {
        "root": data_dir,
        "data": data_dir / "data",
        "logs": data_dir / "logs",
        "cache": data_dir / "cache",
        "tmp": data_dir / "tmp",
    }
    for path in dirs.values():
        path.mkdir(parents=True, exist_ok=True)
    return dirs
