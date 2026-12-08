"""Always-visible status strip: one pill per indicator, coloured green, amber or red, with a tooltip naming the reason."""

from __future__ import annotations

from typing import Iterable

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from laser_dashboard.application.status import Indicator


class _Pill(QFrame):
    def __init__(self, label: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Pill")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 4, 10, 4)
        lay.setSpacing(0)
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
        self._lay.setContentsMargins(10, 8, 10, 8)
        self._lay.setSpacing(8)
        self._pills: dict[str, _Pill] = {}

    def set_indicators(self, indicators: Iterable[Indicator]) -> None:
        for ind in indicators:
            pill = self._pills.get(ind.key)
            if pill is None:
                pill = self._pills[ind.key] = _Pill(ind.label)
                self._lay.addWidget(pill)
            pill.set_indicator(ind)

    def pill(self, key: str) -> _Pill:
        return self._pills[key]

    @property
    def keys(self) -> list[str]:
        return list(self._pills)
