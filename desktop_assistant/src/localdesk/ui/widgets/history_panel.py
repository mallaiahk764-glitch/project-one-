"""Activity & Audit History panel with hash-chain verify, JSONL export & cache purge."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)


class HistoryPanel(QWidget):
    def __init__(
        self,
        on_refresh: Callable[[], list[dict[str, Any]]],
        on_verify_chain: Callable[[], tuple[bool, int, str | None]],
        on_export_jsonl: Callable[[Path], int] | None = None,
        on_purge: Callable[[], dict[str, int]] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_refresh = on_refresh
        self._on_verify_chain = on_verify_chain
        self._on_export_jsonl = on_export_jsonl
        self._on_purge = on_purge

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        top = QHBoxLayout()
        title = QLabel("Activity & Tamper-Evident Audit Log")
        title.setStyleSheet("font-size: 16px; font-weight: 700;")
        top.addWidget(title)
        top.addStretch(1)
        self.verify_btn = QPushButton("Verify Audit Chain")
        self.verify_btn.clicked.connect(self.verify_chain)
        self.export_btn = QPushButton("Export JSONL")
        self.export_btn.setEnabled(on_export_jsonl is not None)
        self.export_btn.clicked.connect(self._export)
        self.purge_btn = QPushButton("Purge History & Cache")
        self.purge_btn.setEnabled(on_purge is not None)
        self.purge_btn.clicked.connect(self._purge)
        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.clicked.connect(self.reload)
        top.addWidget(self.verify_btn)
        top.addWidget(self.export_btn)
        top.addWidget(self.purge_btn)
        top.addWidget(self.refresh_btn)
        layout.addLayout(top)

        self.chain_status = QLabel("Click 'Verify Audit Chain' to check SHA-256 integrity.")
        self.chain_status.setStyleSheet("color: #94a3b8; font-size: 12px;")
        layout.addWidget(self.chain_status)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Timestamp (UTC)", "Event", "Actor", "Details"])
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.table, stretch=1)

    def reload(self) -> None:
        rows = self._on_refresh()
        self.table.setRowCount(len(rows))
        for idx, row in enumerate(rows):
            self.table.setItem(idx, 0, QTableWidgetItem(str(row.get("ts_utc", ""))))
            self.table.setItem(idx, 1, QTableWidgetItem(str(row.get("event_type", ""))))
            self.table.setItem(idx, 2, QTableWidgetItem(str(row.get("actor", ""))))
            self.table.setItem(idx, 3, QTableWidgetItem(str(row.get("payload_json", ""))))

    def verify_chain(self) -> tuple[bool, int, str | None]:
        ok, count, err = self._on_verify_chain()
        if ok:
            self.chain_status.setText(f"Audit chain VERIFIED OK ({count} event(s) checked).")
            self.chain_status.setStyleSheet("color: #6ee7b7; font-size: 12px; font-weight: 600;")
        else:
            self.chain_status.setText(f"AUDIT CHAIN FAILED: {err}")
            self.chain_status.setStyleSheet("color: #f87171; font-size: 12px; font-weight: 700;")
        return ok, count, err

    def _export(self) -> None:
        if self._on_export_jsonl is None:
            return
        dest, _ = QFileDialog.getSaveFileName(
            self, "Export Audit Log", "localdesk-audit.jsonl", "JSON Lines (*.jsonl)"
        )
        if not dest:
            return
        count = self._on_export_jsonl(Path(dest))
        self.chain_status.setText(f"Exported {count} audit event(s) to {dest}.")

    def _purge(self) -> None:
        if self._on_purge is None:
            return
        ans = QMessageBox.question(
            self,
            "Confirm Purge",
            "Delete saved chat messages, task records, and cached temp files?\n"
            "(The append-only audit log is preserved.)",
        )
        if ans == QMessageBox.StandardButton.Yes:
            stats = self._on_purge()
            self.chain_status.setText(f"Purged history & cache: {stats}")
            self.reload()
