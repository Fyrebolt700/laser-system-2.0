"""Review: the pulse log of this (or an earlier) session, with export."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import QFileDialog, QTableWidget, QTableWidgetItem, QVBoxLayout

from laser_dashboard.application.records import read_pulse_log
from laser_dashboard.ui.tabs.base import TabBase
from laser_dashboard.ui.theme import COLORS
from laser_dashboard.ui.widgets.controls import button, label, row


def _num(v, digits: int = 3) -> str:
    try:
        return f"{float(v):.{digits}f}"
    except (TypeError, ValueError):
        return str(v) if v not in (None, "") else "-"



def export_zip(folder: Path, dest_dir: Path) -> Path:
    """Zip a session folder into dest_dir, never overwriting (the old copy failed when the folder existed,
    e.g. when the sessions folder itself was picked)."""
    target = dest_dir / f"{folder.name}.zip"
    n = 2
    while target.exists():
        target = dest_dir / f"{folder.name} ({n}).zip"
        n += 1
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(folder.rglob("*")):
            if f.is_file() and f.suffix != ".tmp" and f != target:
                z.write(f, Path(folder.name) / f.relative_to(folder))
    return target

class ReviewTab(TabBase):
    title = "Review"
    purpose = "What happened in a session."
    planned = ("Pulse log table", "Session summary", "Export")

    def build(self) -> None:
        self.folder: Path = self.ctx.session.path
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(12)
        self.summary = label()
        lay.addWidget(self.summary)
        lay.addWidget(row(button("Export session...", self._export, "Save the whole session folder as one .zip file"),
                          button("Show folder", self._show, kind="Quiet"),
                          button("Open another session...", self._open, kind="Quiet"),
                          button("Refresh", self.refresh, kind="Quiet")))
        self.table = QTableWidget(0, 0)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.horizontalHeader().setStretchLastSection(True)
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
        self.table.setHorizontalHeaderLabels([c.replace("_", " ") for c in cols])
        self.table.horizontalHeader().setToolTip("Columns as in pulse_log.csv")
        self.table.setRowCount(len(rows))
        for r, d in enumerate(rows):
            for c, k in enumerate(cols):
                v = d.get(k, "")
                if k == "wall_time" and len(v) > 19:
                    v = v[11:19]  # the date is the session's; the time says when
                it = QTableWidgetItem(v)
                if k == "outcome" and v in ("done", "skipped"):
                    it.setForeground(QColor(COLORS["ok"] if v == "done" else COLORS["warn"]))
                self.table.setItem(r, c, it)
        self.table.resizeColumnsToContents()
        try:
            man = json.loads((self.folder / "manifest.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            man = {}
        stone = (man.get("stone") or {}).get("stone_id", "-")
        reg = man.get("registration") or {}
        done = {d["pulse_id"] for d in rows if d.get("event") in ("done", "done_again")}
        skipped = {d["pulse_id"] for d in rows if d.get("event") == "skipped"} - done
        dim = COLORS["text_dim"]
        started = str(man.get("started_at", ""))[:16].replace("T", " ")
        self.summary.setText(
            f"<span style='font-family:Bahnschrift; font-size:20px'>Stone {stone}</span>"
            f"<span style='color:{dim}'>&nbsp;&nbsp;session {self.folder.name}, started {started}</span><br>"
            f"{len(done)} done, {len(skipped)} skipped, {len(rows)} log rows<br>"
            f"<span style='color:{dim}'>Registration {reg.get('method', '-')} {reg.get('grade', '')}, "
            f"residual {_num(reg.get('residual_mm'))} mm</span>")

    def _open(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Session folder", str(self.folder.parent))
        if d:
            self.folder = Path(d)
            self.refresh()

    def _export(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Export to (a folder; the session is saved there as a .zip)")
        if not d:
            return
        try:
            target = export_zip(self.folder, Path(d))
            self.station.say(f"Session saved as {target}")
        except OSError as exc:
            self.station.say(f"Export failed: {exc}")

    def _show(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.folder)))
