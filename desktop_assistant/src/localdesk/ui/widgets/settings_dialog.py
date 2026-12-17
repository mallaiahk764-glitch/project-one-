"""Settings dialog persisting validated non-secret settings (+ session-only optional cloud key)."""

from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import (
    QCheckBox,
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
from localdesk.intelligence.cloud_provider import validate_cloud_base_url


class SettingsDialog(QDialog):
    def __init__(
        self,
        config: AppConfig,
        *,
        cloud_has_key: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("LocalDesk Settings")
        self.setMinimumWidth(480)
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

        form.addRow("Active Local Ollama Model:", self.model_edit)
        form.addRow("Context Cap (num_ctx):", self.num_ctx_spin)
        form.addRow("Preview Refresh (FPS):", self.fps_spin)
        form.addRow("Emergency Stop Hotkey:", self.hotkey_edit)
        layout.addLayout(form)

        # Background operation & always-visible floating icon
        bg_hdr = QLabel("Background Mode & Floating On-Screen Icon")
        bg_hdr.setStyleSheet("font-weight: 700; margin-top: 8px;")
        layout.addWidget(bg_hdr)

        self.start_bg_chk = QCheckBox(
            "Start in background with floating on-screen icon (keep screen clear)"
        )
        self.start_bg_chk.setChecked(config.app.start_in_background)
        layout.addWidget(self.start_bg_chk)

        self.hide_close_chk = QCheckBox(
            "Hide dashboard to floating icon when clicking close (use Quit to exit)"
        )
        self.hide_close_chk.setChecked(config.app.hide_to_icon_on_close)
        layout.addWidget(self.hide_close_chk)

        # Optional BYO Cloud Brain section (OFF by default; API key stays in RAM only!)
        cloud_hdr = QLabel("Optional Cloud Brain (Skydive-style speed — OFF by default)")
        cloud_hdr.setStyleSheet("font-weight: 700; margin-top: 8px;")
        layout.addWidget(cloud_hdr)

        self.cloud_enabled_chk = QCheckBox(
            "Enable optional cloud brain (redacted frames/text sent over HTTPS when active)"
        )
        self.cloud_enabled_chk.setChecked(config.cloud.enabled)
        layout.addWidget(self.cloud_enabled_chk)

        cloud_form = QFormLayout()
        self.cloud_url_edit = QLineEdit(config.cloud.base_url)
        self.cloud_model_edit = QLineEdit(config.cloud.model)
        self.cloud_key_edit = QLineEdit()
        self.cloud_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.cloud_key_edit.setPlaceholderText(
            "Key loaded (leave blank to keep)"
            if cloud_has_key
            else "Paste key for this session (or set OPENAI_API_KEY env var)"
        )
        cloud_form.addRow("Cloud Base URL (HTTPS):", self.cloud_url_edit)
        cloud_form.addRow("Cloud Model:", self.cloud_model_edit)
        cloud_form.addRow("Session API Key (RAM only):", self.cloud_key_edit)
        layout.addLayout(cloud_form)

        locked_info = QLabel(
            "Locked Security Defaults (read-only):\n"
            f"• Local Ollama URL: {config.ollama.base_url} (loopback only)\n"
            "• Cloud API Keys: Never saved to disk, TOML, SQLite, or logs\n"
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
                "Enter a local Ollama model tag (cloud tags are disabled on local Ollama).",
            )
            return
        if not hotkey:
            QMessageBox.warning(self, "Invalid Hotkey", "Emergency Stop hotkey cannot be empty.")
            return
        cloud_url = self.cloud_url_edit.text().strip()
        cloud_model = self.cloud_model_edit.text().strip()
        try:
            validated_cloud_url = validate_cloud_base_url(cloud_url)
        except ValueError as exc:
            QMessageBox.warning(self, "Invalid Cloud URL", str(exc))
            return

        self._result_updates = {
            "active_model": model,
            "num_ctx": int(self.num_ctx_spin.value()),
            "preview_fps": float(self.fps_spin.value()),
            "emergency_stop_hotkey": hotkey,
            "start_in_background": bool(self.start_bg_chk.isChecked()),
            "hide_to_icon_on_close": bool(self.hide_close_chk.isChecked()),
            "cloud_enabled": bool(self.cloud_enabled_chk.isChecked()),
            "cloud_base_url": validated_cloud_url,
            "cloud_model": cloud_model or "gpt-4o-mini",
        }
        key_text = self.cloud_key_edit.text().strip()
        if key_text:
            self._result_updates["cloud_session_api_key"] = key_text
        self.accept()

    def updates(self) -> dict[str, Any]:
        return dict(self._result_updates)
