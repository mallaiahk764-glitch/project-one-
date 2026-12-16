"""Skydive-style floating top-center capsule bar (voice, typing, streaming caption & takeover)."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QGuiApplication, QKeyEvent, QMouseEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class SkydiveBar(QWidget):
    """Sleek floating capsule hovering top-center over Windows apps (toggled via Ctrl+Alt+Space)."""

    def __init__(
        self,
        *,
        on_submit_command: Callable[[str], None],
        on_toggle_voice: Callable[[], None],
        on_stop: Callable[[], None],
        on_open_dashboard: Callable[[], None],
        on_double_esc: Callable[[], bool],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_submit = on_submit_command
        self._on_toggle_voice = on_toggle_voice
        self._on_stop = on_stop
        self._on_open_dashboard = on_open_dashboard
        self._on_double_esc = on_double_esc
        self._drag_offset: QPoint | None = None
        self._active_stream_id: str | None = None
        self._stream_buf = ""

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMinimumWidth(620)
        self.setMaximumWidth(780)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 6, 6, 6)
        outer.setSpacing(6)

        pill = QFrame()
        pill.setObjectName("skydivePill")
        pill.setStyleSheet(
            "#skydivePill {"
            "  background-color: rgba(15, 23, 36, 235);"
            "  border: 1px solid #334155;"
            "  border-radius: 24px;"
            "}"
        )
        row = QHBoxLayout(pill)
        row.setContentsMargins(14, 8, 10, 8)
        row.setSpacing(8)

        self.status_dot = QLabel("●")
        self.status_dot.setToolTip("Watching status (green=ON, amber=PAUSED, red=STOP, slate=OFF)")
        self.status_dot.setStyleSheet("color: #64748b; font-size: 16px;")
        row.addWidget(self.status_dot)

        self.brain_badge = QLabel("LOCAL")
        self.brain_badge.setStyleSheet(
            "color: #cbd5e1; background-color: #1e293b; border-radius: 8px; "
            "padding: 2px 6px; font-size: 10px; font-weight: 700;"
        )
        row.addWidget(self.brain_badge)

        self.mic_btn = QPushButton("Mic")
        self.mic_btn.setToolTip("Voice Push-to-Talk (Ctrl+Alt+Space)")
        self.mic_btn.setStyleSheet(
            "background-color: #1d4ed8; color: #f8fafc; border-radius: 14px; "
            "padding: 6px 12px; font-weight: 700;"
        )
        self.mic_btn.clicked.connect(self._on_toggle_voice)
        row.addWidget(self.mic_btn)

        self.input_box = QLineEdit()
        self.input_box.setPlaceholderText("Ask or command your PC... (Esc x2 to stop)")
        self.input_box.setStyleSheet(
            "background-color: rgba(30, 41, 59, 220); color: #f8fafc; "
            "border: 1px solid #475569; border-radius: 14px; padding: 6px 12px;"
        )
        self.input_box.returnPressed.connect(self._send_text)
        row.addWidget(self.input_box, stretch=1)

        self.stop_btn = QPushButton("Stop")
        self.stop_btn.setToolTip("Immediate Emergency Stop (Ctrl+Alt+Shift+Esc or Esc x2)")
        self.stop_btn.setStyleSheet(
            "background-color: #b91c1c; color: #ffffff; border-radius: 14px; "
            "padding: 6px 12px; font-weight: 700;"
        )
        self.stop_btn.clicked.connect(self._on_stop)
        row.addWidget(self.stop_btn)

        self.expand_btn = QPushButton("Dashboard")
        self.expand_btn.setToolTip("Open full LocalDesk dashboard window")
        self.expand_btn.setStyleSheet(
            "background-color: #334155; color: #e2e8f0; border-radius: 14px; "
            "padding: 6px 10px; font-size: 11px;"
        )
        self.expand_btn.clicked.connect(self._on_open_dashboard)
        row.addWidget(self.expand_btn)

        self.hide_btn = QPushButton("×")
        self.hide_btn.setFixedWidth(26)
        self.hide_btn.setToolTip("Hide floating capsule")
        self.hide_btn.setStyleSheet(
            "background: transparent; color: #94a3b8; font-size: 16px; border: none;"
        )
        self.hide_btn.clicked.connect(self.hide)
        row.addWidget(self.hide_btn)

        outer.addWidget(pill)

        self.caption = QLabel("")
        self.caption.setWordWrap(True)
        self.caption.setStyleSheet(
            "background-color: rgba(15, 23, 36, 225); color: #e2e8f0; "
            "border: 1px solid #334155; border-radius: 12px; padding: 6px 12px; font-size: 12px;"
        )
        self.caption.setVisible(False)
        outer.addWidget(self.caption)
        self.position_top_center()

    def position_top_center(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        geo = screen.availableGeometry()
        w = max(self.minimumWidth(), self.sizeHint().width())
        self.move(geo.center().x() - w // 2, geo.top() + 14)

    def _send_text(self) -> None:
        text = self.input_box.text().strip()
        if not text:
            return
        self.input_box.clear()
        self.set_caption(f"Running: {text}")
        self._on_submit(text)

    def set_caption(self, text: str) -> None:
        clean = text.strip()
        if not clean:
            self.caption.setVisible(False)
            return
        self.caption.setText(clean[:260] + ("..." if len(clean) > 260 else ""))
        self.caption.setVisible(True)

    def append_stream_chunk(self, stream_id: str, delta: str) -> None:
        if not delta:
            return
        if self._active_stream_id != stream_id:
            self._active_stream_id = stream_id
            self._stream_buf = ""
        self._stream_buf += delta
        self.set_caption(self._stream_buf)

    def finalize_stream(self, text: str) -> None:
        self._active_stream_id = None
        if text.strip():
            self.set_caption(text)

    def set_brain_mode(self, label: str, *, is_cloud: bool) -> None:
        self.brain_badge.setText(label)
        if is_cloud:
            self.brain_badge.setStyleSheet(
                "color: #fef3c7; background-color: #92400e; border-radius: 8px; "
                "padding: 2px 6px; font-size: 10px; font-weight: 700;"
            )
        else:
            self.brain_badge.setStyleSheet(
                "color: #6ee7b7; background-color: #064e3b; border-radius: 8px; "
                "padding: 2px 6px; font-size: 10px; font-weight: 700;"
            )

    def set_state(self, *, monitoring_on: bool, paused: bool, stopped: bool) -> None:
        if stopped:
            self.status_dot.setStyleSheet("color: #ef4444; font-size: 16px;")
            self.set_caption("EMERGENCY STOP active — click Reset Stop in Dashboard.")
        elif paused:
            self.status_dot.setStyleSheet("color: #f59e0b; font-size: 16px;")
        elif monitoring_on:
            self.status_dot.setStyleSheet("color: #10b981; font-size: 16px;")
        else:
            self.status_dot.setStyleSheet("color: #64748b; font-size: 16px;")

    def set_voice_state(self, message: str, recording: bool) -> None:
        if recording:
            self.mic_btn.setText("Listening...")
            self.mic_btn.setStyleSheet(
                "background-color: #dc2626; color: #ffffff; border-radius: 14px; "
                "padding: 6px 12px; font-weight: 700;"
            )
        else:
            self.mic_btn.setText("Mic")
            self.mic_btn.setStyleSheet(
                "background-color: #1d4ed8; color: #f8fafc; border-radius: 14px; "
                "padding: 6px 12px; font-weight: 700;"
            )
        if message:
            self.set_caption(message)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            if not self.input_box.text().strip() and self._on_double_esc():
                self.set_caption("Emergency Stop triggered (Esc x2).")
                return
        super().keyPressEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        self._drag_offset = None
        super().mouseReleaseEvent(event)
