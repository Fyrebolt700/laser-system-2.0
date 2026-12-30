"""Stone: discover stones in stone_info, validate the plan, match the Excel datasheet, preparation fields."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import (
    QFileDialog, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit, QVBoxLayout, QWidget,
)

from laser_dashboard.core.plan import PlanError
from laser_dashboard.ui.tabs.base import TabBase, busy_guard
from laser_dashboard.ui.theme import COLORS
from laser_dashboard.ui.widgets.controls import button, group, label, row, tab_layout


def _short(path) -> str:
    """The last two folders of a path: enough to recognise it (the full path is in the tooltip)."""
    if path is None:
        return "not set"
    parts = Path(path).parts
    return str(Path(*parts[-2:])) if len(parts) > 2 else str(path)
from laser_dashboard.ui.widgets.live_view import LiveView


class StoneTab(TabBase):
    title = "Stone"
    purpose = "Choose the stone, validate its plan and record preparation."
    planned = ("Stone list from stone_info", "Plan validation and Excel datasheet", "Preparation fields")

    def build(self) -> None:
        st = self.station
        outer = tab_layout(self)
        col = QWidget()
        col.setObjectName("Column")
        col.setFixedWidth(400)
        left = QVBoxLayout(col)
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(10)
        outer.addWidget(col, 0)
        self.list = QListWidget()
        self.list.setAlternatingRowColors(True)
        self.list.currentItemChanged.connect(lambda *_: self._preview())
        self.list.itemDoubleClicked.connect(lambda *_: self.load())
        self.list.setToolTip("Double-click to load")
        self.list.setMinimumHeight(140)
        self.folders = label(name="Path")
        left.addWidget(group("Stone folders", self.folders,
                             row(button("Change...", self.choose_folders,
                                        "Choose the folder with the stone photos (<id>.jpg) and the folder with the plans "
                                        "(<id>_pulses.csv, overlays, silhouettes). Saved in settings.json.", kind="Quiet"),
                                 button("Rescan", self.rescan, kind="Quiet"))))
        self.out_info = label()
        self.b_back = button("Stone is back", st.put_stone_back, "The stone lies in the tank again: load it and go on with its run", kind="Primary")
        self.out_box = group("Stone taken out", self.out_info, row(self.b_back))
        left.addWidget(self.out_box)
        left.addWidget(self.list, 1)
        left.addWidget(button("Load stone", self.load, "Load the selected stone for camera setup and registration",
                              kind="Primary"))

        mid = QVBoxLayout()
        mid.setSpacing(10)
        outer.addLayout(mid, 1)
        self.info = label()
        mid.addWidget(group("Plan", self.info))
        self.operator = QLineEdit(self.ctx.settings.session.operator)
        self.notes = QPlainTextEdit()
        self.notes.setPlaceholderText("Preparation notes: water level, stone fixing, height gauge used, ...")
        self.notes.setMaximumHeight(90)
        self.operator.setPlaceholderText("Name or initials")
        mid.addWidget(group("Preparation", row(label("Operator", wrap=False), self.operator), self.notes,
                            row(button("Save preparation", self.save_prep, kind="Quiet"))))
        self.preview = LiveView(crosshair=False, placeholder="Select a stone to see its plan")
        mid.addWidget(self.preview, 1)
        busy_guard(st, self.b_back)
        st.treatChanged.connect(self._show_out)
        st.planChanged.connect(self._show_out)
        self._show_out()
        self.rescan()

    def _show_out(self) -> None:
        out = self.station.stone_out
        self.out_box.setVisible(out is not None)
        if out is not None:
            self.out_info.setText(f"Stone {out.stone_id} is out. Its fired pulses are kept. To test on Bego with its plan, load Bego below. "
                                  "When the stone is in the tank again:")

    def _show_folders(self) -> None:
        p = self.station.paths
        problem = self.station.stone_folders_problem()
        text = (f"Plans&nbsp;&nbsp;{_short(p['plan_dir'])}<br>Photos&nbsp;&nbsp;{_short(p['reference_dir'])}<br>"
                f"Excel&nbsp;&nbsp;{_short(p['excel_dir']) if p['excel_dir'] else 'none (optional)'}")
        if problem:
            text += f"<br><span style='color:{COLORS['bad']}'>{problem}</span>"
        self.folders.setText(text)
        self.folders.setToolTip("\n".join(f"{k}: {v}" for k, v in p.items() if k in ("plan_dir", "reference_dir", "excel_dir")))

    def choose_folders(self) -> None:
        p = self.station.paths
        start = str(p["plan_dir"] or p["reference_dir"] or "")
        plan = QFileDialog.getExistingDirectory(
            self, "Folder with the plans (<id>_pulses.csv, overlays, silhouettes)", start)
        if not plan:
            return
        photos = QFileDialog.getExistingDirectory(
            self, "Folder with the stone photos (<id>.jpg); Cancel = same folder as the plans", plan)
        excel = QFileDialog.getExistingDirectory(
            self, "Folder with the Excel datasheets (optional; Cancel = keep as is)", plan)
        try:
            self.station.set_stone_folders(Path(photos or plan), Path(plan), Path(excel) if excel else None)
        except Exception as exc:  # noqa: BLE001 - shown to the operator
            self.station.say(f"Stone folders not saved: {exc}")
        self.rescan()

    def rescan(self) -> None:
        self._show_folders()
        try:
            entries = self.station.discover()
        except Exception as exc:  # noqa: BLE001
            self.station.say(f"Cannot read stone_info: {exc}")
            return
        self.list.clear()
        for e in entries:
            n = f"{e.n_pulses} pulses" if e.n_pulses is not None else ""
            text = f"{'Bego phantom' if e.mode == 'bego' else 'Stone ' + e.stone_id}    {n}"
            if not e.treatable:
                text += f"   ({e.reason})"
            it = QListWidgetItem(text)
            it.setData(Qt.ItemDataRole.UserRole, e.stone_id)
            if not e.treatable:
                it.setForeground(QColor(COLORS["text_faint"]))
            self.list.addItem(it)
        ex = self.station.excel_index
        if ex is not None and ex.errors:
            self.station.say("Excel files not readable: " + "; ".join(f"{k}: {v}" for k, v in ex.errors.items()))

    def _entry(self):
        it = self.list.currentItem()
        if it is None:
            return None
        sid = it.data(Qt.ItemDataRole.UserRole)
        return next((e for e in self.station.entries if e.stone_id == sid), None)

    def _preview(self) -> None:
        e = self._entry()
        if e is None:
            return
        for key in ("annotated", "overlay", "reference"):
            p = e.files.get(key)
            if p is not None and p.is_file():
                self.preview.set_image(QImage(str(p)))
                break
        else:
            self.preview.set_image(None)
        self.info.setText(f"<span style='font-family:Bahnschrift; font-size:18px'>"
                          f"{'Bego phantom' if e.mode == 'bego' else 'Stone ' + e.stone_id}</span><br>"
                          f"{e.reason or 'All files present. Load it to see the plan check.'}")

    def load(self) -> None:
        e = self._entry()
        if e is None:
            return
        if not e.treatable:
            self.station.say(f"Stone {e.stone_id} cannot be treated: {e.reason}")
            return
        try:
            plan = self.station.load_stone(e.stone_id)
        except PlanError as exc:
            self.station.say(f"Plan of {e.stone_id} rejected: {exc}")
            return
        rep = plan.report
        energies = Counter((p.energy_j, p.laser_type, p.tfl_duration) for p in plan.pulses)
        settings = "<br>".join(f"{n} x {en} J {lt or ''} {d or ''}" for (en, lt, d), n in sorted(energies.items(), key=lambda x: str(x)))
        lines = [f"<span style='font-family:Bahnschrift; font-size:18px'>"
                 f"{'Bego phantom' if plan.mode == 'bego' else 'Stone ' + plan.stone_id}</span>"
                 f"<span style='color:{COLORS['text_dim']}'>&nbsp;&nbsp;loaded</span><br>{len(plan.pulses)} pulses, "
                 f"firing order = pulse_id ({plan.pulse_ids[0]} .. {plan.pulse_ids[-1]})",
                 f"Plan transform: A ({plan.transform.ax:.1f}, {plan.transform.ay:.1f}) px, {plan.transform.px_per_mm:.2f} px/mm, "
                 f"rotation {plan.transform.rot_deg:.2f} deg, fit {plan.fit_max_px:.2f} px max",
                 f"Excel datasheet: {plan.excel_path.name if plan.excel_path else 'none matched (laser type and TFL duration unknown)'}",
                 f"<b>Laser settings</b> (set by hand on the laser; the dashboard does not control it):<br>{settings}"]
        if rep.errors:
            lines.append(f"<span style='color:{COLORS['bad']}'>Errors: " + "; ".join(rep.errors) + "</span>")
        if rep.warnings:
            lines.append(f"<span style='color:{COLORS['warn']}'>Warnings: " + "; ".join(rep.warnings) + "</span>")
        self.info.setText("<br>".join(lines))
        self.station.set_prep(operator=self.operator.text(), notes=self.notes.toPlainText())

    def save_prep(self) -> None:
        self.station.set_prep(operator=self.operator.text(), notes=self.notes.toPlainText())
        self.station.say("Preparation saved to the session manifest")
