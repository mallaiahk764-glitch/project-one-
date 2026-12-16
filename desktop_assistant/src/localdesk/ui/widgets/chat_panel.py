"""Live Chat & Command panel paired with push-to-talk VoiceBar."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


class ChatPanel(QWidget):
    def __init__(
        self,
        on_submit_command: Callable[[str], None],
        on_stop_tts: Callable[[], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_submit = on_submit_command
        self._on_stop_tts = on_stop_tts

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        header = QHBoxLayout()
        title = QLabel("Command & Conversation")
        title.setStyleSheet("font-size: 16px; font-weight: 700;")
        header.addWidget(title)
        header.addStretch(1)
        for sample in ("Open Notepad and type Hello.", "What is on my screen?"):
            btn = QPushButton(sample)
            btn.clicked.connect(lambda _checked=False, s=sample: self._fill_and_send(s))
            header.addWidget(btn)
        layout.addLayout(header)

        self.transcript = QTextEdit()
        self.transcript.setReadOnly(True)
        self.transcript.setPlaceholderText(
            "Enable Monitoring in the header, then enter a command like:\n"
            "• Open Notepad and type Hello.\n"
            "• Open Calculator\n"
            "• Search the web for Python 3.12 release notes\n"
            "• What is on my screen?"
        )
        layout.addWidget(self.transcript, stretch=1)

        input_row = QHBoxLayout()
        self.input_box = QLineEdit()
        self.input_box.setPlaceholderText("Type an instruction (or 'stop', 'pause', 'resume')...")
        self.input_box.returnPressed.connect(self._send_current)
        self.send_btn = QPushButton("Send Command")
        self.send_btn.setObjectName("primaryBtn")
        self.send_btn.clicked.connect(self._send_current)
        self.voice_note_btn = QPushButton("Stop Speech")
        self.voice_note_btn.clicked.connect(self._on_stop_tts)
        input_row.addWidget(self.input_box, stretch=1)
        input_row.addWidget(self.send_btn)
        input_row.addWidget(self.voice_note_btn)
        layout.addLayout(input_row)

        self.voice_status = QLabel(
            "Voice (Push-to-Talk, English): install optional extra .[voice] "
            "for local faster-whisper + Kokoro/eSpeak NG."
        )
        self.voice_status.setStyleSheet("color: #94a3b8; font-size: 11px;")
        layout.addWidget(self.voice_status)

    def _fill_and_send(self, sample: str) -> None:
        self.input_box.setText(sample)
        self._send_current()

    def _send_current(self) -> None:
        text = self.input_box.text().strip()
        if not text:
            return
        self.input_box.clear()
        self.append_message("user", text)
        self._on_submit(text)

    def append_message(self, role: str, text: str) -> None:
        prefix = "YOU" if role == "user" else "LOCALDESK"
        self.transcript.append(f"[{prefix}] {text}\n")
