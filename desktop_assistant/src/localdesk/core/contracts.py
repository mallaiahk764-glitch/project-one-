"""Shared Pydantic contracts & enums used across all LocalDesk modules."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


class PermissionTier(StrEnum):
    AUTO = "AUTO"
    ASK = "ASK"
    BLOCK = "BLOCK"


class TaskStatus(StrEnum):
    PENDING = "PENDING"
    UNDERSTANDING = "UNDERSTANDING"
    OBSERVING = "OBSERVING"
    PLANNING = "PLANNING"
    AUTHORIZING = "AUTHORIZING"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    EXECUTING = "EXECUTING"
    VERIFYING = "VERIFYING"
    RECOVERING = "RECOVERING"
    PAUSED = "PAUSED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    STOPPED_BY_USER = "STOPPED_BY_USER"


class AppMode(StrEnum):
    AUTO = "auto"
    WINDOWS = "windows"
    MOCK = "mock"


class Rect(BaseModel):
    model_config = ConfigDict(frozen=True)

    left: int
    top: int
    width: int = Field(ge=0)
    height: int = Field(ge=0)

    @property
    def right(self) -> int:
        return self.left + self.width

    @property
    def bottom(self) -> int:
        return self.top + self.height


class WindowInfo(BaseModel):
    model_config = ConfigDict(frozen=True)

    hwnd: int
    title: str
    process_name: str
    pid: int
    bounds: Rect
    dpi_scale: float = Field(default=1.0, gt=0)
    is_foreground: bool = False
    is_elevated: bool | None = None


class UIElement(BaseModel):
    model_config = ConfigDict(frozen=True)

    element_id: str
    control_type: str
    name: str = ""
    automation_id: str = ""
    value: str = ""
    bounds: Rect
    is_enabled: bool = True
    is_password: bool = False


class OCRLine(BaseModel):
    model_config = ConfigDict(frozen=True)

    text: str
    bounds: Rect
    confidence: float = Field(ge=0.0, le=1.0)


class Observation(BaseModel):
    model_config = ConfigDict(frozen=True)

    observation_id: str = Field(default_factory=lambda: uuid4().hex)
    captured_at_utc: datetime = Field(default_factory=lambda: datetime.now(UTC))
    active_window: WindowInfo | None = None
    ui_elements: list[UIElement] = Field(default_factory=list)
    ocr_lines: list[OCRLine] = Field(default_factory=list)
    frame_hash: str | None = None
    redacted: bool = False
    redaction_reason: str | None = None
    source: str = "mock"


class ProposedAction(BaseModel):
    model_config = ConfigDict(frozen=True)

    action_type: str
    target: str = ""
    params: dict[str, Any] = Field(default_factory=dict)
    rationale: str = ""
    expected_verification: str = ""


class AuthToken(BaseModel):
    model_config = ConfigDict(frozen=True)

    approval_id: str
    nonce: str
    action_hash: str
    tier: PermissionTier
    issued_at_utc: datetime
    expires_at_utc: datetime


class StepResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    step_index: int
    action_type: str
    success: bool
    verified: bool
    evidence: str = ""
    error: str | None = None
    timestamp_utc: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ServiceHealth(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    ok: bool
    status: str
    detail: str = ""


class HealthSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)

    checked_at_utc: datetime = Field(default_factory=lambda: datetime.now(UTC))
    platform_adapter: str
    python_version: str
    ram_total_gb: float
    ram_available_gb: float
    ram_percent_used: float
    disk_free_gb: float
    ollama: ServiceHealth
    audio: ServiceHealth
    ocr: ServiceHealth
    storage: ServiceHealth
    active_model: str
    warnings: list[str] = Field(default_factory=list)


class AppStateSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)

    monitoring_enabled: bool
    paused: bool
    emergency_stop: bool
    busy: bool
    active_task_id: str | None = None
    status_label: str
