"""Compact draggable always-on-top floating icon for background operation on Windows."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
)
from PySide6.QtWidgets import QMenu, QWidget

ICON_SIZE = 56
DRAG_THRESHOLD_PX = 6

_STATUS_META: dict[str, tuple[str, str]] = {
    "stopped": ("#ef4444", "EMERGENCY STOP — click to open command bar or Reset Stop"),
    "listening": ("#3b82f6", "LISTENING — speak now (Ctrl+Alt+Space to stop)"),
    "working": ("#06b6d4", "WORKING — click icon to view caption or Stop (Esc ×2)"),
    "paused": ("#f59e0b", "PAUSED — right-click to Resume or click to open command bar"),
    "watching": ("#10b981", "WATCHING — click to command, drag to move (Esc ×2 stops)"),
    "idle": ("#64748b", "READY (background) — click to command, drag to move"),
}


class FloatingIcon(QWidget):
    """Tiny circular floating badge that stays visible while LocalDesk works in the background."""

    def __init__(
        self,
        *,
        on_toggle_capsule: Callable[[], object],
        on_toggle_voice: Callable[[], object],
        on_toggle_monitoring: Callable[[], object],
        on_pause_or_resume: Callable[[], object],
        on_stop: Callable[[], object],
        on_open_dashboard: Callable[[], object],
        on_quit: Callable[[], object],
        on_double_esc: Callable[[], bool],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_toggle_capsule = on_toggle_capsule
        self._on_toggle_voice = on_toggle_voice
        self._on_toggle_monitoring = on_toggle_monitoring
        self._on_pause_or_resume = on_pause_or_resume
        self._on_stop = on_stop
        self._on_open_dashboard = on_open_dashboard
        self._on_quit = on_quit
        self._on_double_esc = on_double_esc

        self._monitoring_on = False
        self._paused = False
        self._stopped = False
        self._listening = False
        self._working = False
        self._status_detail = ""
        self._user_positioned = False

        self._press_global: QPoint | None = None
        self._drag_offset: QPoint | None = None
        self._dragged = False
        self._pulse_phase = 0

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFixedSize(ICON_SIZE, ICON_SIZE)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(80)
        self._anim_timer.timeout.connect(self._tick_animation)

        self._sync_tooltip()
        self.position_bottom_right()

    @property
    def status_key(self) -> str:
        """Priority-ordered semantic visual state for painting and tests."""
        if self._stopped:
            return "stopped"
        if self._listening:
            return "listening"
        if self._working:
            return "working"
        if self._paused:
            return "paused"
        if self._monitoring_on:
            return "watching"
        return "idle"

    def position_bottom_right(self, margin: int = 24) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        geo = screen.availableGeometry()
        x = max(geo.left() + margin, geo.right() - self.width() - margin)
        y = max(geo.top() + margin, geo.bottom() - self.height() - margin)
        self.move(x, y)

    def _clamp_to_screen(self, pos: QPoint) -> QPoint:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return pos
        geo = screen.availableGeometry()
        x = max(geo.left(), min(pos.x(), geo.right() - self.width()))
        y = max(geo.top(), min(pos.y(), geo.bottom() - self.height()))
        return QPoint(x, y)

    def ensure_visible_on_screen(self) -> None:
        """Show and raise the floating icon without stealing keyboard focus."""
        if not self._user_positioned:
            self.position_bottom_right()
        if not self.isVisible():
            self.show()
        self.raise_()
        self._sync_animation()

    def set_state(self, *, monitoring_on: bool, paused: bool, stopped: bool) -> None:
        self._monitoring_on = monitoring_on
        self._paused = paused
        self._stopped = stopped
        if stopped:
            self._working = False
        self._sync_tooltip()
        self._sync_animation()
        self.update()

    def set_listening(self, listening: bool, detail: str = "") -> None:
        self._listening = listening
        if listening and detail:
            self._status_detail = detail
        elif not self._working:
            self._status_detail = ""
        self._sync_tooltip()
        self._sync_animation()
        self.update()

    def set_working(self, working: bool, detail: str = "") -> None:
        self._working = working
        self._status_detail = detail if working else ""
        self._sync_tooltip()
        self._sync_animation()
        self.update()

    def _sync_tooltip(self) -> None:
        _, base = _STATUS_META[self.status_key]
        if self._status_detail:
            self.setToolTip(f"LocalDesk — {self._status_detail}\n{base}")
        else:
            self.setToolTip(f"LocalDesk — {base}")

    def _sync_animation(self) -> None:
        should_animate = self.isVisible() and self.status_key in {"working", "listening"}
        if should_animate and not self._anim_timer.isActive():
            self._anim_timer.start()
        elif not should_animate and self._anim_timer.isActive():
            self._anim_timer.stop()
            self._pulse_phase = 0

    def _tick_animation(self) -> None:
        self._pulse_phase = (self._pulse_phase + 18) % 360
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        ring_hex, _ = _STATUS_META[self.status_key]
        ring_color = QColor(ring_hex)
        center = QPoint(self.width() // 2, self.height() // 2)

        # Soft outer glow ring so the badge reads clearly over light or dark apps
        glow = QColor(ring_color)
        glow.setAlpha(70)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(QRectF(2, 2, self.width() - 4, self.height() - 4))

        # Main dark translucent circular badge
        painter.setBrush(QColor(15, 23, 36, 238))
        pen = QPen(ring_color, 3.0)
        painter.setPen(pen)
        painter.drawEllipse(QRectF(6, 6, self.width() - 12, self.height() - 12))

        # Animated arc when actively working or listening
        if self.status_key in {"working", "listening"}:
            arc_color = QColor("#e0f2fe") if self.status_key == "working" else QColor("#bfdbfe")
            arc_pen = QPen(arc_color, 3.2)
            arc_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(arc_pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawArc(
                QRectF(6, 6, self.width() - 12, self.height() - 12),
                int(-self._pulse_phase * 16),
                96 * 16,
            )

        # Crisp inner symbol: dot when idle/watching, bars when listening, ! when stopped
        painter.setPen(Qt.PenStyle.NoPen)
        if self.status_key == "stopped":
            painter.setBrush(QColor("#fecaca"))
            painter.drawRoundedRect(QRectF(center.x() - 2.5, center.y() - 10, 5, 13), 2, 2)
            painter.drawEllipse(QRectF(center.x() - 2.5, center.y() + 6, 5, 5))
        elif self.status_key == "paused":
            painter.setBrush(QColor("#fde68a"))
            painter.drawRoundedRect(QRectF(center.x() - 6.5, center.y() - 8, 4.5, 16), 2, 2)
            painter.drawRoundedRect(QRectF(center.x() + 2, center.y() - 8, 4.5, 16), 2, 2)
        elif self.status_key == "listening":
            painter.setBrush(QColor("#dbeafe"))
            painter.drawRoundedRect(QRectF(center.x() - 9, center.y() - 5, 3.5, 10), 1.5, 1.5)
            painter.drawRoundedRect(QRectF(center.x() - 2, center.y() - 10, 4, 20), 2, 2)
            painter.drawRoundedRect(QRectF(center.x() + 5.5, center.y() - 5, 3.5, 10), 1.5, 1.5)
        else:
            painter.setBrush(ring_color)
            painter.drawEllipse(QRectF(center.x() - 6, center.y() - 6, 12, 12))
            painter.setBrush(QColor("#f8fafc"))
            painter.drawEllipse(QRectF(center.x() - 2.5, center.y() - 2.5, 5, 5))

        painter.end()

    def _open_context_menu(self, global_pos: QPoint) -> None:
        menu = QMenu(self)
        menu.addAction("Show / Hide Command Bar", self._on_toggle_capsule)
        menu.addAction("Voice Push-to-Talk (Ctrl+Alt+Space)", self._on_toggle_voice)
        menu.addSeparator()
        mon_label = "Disable Monitoring" if self._monitoring_on else "Enable Monitoring"
        menu.addAction(mon_label, self._on_toggle_monitoring)
        if self._monitoring_on and not self._stopped:
            menu.addAction("Resume" if self._paused else "Pause", self._on_pause_or_resume)
        menu.addAction("EMERGENCY STOP (Esc ×2)", self._on_stop)
        menu.addSeparator()
        menu.addAction("Open Dashboard", self._on_open_dashboard)
        menu.addAction("Quit LocalDesk", self._on_quit)
        menu.exec(global_pos)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_global = event.globalPosition().toPoint()
            self._drag_offset = self._press_global - self.frameGeometry().topLeft()
            self._dragged = False
            event.accept()
            return
        if event.button() == Qt.MouseButton.RightButton:
            self._open_context_menu(event.globalPosition().toPoint())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if (
            self._press_global is not None
            and self._drag_offset is not None
            and event.buttons() & Qt.MouseButton.LeftButton
        ):
            cur = event.globalPosition().toPoint()
            if (cur - self._press_global).manhattanLength() >= DRAG_THRESHOLD_PX:
                self._dragged = True
            if self._dragged:
                self._user_positioned = True
                self.move(self._clamp_to_screen(cur - self._drag_offset))
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._press_global is not None:
            was_drag = self._dragged
            self._press_global = None
            self._drag_offset = None
            self._dragged = False
            if not was_drag:
                self._on_toggle_capsule()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape and self._on_double_esc():
            return
        super().keyPressEvent(event)

    def hideEvent(self, event: object) -> None:  # noqa: N802
        del event
        self._anim_timer.stop()

    def closeEvent(self, event: object) -> None:  # noqa: N802
        del event
        self._anim_timer.stop()
