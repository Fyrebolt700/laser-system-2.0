"""Base for the seven tabs.

With a Station (the normal case) a tab builds its real content in `build()`. Without one
(unit tests of the window frame) it shows a labelled placeholder that says what it holds.
"""

from __future__ import annotations

from typing import ClassVar, Optional

from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from laser_dashboard.application.context import AppContext


class TabBase(QWidget):
    title: ClassVar[str] = ""
    purpose: ClassVar[str] = ""
    planned: ClassVar[tuple[str, ...]] = ()

    def __init__(self, ctx: AppContext, station=None, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = ctx
        self.station = station
        if station is None:
            self._placeholder()
        else:
            self.build()

    def build(self) -> None:  # pragma: no cover - overridden
        self._placeholder()

    def _placeholder(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(32, 28, 32, 28)
        lay.setSpacing(10)
        title = QLabel(self.title)
        title.setObjectName("PlaceholderTitle")
        purpose = QLabel(self.purpose + "  (no devices: started without a station)")
        purpose.setObjectName("PlaceholderBody")
        purpose.setWordWrap(True)
        body = QLabel("\n".join(f"-  {item}" for item in self.planned))
        body.setObjectName("PlaceholderBody")
        body.setWordWrap(True)
        for w in (title, purpose, body):
            lay.addWidget(w)
        lay.addStretch(1)

    def on_shown(self) -> None:
        """Called when the tab becomes current."""

    def open_next_step(self) -> None:
        """Called when the dashboard itself opens this tab for the next step of a stone."""


def busy_guard(station, *buttons) -> None:
    """Disable motion buttons while a routine runs."""
    def apply(busy: bool, _name: str) -> None:
        for b in buttons:
            b.setEnabled(not busy)
    station.routineChanged.connect(apply)
