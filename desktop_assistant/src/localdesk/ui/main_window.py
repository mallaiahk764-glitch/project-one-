"""Main PySide6 window wiring Dashboard, Live Preview, Chat, Tasks, Approvals & Audit."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QCloseEvent, QKeyEvent
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from localdesk.core.orchestrator import Orchestrator
from localdesk.security.approvals import ApprovalRequest
from localdesk.ui.bridge import EventBridge
from localdesk.ui.tray import TrayController
from localdesk.ui.widgets.approval_dialog import ApprovalDialog
from localdesk.ui.widgets.chat_panel import ChatPanel
from localdesk.ui.widgets.dashboard import DashboardPanel
from localdesk.ui.widgets.floating_icon import FloatingIcon
from localdesk.ui.widgets.history_panel import HistoryPanel
from localdesk.ui.widgets.overlay import ScreenWatchBorder, TargetHighlightOverlay
from localdesk.ui.widgets.screen_preview import ScreenPreviewPanel
from localdesk.ui.widgets.settings_dialog import SettingsDialog
from localdesk.ui.widgets.skydive_bar import SkydiveBar
from localdesk.ui.widgets.task_panel import TaskProgressPanel

_WORKING_STATUSES = frozenset(
    {
        "PENDING",
        "UNDERSTANDING",
        "OBSERVING",
        "PLANNING",
        "AUTHORIZING",
        "AWAITING_APPROVAL",
        "EXECUTING",
        "VERIFYING",
        "RECOVERING",
    }
)

THEME_PATH = Path(__file__).resolve().parent / "resources" / "theme.qss"


def load_stylesheet() -> str:
    if THEME_PATH.exists():
        return THEME_PATH.read_text(encoding="utf-8")
    return ""


class _ApprovalBroker(QObject):
    """Safely marshals worker-thread ASK requests to a modal dialog on the Qt GUI thread."""

    requested = Signal(object, object)

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self._parent = parent
        self.requested.connect(self._show_modal)

    def ask_blocking(self, req: ApprovalRequest) -> bool:
        done = threading.Event()
        holder: dict[str, bool] = {"approved": False}
        self.requested.emit(req, (done, holder))
        done.wait(timeout=65.0)
        return holder["approved"]

    def _show_modal(self, req: ApprovalRequest, sync_pair: object) -> None:
        from typing import cast

        done, holder = cast(tuple[threading.Event, dict[str, bool]], sync_pair)
        dlg = ApprovalDialog(req, parent=self._parent)
        holder["approved"] = dlg.exec() == ApprovalDialog.DialogCode.Accepted and dlg.approved
        done.set()


class MainWindow(QMainWindow):
    def __init__(self, orchestrator: Orchestrator) -> None:
        super().__init__()
        self.orchestrator = orchestrator
        self.setWindowTitle(orchestrator.config.app.name)
        self.resize(1160, 760)

        self.bridge = EventBridge(orchestrator.event_bus, self)
        self.bridge.state_changed.connect(self._apply_state)
        self.bridge.health_updated.connect(self._apply_health)
        self.bridge.monitoring_changed.connect(self._on_monitoring_changed)
        self.bridge.chat_reply.connect(self._on_chat_reply)
        self.bridge.chat_stream_chunk.connect(self._on_chat_stream_chunk)
        self.bridge.task_step.connect(self._on_task_step)
        self.bridge.task_status.connect(self._on_task_status)
        self.bridge.voice_status.connect(self.chat_panel_voice_status)
        self._overlay = TargetHighlightOverlay()
        self._watch_border = ScreenWatchBorder()
        self._quitting = False
        self.bridge.highlight_rect.connect(self._overlay.flash_rect)
        self.skydive_bar = SkydiveBar(
            on_submit_command=self._submit_command_async,
            on_toggle_voice=self._toggle_voice_async,
            on_stop=lambda: self.orchestrator.emergency_stop("capsule_stop"),
            on_open_dashboard=self._show_dashboard,
            on_double_esc=self.orchestrator.handle_esc_press,
        )
        self.floating_icon = FloatingIcon(
            on_toggle_capsule=self._toggle_capsule,
            on_toggle_voice=self._toggle_voice_async,
            on_toggle_monitoring=self._toggle_monitoring,
            on_pause_or_resume=self._toggle_pause_resume,
            on_stop=lambda: self.orchestrator.emergency_stop("floating_icon_stop"),
            on_open_dashboard=self._show_dashboard,
            on_quit=self.quit_app,
            on_double_esc=self.orchestrator.handle_esc_press,
        )
        lbl, is_cloud = self.orchestrator.brain_mode_label()
        self.skydive_bar.set_brain_mode(lbl, is_cloud=is_cloud)

        self._approval_broker = _ApprovalBroker(self)
        self.orchestrator.set_approval_callback(self._approval_broker.ask_blocking)

        # Throttled live-preview timer (strictly stopped when monitoring is OFF!)
        self._preview_timer = QTimer(self)
        self._preview_timer.timeout.connect(self._refresh_preview_frame)

        central = QWidget()
        central.setObjectName("rootWidget")
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Persistent Header Safety Bar
        header = QFrame()
        header.setObjectName("headerBar")
        hbar = QHBoxLayout(header)
        hbar.setContentsMargins(16, 10, 16, 10)
        hbar.setSpacing(10)

        brand = QLabel(orchestrator.config.app.name)
        brand.setStyleSheet("font-size: 16px; font-weight: 800; color: #f8fafc;")
        hbar.addWidget(brand)

        self.status_badge = QLabel("MONITORING OFF")
        self.status_badge.setObjectName("badgeOff")
        hbar.addWidget(self.status_badge)
        hbar.addStretch(1)

        self.monitoring_btn = QPushButton("Enable Monitoring")
        self.monitoring_btn.setObjectName("primaryBtn")
        self.monitoring_btn.clicked.connect(self._toggle_monitoring)
        hbar.addWidget(self.monitoring_btn)

        self.pause_btn = QPushButton("Pause")
        self.pause_btn.clicked.connect(self._on_pause)
        hbar.addWidget(self.pause_btn)

        self.resume_btn = QPushButton("Resume")
        self.resume_btn.clicked.connect(self._on_resume)
        hbar.addWidget(self.resume_btn)

        self.reset_stop_btn = QPushButton("Reset Stop")
        self.reset_stop_btn.clicked.connect(self._on_reset_stop)
        self.reset_stop_btn.setVisible(False)
        hbar.addWidget(self.reset_stop_btn)

        self.settings_btn = QPushButton("Settings")
        self.settings_btn.clicked.connect(self._open_settings)
        hbar.addWidget(self.settings_btn)

        self.capsule_btn = QPushButton("Capsule")
        self.capsule_btn.setToolTip("Show Skydive-style floating top-center bar")
        self.capsule_btn.clicked.connect(self._toggle_capsule)
        hbar.addWidget(self.capsule_btn)

        self.background_btn = QPushButton("Background")
        self.background_btn.setToolTip("Hide dashboard and keep floating icon on screen")
        self.background_btn.clicked.connect(self.enter_background_mode)
        hbar.addWidget(self.background_btn)

        self.stop_btn = QPushButton("EMERGENCY STOP")
        self.stop_btn.setObjectName("stopBtn")
        hk = orchestrator.config.app.emergency_stop_hotkey
        self.stop_btn.setToolTip(f"Immediately halt all actions (hotkey: {hk})")
        self.stop_btn.clicked.connect(lambda: self.orchestrator.emergency_stop("gui_button"))
        hbar.addWidget(self.stop_btn)
        root.addWidget(header)

        # Workspace Tabs
        tabs_wrap = QWidget()
        tw_layout = QVBoxLayout(tabs_wrap)
        tw_layout.setContentsMargins(14, 14, 14, 14)

        self.tabs = QTabWidget()
        self.dashboard = DashboardPanel(on_refresh=self._refresh_health)
        self.preview = ScreenPreviewPanel()
        self.chat_panel = ChatPanel(
            on_submit_command=self._submit_command_async,
            on_stop_tts=self.orchestrator.voice.stop_speaking,
            on_toggle_voice=self._toggle_voice_async,
            on_toggle_speak_replies=self.orchestrator.set_speak_replies,
        )
        self.tasks_panel = TaskProgressPanel(
            on_resume_interrupted=self._resume_interrupted_async,
            on_discard_interrupted=self._discard_interrupted,
        )
        self.history = HistoryPanel(
            on_refresh=self.orchestrator.recent_audit_events,
            on_verify_chain=self.orchestrator.verify_audit_chain,
            on_export_jsonl=self.orchestrator.export_audit_jsonl,
            on_purge=self.orchestrator.purge_history_and_cache,
        )

        self.tabs.addTab(self.dashboard, "Dashboard")
        self.tabs.addTab(self.preview, "Screen Preview")
        self.tabs.addTab(self.chat_panel, "Chat & Voice")
        self.tabs.addTab(self.tasks_panel, "Task Progress")
        self.tabs.addTab(self.history, "History & Audit")
        tw_layout.addWidget(self.tabs)
        root.addWidget(tabs_wrap, stretch=1)

        self.tray = TrayController(
            self,
            on_show=self._show_dashboard,
            on_toggle_monitoring=self._toggle_monitoring,
            on_emergency_stop=lambda: self.orchestrator.emergency_stop("tray_menu"),
            on_quit=self.quit_app,
            on_background_mode=self.enter_background_mode,
        )

        # Seed UI from live backend state + surface interrupted tasks safely (no auto-resume!)
        self._apply_state(self.orchestrator.state.snapshot().model_dump())
        if self.orchestrator.last_health is not None:
            self._apply_health(self.orchestrator.last_health.model_dump())
        self.tasks_panel.show_interrupted(self.orchestrator.find_interrupted_tasks())
        self.history.reload()

    def _toggle_monitoring(self) -> None:
        self.orchestrator.set_monitoring(not self.orchestrator.state.monitoring_enabled)
        self.history.reload()

    def _toggle_pause_resume(self) -> None:
        if self.orchestrator.state.paused:
            self._on_resume()
        elif self.orchestrator.state.monitoring_enabled:
            self._on_pause()

    def show_startup(self, *, background: bool) -> None:
        """Show either background floating-icon mode or dashboard + floating icon."""
        self.floating_icon.ensure_visible_on_screen()
        if background:
            self.hide()
        else:
            self._show_dashboard()

    def enter_background_mode(self) -> None:
        """Hide the full dashboard so the screen stays clear while the floating icon remains."""
        self.floating_icon.ensure_visible_on_screen()
        self.hide()

    def quit_app(self) -> None:
        """Explicitly exit LocalDesk (distinct from hiding dashboard to floating icon)."""
        self._quitting = True
        self.close()
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def _on_pause(self) -> None:
        self.orchestrator.pause()
        self.history.reload()

    def _on_resume(self) -> None:
        self.orchestrator.resume()
        self.history.reload()

    def _on_reset_stop(self) -> None:
        self.orchestrator.reset_emergency_stop()
        self.history.reload()

    def _refresh_health(self) -> None:
        self.orchestrator.refresh_health()

    def _refresh_preview_frame(self) -> None:
        if not self.orchestrator.state.monitoring_enabled:
            self._preview_timer.stop()
            self.preview.set_monitoring_enabled(False)
            return
        frame = self.orchestrator.get_preview_frame()
        if frame is not None:
            self.preview.show_frame(frame)

    def _submit_command_async(self, text: str) -> None:
        self.tasks_panel.reset_steps()
        worker = threading.Thread(
            target=self.orchestrator.submit_command,
            args=(text,),
            name="task-worker",
            daemon=True,
        )
        worker.start()

    def _toggle_voice_async(self) -> None:
        if self.orchestrator.mic_recorder.is_recording:
            self.tasks_panel.reset_steps()
            worker = threading.Thread(
                target=self.orchestrator.stop_voice_recording_and_submit,
                name="voice-worker",
                daemon=True,
            )
            worker.start()
        else:
            self.orchestrator.start_voice_recording()

    def _show_dashboard(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _toggle_capsule(self) -> None:
        if self.skydive_bar.isVisible():
            self.skydive_bar.hide()
        else:
            self.skydive_bar.position_top_center()
            self.skydive_bar.show()
            self.skydive_bar.raise_()
        if not self._quitting:
            self.floating_icon.ensure_visible_on_screen()

    def chat_panel_voice_status(self, message: str, recording: bool) -> None:
        if hasattr(self, "chat_panel"):
            self.chat_panel.set_voice_status(message, recording)
        if hasattr(self, "floating_icon"):
            self.floating_icon.set_listening(recording, message)
            if recording and not self._quitting:
                self.floating_icon.ensure_visible_on_screen()
        if hasattr(self, "skydive_bar"):
            self.skydive_bar.set_voice_state(message, recording)
            if recording:
                self.skydive_bar.position_top_center()
                self.skydive_bar.show()
                self.skydive_bar.raise_()

    def _resume_interrupted_async(self, entry: dict[str, Any]) -> None:
        worker = threading.Thread(
            target=self.orchestrator.resume_interrupted_task,
            args=(entry,),
            name="resume-worker",
            daemon=True,
        )
        worker.start()

    def _discard_interrupted(self, task_id: str) -> None:
        self.orchestrator.discard_interrupted_task(task_id)
        self.history.reload()

    def _on_chat_reply(self, role: str, content: str) -> None:
        self.chat_panel.append_message(role, content)
        if role != "user":
            self.skydive_bar.finalize_stream(content)
        self.history.reload()

    def _on_chat_stream_chunk(self, stream_id: str, delta: str) -> None:
        self.chat_panel.append_stream_chunk(stream_id, delta)
        self.skydive_bar.append_stream_chunk(stream_id, delta)

    def _on_task_step(self, payload: dict[str, Any]) -> None:
        self.tasks_panel.upsert_step(payload)

    def _on_task_status(self, payload: dict[str, Any]) -> None:
        self.tasks_panel.update_status(payload)
        status = str(payload.get("status", "")).upper()
        is_working = status in _WORKING_STATUSES
        self.floating_icon.set_working(is_working, status)
        if is_working and not self._quitting:
            self.floating_icon.ensure_visible_on_screen()
            self.tray.update_status("WORKING")
        else:
            self.tray.update_status(self.status_badge.text())

    def _open_settings(self) -> None:
        dialog = SettingsDialog(
            self.orchestrator.config,
            cloud_has_key=self.orchestrator.cloud_provider.has_api_key,
            parent=self,
        )
        if dialog.exec() == SettingsDialog.DialogCode.Accepted:
            try:
                self.orchestrator.update_settings(dialog.updates())
                self._sync_preview_timer(self.orchestrator.state.monitoring_enabled)
                lbl, is_cloud = self.orchestrator.brain_mode_label()
                self.skydive_bar.set_brain_mode(lbl, is_cloud=is_cloud)
                self._refresh_health()
                self.history.reload()
            except ValueError as exc:
                QMessageBox.warning(self, "Settings Rejected", str(exc))

    def _sync_preview_timer(self, monitoring_on: bool) -> None:
        if monitoring_on:
            interval_ms = max(200, int(1000.0 / self.orchestrator.config.app.preview_fps))
            self._preview_timer.start(interval_ms)
            self._refresh_preview_frame()
        else:
            self._preview_timer.stop()

    def _on_monitoring_changed(self, enabled: bool) -> None:
        self.preview.set_monitoring_enabled(enabled)
        self._sync_preview_timer(enabled)

    def _apply_state(self, state: dict[str, Any]) -> None:
        label = str(state.get("status_label", "MONITORING OFF"))
        monitoring_on = bool(state.get("monitoring_enabled", False))
        paused = bool(state.get("paused", False))
        stopped = bool(state.get("emergency_stop", False))

        self.status_badge.setText(label)
        badge_obj = "badgeOff"
        if stopped:
            badge_obj = "badgeStop"
        elif paused:
            badge_obj = "badgePaused"
        elif monitoring_on:
            badge_obj = "badgeOn"
        self.status_badge.setObjectName(badge_obj)
        self.status_badge.style().unpolish(self.status_badge)
        self.status_badge.style().polish(self.status_badge)

        self.monitoring_btn.setText("Disable Monitoring" if monitoring_on else "Enable Monitoring")
        self.pause_btn.setEnabled(monitoring_on and not paused and not stopped)
        self.resume_btn.setEnabled(paused and not stopped)
        self.reset_stop_btn.setVisible(stopped)

        self.dashboard.apply_state(state)
        self.preview.set_monitoring_enabled(monitoring_on)
        self._watch_border.sync_state(monitoring_on, paused=paused or stopped)
        self.skydive_bar.set_state(
            monitoring_on=monitoring_on, paused=paused, stopped=stopped
        )
        self.floating_icon.set_state(
            monitoring_on=monitoring_on, paused=paused, stopped=stopped
        )
        if (monitoring_on or paused or stopped) and not self._quitting:
            self.floating_icon.ensure_visible_on_screen()
        self.tray.update_status(label)

    def _apply_health(self, health: dict[str, Any]) -> None:
        self.dashboard.apply_health(health)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        from PySide6.QtCore import Qt

        if event.key() == Qt.Key.Key_Escape and self.orchestrator.handle_esc_press():
            return
        super().keyPressEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        # Closing dashboard window via user '×'/Alt+F4 keeps LocalDesk alive on the floating icon.
        if (
            not self._quitting
            and event.spontaneous()
            and self.orchestrator.config.app.hide_to_icon_on_close
        ):
            event.ignore()
            self.enter_background_mode()
            return
        self._preview_timer.stop()
        self._overlay.close()
        self._watch_border.close()
        self.skydive_bar.close()
        self.floating_icon.close()
        self.orchestrator.mic_recorder.abort()
        self.orchestrator.set_approval_callback(None)
        self.bridge.close()
        self.tray.hide()
        super().closeEvent(event)
