"""Always-visible status strip: one annunciator per indicator, with a tooltip naming the reason.

Dark cockpit: a normal (green) indicator shows only a thin green edge and plain text; amber and red ones
light up their whole tile, so a deviation is seen from across the room.
"""

from __future__ import annotations

from typing import Iterable

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from laser_dashboard.application.status import Indicator


class _Pill(QFrame):
    def __init__(self, label: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Pill")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 6, 12, 6)
        lay.setSpacing(1)
        self.label = QLabel(label)
        self.label.setObjectName("PillLabel")
        self.value = QLabel("")
        self.value.setObjectName("PillValue")
        lay.addWidget(self.label)
        lay.addWidget(self.value)

    def set_indicator(self, ind: Indicator) -> None:
        self.value.setText(ind.value)
        self.setToolTip(ind.reason)
        if self.property("level") != ind.level.value:
            self.setProperty("level", ind.level.value)
            # child labels are styled by a descendant selector, so they must be re-polished too
            for w in (self, self.label, self.value):
                w.style().unpolish(w)
                w.style().polish(w)


class StatusStrip(QFrame):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("StatusStrip")
        self._lay = QHBoxLayout(self)
        self._lay.setContentsMargins(12, 6, 12, 6)
        self._lay.setSpacing(4)
        self._pills: dict[str, _Pill] = {}

    def set_indicators(self, indicators: Iterable[Indicator]) -> None:
        for ind in indicators:
            pill = self._pills.get(ind.key)
            if pill is None:
                pill = self._pills[ind.key] = _Pill(ind.label)
                self._lay.addWidget(pill, 2 if ind.key in ("xyz", "registration") else 1)
            pill.set_indicator(ind)

    def pill(self, key: str) -> _Pill:
        return self._pills[key]

    @property
    def keys(self) -> list[str]:
        return list(self._pills)
