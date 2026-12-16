"""Settings dialog persisting validated non-secret settings into SQLite."""

from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from localdesk.core.config import AppConfig


class SettingsDialog(QDialog):
    def __init__(self, config: AppConfig, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("LocalDesk Settings")
        self.setMinimumWidth(440)
        self._result_updates: dict[str, Any] = {}

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.model_edit = QLineEdit(config.ollama.active_model)
        self.num_ctx_spin = QSpinBox()
        self.num_ctx_spin.setRange(512, 32768)
        self.num_ctx_spin.setSingleStep(512)
        self.num_ctx_spin.setValue(config.ollama.num_ctx)

        self.fps_spin = QDoubleSpinBox()
        self.fps_spin.setRange(0.2, 5.0)
        self.fps_spin.setSingleStep(0.2)
        self.fps_spin.setValue(config.app.preview_fps)

        self.hotkey_edit = QLineEdit(config.app.emergency_stop_hotkey)

        form.addRow("Active Ollama Model:", self.model_edit)
        form.addRow("Context Cap (num_ctx):", self.num_ctx_spin)
        form.addRow("Preview Refresh (FPS):", self.fps_spin)
        form.addRow("Emergency Stop Hotkey:", self.hotkey_edit)
        layout.addLayout(form)

        locked_info = QLabel(
            "Locked Security Defaults (read-only):\n"
            f"• Ollama URL: {config.ollama.base_url} (loopback only, cloud disabled)\n"
            "• Arbitrary Shell/PowerShell: BLOCK (v1.0)\n"
            "• Screenshot & Audio Retention: In-memory only (OFF)\n"
            "• Password Managers / Password Fields: Hard-masked & BLOCK"
        )
        locked_info.setStyleSheet(
            "color: #94a3b8; font-size: 11px; padding: 10px; "
            "background-color: #181f2c; border-radius: 6px;"
        )
        layout.addWidget(locked_info)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._on_save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _on_save(self) -> None:
        model = self.model_edit.text().strip()
        hotkey = self.hotkey_edit.text().strip()
        if not model or ":cloud" in model.lower():
            QMessageBox.warning(
                self,
                "Invalid Model",
                "Enter a local Ollama model tag (cloud tags are disabled in local-first mode).",
            )
            return
        if not hotkey:
            QMessageBox.warning(self, "Invalid Hotkey", "Emergency Stop hotkey cannot be empty.")
            return
        self._result_updates = {
            "active_model": model,
            "num_ctx": int(self.num_ctx_spin.value()),
            "preview_fps": float(self.fps_spin.value()),
            "emergency_stop_hotkey": hotkey,
        }
        self.accept()

    def updates(self) -> dict[str, Any]:
        return dict(self._result_updates)
