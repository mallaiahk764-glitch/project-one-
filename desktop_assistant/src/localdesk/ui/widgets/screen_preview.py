"""Live Screen Preview panel rendering redacted in-memory PIL frames (blank when OFF)."""

from __future__ import annotations

from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


def pil_to_qpixmap(image: Image.Image) -> QPixmap:
    rgb = image.convert("RGB")
    data = rgb.tobytes("raw", "RGB")
    qimg = QImage(data, rgb.width, rgb.height, rgb.width * 3, QImage.Format.Format_RGB888)
    return QPixmap.fromImage(qimg.copy())


class ScreenPreviewPanel(QWidget):
    """Displays real redacted frames only while monitoring is ON; blanks instantly when OFF."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._monitoring_on = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        self.caption = QLabel("Live Screen Preview — In-Memory Only (Password/Blocklist Redacted)")
        self.caption.setStyleSheet("font-size: 14px; font-weight: 600;")
        layout.addWidget(self.caption)

        self.preview_surface = QLabel()
        self.preview_surface.setObjectName("previewBlank")
        self.preview_surface.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_surface.setMinimumHeight(340)
        self.preview_surface.setWordWrap(True)
        layout.addWidget(self.preview_surface, stretch=1)
        self.set_monitoring_enabled(False)

    @property
    def monitoring_on(self) -> bool:
        return self._monitoring_on

    def set_monitoring_enabled(self, enabled: bool) -> None:
        self._monitoring_on = enabled
        if not enabled:
            self.preview_surface.clear()
            self.preview_surface.setText(
                "MONITORING OFF\n\nNo screen capture is running.\n"
                "Click 'Enable Monitoring' in the header when you want LocalDesk to observe."
            )
            self.preview_surface.setStyleSheet(
                "background-color: #0d1118; border: 2px dashed #334155; "
                "border-radius: 10px; color: #94a3b8; font-size: 15px; font-weight: 600;"
            )
        else:
            self.preview_surface.setStyleSheet(
                "background-color: #0b1116; border: 2px solid #10b981; border-radius: 10px;"
            )
            if self.preview_surface.pixmap().isNull():
                self.preview_surface.setText("MONITORING ON — waiting for next frame...")

    def show_frame(self, image: Image.Image) -> None:
        if not self._monitoring_on:
            return
        pix = pil_to_qpixmap(image)
        target = self.preview_surface.size()
        if target.width() > 32 and target.height() > 32:
            pix = pix.scaled(
                target,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        self.preview_surface.setPixmap(pix)
