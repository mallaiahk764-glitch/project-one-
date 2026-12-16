"""Click-through topmost visual highlight border shown before clicks or approvals."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QWidget


class TargetHighlightOverlay(QWidget):
    """Non-blocking translucent border drawn around a target rectangle on screen."""

    def __init__(self) -> None:
        super().__init__(None)
        self._border_color = QColor("#10b981")
        self._label = ""
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)

    def flash_rect(
        self,
        x: int,
        y: int,
        width: int,
        height: int,
        label: str = "",
        color_hex: str = "#10b981",
        duration_ms: int = 1200,
    ) -> None:
        if width <= 0 or height <= 0:
            return
        self._border_color = QColor(color_hex) if QColor.isValidColorName(color_hex) else QColor(
            "#10b981"
        )
        self._label = label
        self.setGeometry(max(0, x - 4), max(0, y - 4), width + 8, height + 8)
        self.show()
        self.update()
        self._hide_timer.start(max(200, int(duration_ms)))

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        fill = QColor(self._border_color)
        fill.setAlpha(35)
        painter.fillRect(self.rect(), fill)
        pen = QPen(self._border_color, 3)
        painter.setPen(pen)
        painter.drawRoundedRect(self.rect().adjusted(2, 2, -2, -2), 6, 6)
        if self._label:
            painter.drawText(8, 16, self._label)
