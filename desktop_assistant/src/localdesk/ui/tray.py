"""System tray icon reflecting live monitoring and emergency stop status."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon, QWidget


def _dot_icon(color_hex: str) -> QIcon:
    pixmap = QPixmap(32, 32)
    pixmap.fill(QColor(0, 0, 0, 0))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor(color_hex))
    painter.setPen(QColor("#0f172a"))
    painter.drawEllipse(4, 4, 24, 24)
    painter.end()
    return QIcon(pixmap)


class TrayController:
    """Graceful wrapper around QSystemTrayIcon (no-op on headless/no-tray platforms)."""

    def __init__(
        self,
        parent: QWidget,
        *,
        on_show: Callable[[], object],
        on_toggle_monitoring: Callable[[], object],
        on_emergency_stop: Callable[[], object],
        on_quit: Callable[[], object],
        on_background_mode: Callable[[], object] | None = None,
    ) -> None:
        self._tray: QSystemTrayIcon | None = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray = QSystemTrayIcon(_dot_icon("#64748b"), parent)
        tray.setToolTip("LocalDesk Assistant — MONITORING OFF")
        menu = QMenu(parent)
        menu.addAction("Show Dashboard", on_show)
        if on_background_mode is not None:
            menu.addAction("Background Mode (Floating Icon)", on_background_mode)
        menu.addAction("Toggle Monitoring", on_toggle_monitoring)
        menu.addSeparator()
        menu.addAction("EMERGENCY STOP", on_emergency_stop)
        menu.addSeparator()
        menu.addAction("Quit", on_quit)
        tray.setContextMenu(menu)
        tray.show()
        self._tray = tray

    def update_status(self, status_label: str) -> None:
        if self._tray is None:
            return
        color = {
            "MONITORING ON": "#10b981",
            "RUNNING": "#10b981",
            "WORKING": "#06b6d4",
            "PAUSED": "#f59e0b",
            "EMERGENCY STOP": "#ef4444",
        }.get(status_label, "#64748b")
        self._tray.setIcon(_dot_icon(color))
        self._tray.setToolTip(f"LocalDesk Assistant — {status_label}")

    def hide(self) -> None:
        if self._tray is not None:
            self._tray.hide()
