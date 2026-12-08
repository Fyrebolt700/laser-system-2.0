"""AppState: one observable store the UI binds to (design section 6).

Holds an immutable AppSnapshot. Writers call `update(...)`; readers connect to `changed`
or read `snapshot`. Services will call update from their signal handlers on the UI thread.
"""

from __future__ import annotations

import dataclasses
from typing import Any

from PySide6.QtCore import QObject, Signal

from laser_dashboard.core.models import AppSnapshot


class AppState(QObject):
    changed = Signal(object)  # AppSnapshot

    def __init__(self, initial: AppSnapshot | None = None, parent: QObject | None = None):
        super().__init__(parent)
        self._snapshot = initial or AppSnapshot()

    @property
    def snapshot(self) -> AppSnapshot:
        return self._snapshot

    def update(self, **changes: Any) -> AppSnapshot:
        """Replace fields of the snapshot and emit `changed` if anything differs."""
        new = dataclasses.replace(self._snapshot, **changes)
        if new != self._snapshot:
            self._snapshot = new
            self.changed.emit(new)
        return self._snapshot
