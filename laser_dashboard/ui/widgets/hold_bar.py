"""Always-visible bottom bar: Hold, Resume, Soft Reset, last event or fault message, session ID.

The bar only emits signals. The main window turns them into commands for the command bus.
"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QWidget


class HoldBar(QFrame):
    holdRequested = Signal()
    resumeRequested = Signal()
    softResetRequested = Signal()

    def __init__(self, session_id: str = "", session_path: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("HoldBar")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(10)

        self.hold_button = QPushButton("HOLD")
        self.hold_button.setObjectName("HoldButton")
        self.resume_button = QPushButton("Resume")
        self.reset_button = QPushButton("Soft Reset")
        self.message = QLabel("")
        self.message.setObjectName("Message")
        self.message.setWordWrap(True)
        self.session_label = QLabel(f"Session {session_id}" if session_id else "No session")
        self.session_label.setObjectName("SessionId")
        self.session_label.setToolTip(session_path)

        lay.addWidget(self.hold_button)
        lay.addWidget(self.resume_button)
        lay.addWidget(self.reset_button)
        lay.addWidget(self.message, 1)
        lay.addWidget(self.session_label)

        self.hold_button.clicked.connect(lambda _=False: self.holdRequested.emit())
        self.resume_button.clicked.connect(lambda _=False: self.resumeRequested.emit())
        self.reset_button.clicked.connect(lambda _=False: self.softResetRequested.emit())

    def set_message(self, text: str) -> None:
        self.message.setText(text)
