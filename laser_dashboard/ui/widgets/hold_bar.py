"""Always-visible bottom bar: Hold, Resume, Soft Reset, last event or fault message, session ID.

The bar only emits signals. The main window turns them into commands for the command bus.
"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget


class HoldBar(QFrame):
    holdRequested = Signal()
    resumeRequested = Signal()
    softResetRequested = Signal()
    screenshotRequested = Signal()

    def __init__(self, session_id: str = "", session_path: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("HoldBar")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(10)

        self.hold_button = QPushButton("Hold")
        self.hold_button.setObjectName("HoldButton")
        self.resume_button = QPushButton("Resume")
        self.reset_button = QPushButton("Soft Reset")
        self.shot_button = QPushButton("Screenshot")
        self.shot_button.setObjectName("Quiet")
        self.shot_button.setToolTip("Save a picture of this window in the session folder (F12)")
        self.message = QLabel("")
        self.message.setObjectName("Message")
        self.message.setWordWrap(True)
        self.session_label = QLabel(f"Session {session_id}" if session_id else "No session")
        self.session_label.setObjectName("SessionId")
        self.session_label.setToolTip(session_path)
        key = QLabel("Esc")
        key.setObjectName("KeyHint")
        key.setToolTip("Esc holds from anywhere in the window")
        self.resume_button.setToolTip("Continue after a hold")
        self.reset_button.setToolTip("Stops at once; the position becomes uncertain, so home before moving again")

        hold_col = QVBoxLayout()
        hold_col.setSpacing(2)
        hold_col.addWidget(self.hold_button)
        lay.addLayout(hold_col)
        lay.addWidget(key)
        lay.addSpacing(6)
        lay.addWidget(self.resume_button)
        lay.addWidget(self.reset_button)
        lay.addSpacing(10)
        lay.addWidget(self.message, 1)
        lay.addWidget(self.shot_button)
        lay.addWidget(self.session_label)

        self.hold_button.clicked.connect(lambda _=False: self.holdRequested.emit())
        self.resume_button.clicked.connect(lambda _=False: self.resumeRequested.emit())
        self.shot_button.clicked.connect(lambda _=False: self.screenshotRequested.emit())
        self.reset_button.clicked.connect(lambda _=False: self.softResetRequested.emit())

    def set_message(self, text: str) -> None:
        # At most three lines, so a long fault text never grows the bar and squeezes the page above it;
        # the whole text is in the tooltip and in the event log.
        self.message.setMaximumHeight(self.message.fontMetrics().lineSpacing() * 3 + 4)
        self.message.setText(text)
        self.message.setToolTip(text)
