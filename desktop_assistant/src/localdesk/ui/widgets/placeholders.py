"""Honest placeholder panels for capabilities scheduled in later milestones."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


class MilestonePlaceholderPanel(QWidget):
    def __init__(
        self,
        title: str,
        milestone: str,
        description: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(10)

        lbl_title = QLabel(title)
        lbl_title.setStyleSheet("font-size: 20px; font-weight: 700; color: #f1f5f9;")
        lbl_title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        lbl_badge = QLabel(f"Scheduled for {milestone}")
        lbl_badge.setStyleSheet(
            "background-color: #242d3d; color: #93c5fd; padding: 5px 14px; "
            "border-radius: 6px; font-weight: 600;"
        )
        lbl_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)

        lbl_desc = QLabel(description)
        lbl_desc.setWordWrap(True)
        lbl_desc.setStyleSheet("color: #94a3b8; font-size: 13px; max-width: 520px;")
        lbl_desc.setAlignment(Qt.AlignmentFlag.AlignCenter)

        layout.addWidget(lbl_title)
        layout.addWidget(lbl_badge, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(lbl_desc)
