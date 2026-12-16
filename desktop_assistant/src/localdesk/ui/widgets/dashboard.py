"""Dashboard panel displaying live local health cards and system status."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class _HealthCard(QFrame):
    def __init__(self, title: str) -> None:
        super().__init__()
        self.setObjectName("healthCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(4)
        self._title = QLabel(title.upper())
        self._title.setObjectName("cardTitle")
        self._value = QLabel("—")
        self._value.setObjectName("cardValue")
        self._detail = QLabel("")
        self._detail.setObjectName("cardDetail")
        self._detail.setWordWrap(True)
        layout.addWidget(self._title)
        layout.addWidget(self._value)
        layout.addWidget(self._detail)

    def update_card(self, value: str, detail: str, color: str | None = None) -> None:
        self._value.setText(value)
        self._detail.setText(detail)
        if color:
            self._value.setStyleSheet(f"color: {color}; font-size: 16px; font-weight: 700;")
        else:
            self._value.setStyleSheet("")


class DashboardPanel(QWidget):
    def __init__(self, on_refresh: Callable[[], None], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(14)

        top = QHBoxLayout()
        heading = QLabel("System & Safety Dashboard")
        heading.setStyleSheet("font-size: 18px; font-weight: 700;")
        top.addWidget(heading)
        top.addStretch(1)
        self.refresh_btn = QPushButton("Refresh Health")
        self.refresh_btn.clicked.connect(on_refresh)
        top.addWidget(self.refresh_btn)
        root.addLayout(top)

        grid = QGridLayout()
        grid.setSpacing(12)
        self.monitoring_card = _HealthCard("Screen Monitoring")
        self.ollama_card = _HealthCard("Local AI (Ollama)")
        self.model_card = _HealthCard("Active Model")
        self.ram_card = _HealthCard("System Memory")
        self.disk_card = _HealthCard("Disk Space")
        self.storage_card = _HealthCard("SQLite Storage")
        self.ocr_card = _HealthCard("Screen / OCR")
        self.audio_card = _HealthCard("Voice / Audio")
        self.platform_card = _HealthCard("Platform Adapter")

        cards = [
            self.monitoring_card,
            self.ollama_card,
            self.model_card,
            self.ram_card,
            self.disk_card,
            self.storage_card,
            self.ocr_card,
            self.audio_card,
            self.platform_card,
        ]
        for idx, card in enumerate(cards):
            grid.addWidget(card, idx // 3, idx % 3)
        root.addLayout(grid)

        self.warnings_label = QLabel("")
        self.warnings_label.setWordWrap(True)
        self.warnings_label.setStyleSheet("color: #fcd34d; font-size: 12px;")
        root.addWidget(self.warnings_label)
        root.addStretch(1)

    def apply_state(self, state: dict[str, Any]) -> None:
        label = str(state.get("status_label", "MONITORING OFF"))
        if label == "EMERGENCY STOP":
            color = "#f87171"
            detail = "All automation halted. Reset stop explicitly to resume."
        elif label == "MONITORING ON" or label == "RUNNING":
            color = "#6ee7b7"
            detail = "User-enabled. Disable anytime from header or tray."
        elif label == "PAUSED":
            color = "#fcd34d"
            detail = "Paused at safe state boundary."
        else:
            color = "#cbd5e1"
            detail = "No screen capture occurs while OFF."
        self.monitoring_card.update_card(label, detail, color)

    def apply_health(self, health: dict[str, Any]) -> None:
        ollama = health.get("ollama", {})
        o_ok = bool(ollama.get("ok", False))
        self.ollama_card.update_card(
            str(ollama.get("status", "unknown")).upper(),
            str(ollama.get("detail", "")),
            "#6ee7b7" if o_ok else "#fcd34d",
        )
        self.model_card.update_card(
            str(health.get("active_model", "—")),
            "Single-model policy · Loopback only · num_ctx=4096",
        )
        ram_pct = float(health.get("ram_percent_used", 0.0))
        ram_color = "#f87171" if ram_pct >= 85 else "#6ee7b7"
        self.ram_card.update_card(
            f"{ram_pct:.1f}% used",
            f"{health.get('ram_available_gb', 0)} GB free of {health.get('ram_total_gb', 0)} GB",
            ram_color,
        )
        disk_free = float(health.get("disk_free_gb", 0.0))
        self.disk_card.update_card(
            f"{disk_free:.1f} GB free",
            "Recommended >= 15 GB free for venv + local models",
            "#6ee7b7" if disk_free >= 15 else "#fcd34d",
        )
        storage = health.get("storage", {})
        self.storage_card.update_card(
            "READY" if storage.get("ok") else "ERROR",
            str(storage.get("detail", "")),
            "#6ee7b7" if storage.get("ok") else "#f87171",
        )
        ocr = health.get("ocr", {})
        self.ocr_card.update_card(
            str(ocr.get("status", "planned_m2")).upper(),
            str(ocr.get("detail", "")),
        )
        audio = health.get("audio", {})
        self.audio_card.update_card(
            str(audio.get("status", "planned_m5")).upper(),
            str(audio.get("detail", "")),
        )
        self.platform_card.update_card(
            str(health.get("platform_adapter", "mock")),
            f"Python {health.get('python_version', '')} · Non-admin mode",
        )
        warnings = health.get("warnings", [])
        if warnings:
            self.warnings_label.setText("Notices: " + " | ".join(str(w) for w in warnings))
        else:
            self.warnings_label.setText("All active M1 health checks are clear.")
