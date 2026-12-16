"""Explicit human-in-the-loop ApprovalDialog (default Deny + 500 ms click-guard)."""

from __future__ import annotations

import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from localdesk.security.approvals import ApprovalRequest


class ApprovalDialog(QDialog):
    """Modal blocking sensitive ASK-tier operations until explicit user consent."""

    def __init__(
        self,
        request: ApprovalRequest,
        *,
        click_guard_ms: int = 500,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Approval Required — LocalDesk Safety Gate")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.setMinimumWidth(480)
        self._opened_at = time.monotonic()
        self._guard_s = max(0.0, click_guard_ms / 1000.0)
        self.approved = False

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        header = QLabel("Sensitive Action Requires Your Approval")
        header.setStyleSheet("font-size: 16px; font-weight: 800; color: #fcd34d;")
        layout.addWidget(header)

        win_title = request.active_window.title if request.active_window else "unknown"
        win_proc = request.active_window.process_name if request.active_window else "unknown"
        summary = QLabel(
            f"Rule: {request.rule}\n"
            f"Reason: {request.reason}\n"
            f"Target Window: {win_title} ({win_proc})\n"
            f"Action: {request.action.action_type} -> {request.action.target!r}"
        )
        summary.setWordWrap(True)
        layout.addWidget(summary)

        detail_box = QTextEdit()
        detail_box.setReadOnly(True)
        detail_box.setMaximumHeight(110)
        detail_box.setPlainText(
            f"Parameters: {request.action.params}\n"
            f"Rationale: {request.action.rationale}\n"
            f"Action SHA-256: {request.action_hash[:24]}...\n"
            f"Expires (UTC): {request.expires_at_utc.isoformat()}"
        )
        layout.addWidget(detail_box)

        btns = QHBoxLayout()
        self.deny_btn = QPushButton("Deny & Cancel")
        self.deny_btn.setDefault(True)
        self.deny_btn.setAutoDefault(True)
        self.deny_btn.clicked.connect(self.reject)

        self.approve_btn = QPushButton("Approve Once")
        self.approve_btn.setObjectName("primaryBtn")
        self.approve_btn.clicked.connect(self._on_approve)

        btns.addStretch(1)
        btns.addWidget(self.deny_btn)
        btns.addWidget(self.approve_btn)
        layout.addLayout(btns)
        self.deny_btn.setFocus()

    def _on_approve(self) -> None:
        # Click-guard prevents accidental double-click/Enter right as modal appears.
        if (time.monotonic() - self._opened_at) < self._guard_s:
            return
        self.approved = True
        self.accept()
