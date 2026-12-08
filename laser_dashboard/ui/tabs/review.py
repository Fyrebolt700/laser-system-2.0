"""Review: the pulse log of this (or an earlier) session, with export."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog, QTableWidget, QTableWidgetItem, QVBoxLayout

from laser_dashboard.application.records import read_pulse_log
from laser_dashboard.ui.tabs.base import TabBase
from laser_dashboard.ui.widgets.controls import button, label, row


class ReviewTab(TabBase):
    title = "Review"
    purpose = "What happened in a session."
    planned = ("Pulse log table", "Session summary", "Export")

    def build(self) -> None:
        self.folder: Path = self.ctx.session.path
        lay = QVBoxLayout(self)
        self.summary = label()
        lay.addWidget(self.summary)
        lay.addWidget(row(button("Refresh", self.refresh), button("Open another session...", self._open),
                          button("Export session...", self._export), button("Show folder", self._show)))
        self.table = QTableWidget(0, 0)
        lay.addWidget(self.table, 1)
        self.station.treatChanged.connect(lambda: self.refresh() if self.isVisible() else None)
        self.refresh()

    def on_shown(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        rows = read_pulse_log(self.folder / "pulse_log.csv")
        cols = ["wall_time", "pulse_id", "event", "outcome", "visit", "fired_again", "z_touch", "z_final", "touch_load_g",
                "backoff_load_g", "parallax_mm", "drift_mm", "energy_j", "laser_type", "tfl_duration", "recorder_frame", "note"]
        self.table.setColumnCount(len(cols))
        self.table.setHorizontalHeaderLabels(cols)
        self.table.setRowCount(len(rows))
        for r, d in enumerate(rows):
            for c, k in enumerate(cols):
                self.table.setItem(r, c, QTableWidgetItem(d.get(k, "")))
        try:
            man = json.loads((self.folder / "manifest.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            man = {}
        stone = (man.get("stone") or {}).get("stone_id", "-")
        reg = man.get("registration") or {}
        done = {d["pulse_id"] for d in rows if d.get("event") in ("done", "done_again")}
        skipped = {d["pulse_id"] for d in rows if d.get("event") == "skipped"} - done
        self.summary.setText(
            f"<b>Session {self.folder.name}</b>  stone {stone}  started {man.get('started_at', '')}<br>"
            f"registration: {reg.get('method', '-')} {reg.get('grade', '')}  residual {reg.get('residual_mm', '-')}<br>"
            f"pulses done {len(done)}, skipped {len(skipped)}, log rows {len(rows)}")

    def _open(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Session folder", str(self.folder.parent))
        if d:
            self.folder = Path(d)
            self.refresh()

    def _export(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Export to (a folder; a copy of the session is made there)")
        if not d:
            return
        target = Path(d) / self.folder.name
        try:
            shutil.copytree(self.folder, target, ignore=shutil.ignore_patterns("*.tmp"), dirs_exist_ok=False)
            self.station.say(f"Session copied to {target}")
        except OSError as exc:
            self.station.say(f"Export failed: {exc}")

    def _show(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.folder)))
