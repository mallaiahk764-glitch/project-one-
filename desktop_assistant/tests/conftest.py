"""Shared fixtures for LocalDesk Assistant M1 tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from localdesk.core.config import AppConfig, AppSettings
from localdesk.core.contracts import AppMode
from localdesk.core.orchestrator import Orchestrator


@pytest.fixture()
def temp_config(tmp_path: Path) -> AppConfig:
    return AppConfig(
        app=AppSettings(platform_mode=AppMode.MOCK, monitoring_on_startup=False),
        data_dir=tmp_path / "localdesk_data",
    )


@pytest.fixture()
def orchestrator(temp_config: AppConfig) -> Orchestrator:
    orch = Orchestrator(temp_config)
    orch.start()
    yield orch
    orch.shutdown()
