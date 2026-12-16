"""Live Chat & Command panel paired with in-memory Push-to-Talk voice controls."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QCheckBox,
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
        on_toggle_voice: Callable[[], None] | None = None,
        on_toggle_speak_replies: Callable[[bool], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_submit = on_submit_command
        self._on_stop_tts = on_stop_tts
        self._on_toggle_voice = on_toggle_voice
        self._on_toggle_speak_replies = on_toggle_speak_replies
        self._voice_recording = False
        self._active_stream_id: str | None = None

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
            "Enable Monitoring in the header, then type or speak a command like:\n"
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

        self.voice_btn = QPushButton("Start Voice")
        self.voice_btn.setToolTip(
            "Click (or press Ctrl+Alt+Space anywhere) to speak English (max 30s, in-memory only)."
        )
        self.voice_btn.setEnabled(on_toggle_voice is not None)
        self.voice_btn.clicked.connect(self._handle_voice_click)

        self.voice_note_btn = QPushButton("Stop Speech")
        self.voice_note_btn.clicked.connect(self._on_stop_tts)
        input_row.addWidget(self.input_box, stretch=1)
        input_row.addWidget(self.send_btn)
        input_row.addWidget(self.voice_btn)
        input_row.addWidget(self.voice_note_btn)
        layout.addLayout(input_row)

        voice_row = QHBoxLayout()
        self.voice_status = QLabel(
            "Voice (Push-to-Talk, English, in-memory only): click 'Start Voice' to speak."
        )
        self.voice_status.setStyleSheet("color: #94a3b8; font-size: 11px;")
        self.speak_replies_chk = QCheckBox("Speak Replies")
        self.speak_replies_chk.setToolTip("Read replies aloud locally via Kokoro or eSpeak NG.")
        self.speak_replies_chk.toggled.connect(self._handle_speak_toggle)
        voice_row.addWidget(self.voice_status, stretch=1)
        voice_row.addWidget(self.speak_replies_chk)
        layout.addLayout(voice_row)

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

    def _handle_voice_click(self) -> None:
        if self._on_toggle_voice is not None:
            self._on_toggle_voice()

    def _handle_speak_toggle(self, checked: bool) -> None:
        if self._on_toggle_speak_replies is not None:
            self._on_toggle_speak_replies(bool(checked))

    def set_voice_status(self, message: str, recording: bool) -> None:
        self._voice_recording = recording
        self.voice_status.setText(message)
        if recording:
            self.voice_btn.setText("Stop & Send")
            self.voice_btn.setStyleSheet(
                "background-color: #b91c1c; color: #ffffff; font-weight: 700;"
            )
            self.voice_status.setStyleSheet("color: #fca5a5; font-size: 11px; font-weight: 600;")
        else:
            self.voice_btn.setText("Start Voice")
            self.voice_btn.setStyleSheet("")
            self.voice_status.setStyleSheet("color: #94a3b8; font-size: 11px;")

    def append_stream_chunk(self, stream_id: str, delta: str) -> None:
        if not delta:
            return
        cursor = self.transcript.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        if self._active_stream_id != stream_id:
            self._active_stream_id = stream_id
            cursor.insertText("[LOCALDESK] ")
        cursor.insertText(delta)
        self.transcript.setTextCursor(cursor)
        self.transcript.ensureCursorVisible()

    def append_message(self, role: str, text: str) -> None:
        if role == "user":
            self._active_stream_id = None
        elif self._active_stream_id is not None:
            cursor = self.transcript.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.End)
            cursor.insertText("\n\n")
            self.transcript.setTextCursor(cursor)
            self._active_stream_id = None
            return
        prefix = "YOU" if role == "user" else "LOCALDESK"
        self.transcript.append(f"[{prefix}] {text}\n")
