"""Stone: discover stones in stone_info, validate the plan, match the Excel datasheet, preparation fields."""

from __future__ import annotations

from collections import Counter

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit, QVBoxLayout

from laser_dashboard.core.plan import PlanError
from laser_dashboard.ui.tabs.base import TabBase
from laser_dashboard.ui.widgets.controls import button, group, label, row
from laser_dashboard.ui.widgets.live_view import LiveView


class StoneTab(TabBase):
    title = "Stone"
    purpose = "Choose the stone, validate its plan and record preparation."
    planned = ("Stone list from stone_info", "Plan validation and Excel datasheet", "Preparation fields")

    def build(self) -> None:
        st = self.station
        outer = QHBoxLayout(self)
        left = QVBoxLayout()
        outer.addLayout(left, 0)
        self.list = QListWidget()
        self.list.setMinimumWidth(260)
        self.list.currentItemChanged.connect(lambda *_: self._preview())
        left.addWidget(label(f"Plans: {st.paths['plan_dir']}<br>Photos: {st.paths['reference_dir']}<br>"
                             f"Excel: {st.paths['excel_dir']}"))
        left.addWidget(self.list, 1)
        left.addWidget(row(button("Rescan", self.rescan), button("Load stone", self.load)))

        mid = QVBoxLayout()
        outer.addLayout(mid, 1)
        self.info = label()
        mid.addWidget(group("Plan", self.info))
        self.operator = QLineEdit(self.ctx.settings.session.operator)
        self.notes = QPlainTextEdit()
        self.notes.setPlaceholderText("Preparation notes: water level, stone fixing, height gauge used, ...")
        self.notes.setMaximumHeight(90)
        mid.addWidget(group("Preparation", row(label("Operator", wrap=False), self.operator), self.notes,
                            row(button("Save preparation", self.save_prep))))
        self.preview = LiveView(crosshair=False, placeholder="Select a stone")
        mid.addWidget(self.preview, 1)
        self.rescan()

    def rescan(self) -> None:
        try:
            entries = self.station.discover()
        except Exception as exc:  # noqa: BLE001
            self.station.say(f"Cannot read stone_info: {exc}")
            return
        self.list.clear()
        for e in entries:
            n = f"{e.n_pulses} pulses" if e.n_pulses is not None else ""
            text = f"{'Bego phantom' if e.mode == 'bego' else 'Stone ' + e.stone_id}   {n}"
            if not e.treatable:
                text += f"   ({e.reason})"
            it = QListWidgetItem(text)
            it.setData(Qt.ItemDataRole.UserRole, e.stone_id)
            if not e.treatable:
                it.setForeground(QColor("#8b949e"))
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
        self.info.setText(f"{e.stone_id}: {e.reason or 'files complete'}")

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
        lines = [f"<b>{'Bego phantom' if plan.mode == 'bego' else 'Stone ' + plan.stone_id}</b>: {len(plan.pulses)} pulses, "
                 f"firing order = pulse_id ({plan.pulse_ids[0]} .. {plan.pulse_ids[-1]})",
                 f"Plan transform: A ({plan.transform.ax:.1f}, {plan.transform.ay:.1f}) px, {plan.transform.px_per_mm:.2f} px/mm, "
                 f"rotation {plan.transform.rot_deg:.2f} deg, fit {plan.fit_max_px:.2f} px max",
                 f"Excel datasheet: {plan.excel_path.name if plan.excel_path else 'none matched (laser type and TFL duration unknown)'}",
                 f"<b>Laser settings</b> (set by hand on the laser; the dashboard does not control it):<br>{settings}"]
        if rep.errors:
            lines.append("<span style='color:#f0524f'>Errors: " + "; ".join(rep.errors) + "</span>")
        if rep.warnings:
            lines.append("<span style='color:#d29922'>Warnings: " + "; ".join(rep.warnings) + "</span>")
        self.info.setText("<br>".join(lines))
        self.station.set_prep(operator=self.operator.text(), notes=self.notes.toPlainText())

    def save_prep(self) -> None:
        self.station.set_prep(operator=self.operator.text(), notes=self.notes.toPlainText())
        self.station.say("Preparation saved to the session manifest")
