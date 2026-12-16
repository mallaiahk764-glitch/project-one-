"""Click-through topmost target annotations & subtle active watching screen-edge border."""

from __future__ import annotations

from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QWidget


class TargetHighlightOverlay(QWidget):
    """Non-blocking translucent border + numbered pill badge drawn over click/approval targets."""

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
        duration_ms: int = 1300,
    ) -> None:
        if width <= 0 or height <= 0:
            return
        self._border_color = (
            QColor(color_hex) if QColor.isValidColorName(color_hex) else QColor("#10b981")
        )
        self._label = label
        top_pad = 22 if label else 4
        self.setGeometry(max(0, x - 4), max(0, y - top_pad), width + 8, height + top_pad + 4)
        self.show()
        self.update()
        self._hide_timer.start(max(200, int(duration_ms)))

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        top_pad = 22 if self._label else 4
        box_rect = self.rect().adjusted(2, top_pad, -2, -2)
        fill = QColor(self._border_color)
        fill.setAlpha(36)
        painter.fillRect(box_rect, fill)
        painter.setPen(QPen(self._border_color, 3))
        painter.drawRoundedRect(box_rect, 6, 6)
        if self._label:
            pill_w = min(self.width() - 4, max(64, len(self._label) * 7 + 16))
            pill = QRect(2, 2, pill_w, 18)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(self._border_color)
            painter.drawRoundedRect(pill, 9, 9)
            painter.setPen(QColor("#0b1116"))
            painter.drawText(pill.adjusted(6, 0, -4, 0), Qt.AlignmentFlag.AlignVCenter, self._label)


class ScreenWatchBorder(QWidget):
    """Subtle 3px click-through screen border making active Monitoring unmistakable."""

    def __init__(self) -> None:
        super().__init__(None)
        self._color = QColor("#10b981")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

    def sync_state(self, monitoring_on: bool, *, paused: bool = False) -> None:
        if not monitoring_on:
            self.hide()
            return
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        self._color = QColor("#f59e0b" if paused else "#10b981")
        self.setGeometry(screen.geometry())
        self.show()
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        del event
        painter = QPainter(self)
        pen = QPen(self._color, 4)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(self.rect().adjusted(2, 2, -2, -2))
