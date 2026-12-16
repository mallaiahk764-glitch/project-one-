"""Task Progress panel showing live step verification evidence & interrupted-task recovery."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)


class TaskProgressPanel(QWidget):
    def __init__(
        self,
        on_resume_interrupted: Callable[[dict[str, Any]], None],
        on_discard_interrupted: Callable[[str], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_resume = on_resume_interrupted
        self._on_discard = on_discard_interrupted
        self._interrupted_entry: dict[str, Any] | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        self.interrupt_banner = QFrame()
        self.interrupt_banner.setStyleSheet(
            "background-color: #422e0f; border: 1px solid #f59e0b; border-radius: 8px;"
        )
        b_layout = QHBoxLayout(self.interrupt_banner)
        self.interrupt_label = QLabel("")
        self.interrupt_label.setWordWrap(True)
        self.interrupt_label.setStyleSheet("color: #fde68a; font-weight: 600;")
        self.resume_int_btn = QPushButton("Re-observe & Resume")
        self.resume_int_btn.clicked.connect(self._handle_resume)
        self.discard_int_btn = QPushButton("Discard")
        self.discard_int_btn.clicked.connect(self._handle_discard)
        b_layout.addWidget(self.interrupt_label, stretch=1)
        b_layout.addWidget(self.resume_int_btn)
        b_layout.addWidget(self.discard_int_btn)
        self.interrupt_banner.setVisible(False)
        layout.addWidget(self.interrupt_banner)

        self.status_label = QLabel("No active task.")
        self.status_label.setStyleSheet("font-size: 15px; font-weight: 700;")
        layout.addWidget(self.status_label)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["#", "Action", "Tier", "Status", "Verified", "Evidence / Error"]
        )
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.table, stretch=1)

    def show_interrupted(self, entries: list[dict[str, Any]]) -> None:
        if not entries:
            self._interrupted_entry = None
            self.interrupt_banner.setVisible(False)
            return
        self._interrupted_entry = entries[0]
        self.interrupt_label.setText(
            f"Interrupted task found (will NOT auto-resume): {self._interrupted_entry.get('goal')}"
        )
        self.interrupt_banner.setVisible(True)

    def _handle_resume(self) -> None:
        if self._interrupted_entry is not None:
            entry = self._interrupted_entry
            self.interrupt_banner.setVisible(False)
            self._on_resume(entry)

    def _handle_discard(self) -> None:
        if self._interrupted_entry is not None:
            tid = str(self._interrupted_entry["task_id"])
            self._interrupted_entry = None
            self.interrupt_banner.setVisible(False)
            self._on_discard(tid)

    def update_status(self, payload: dict[str, Any]) -> None:
        status = str(payload.get("status", ""))
        summary = str(payload.get("summary", ""))
        self.status_label.setText(f"Task Status: {status}" + (f" — {summary}" if summary else ""))

    def upsert_step(self, payload: dict[str, Any]) -> None:
        idx = int(payload.get("step_index", 0))
        while self.table.rowCount() <= idx:
            self.table.insertRow(self.table.rowCount())
        self.table.setItem(idx, 0, QTableWidgetItem(str(idx + 1)))
        self.table.setItem(idx, 1, QTableWidgetItem(str(payload.get("action_type", ""))))
        self.table.setItem(idx, 2, QTableWidgetItem(str(payload.get("tier", ""))))
        self.table.setItem(idx, 3, QTableWidgetItem(str(payload.get("status", ""))))
        self.table.setItem(idx, 4, QTableWidgetItem("YES" if payload.get("verified") else "NO"))
        detail = str(payload.get("error") or payload.get("evidence") or "")
        self.table.setItem(idx, 5, QTableWidgetItem(detail))

    def reset_steps(self) -> None:
        self.table.setRowCount(0)
