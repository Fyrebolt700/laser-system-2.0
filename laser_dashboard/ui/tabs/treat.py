"""Treat: one pulse at a time. The CNC puts the fiber on the target and touches; the operator fires with the
foot pedal (the dashboard is not connected to the laser) and presses Next."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox, QFileDialog, QHBoxLayout, QLineEdit, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem,
    QVBoxLayout,
)

from laser_dashboard.ui.tabs.base import TabBase, busy_guard
from laser_dashboard.ui.widgets.controls import button, group, label, row
from laser_dashboard.ui.widgets.live_view import LiveView, Marker

OUTCOME_COLOR = {"done": "#3fb950", "skipped": "#d29922", "pending": "#c9d1d9"}


class TreatTab(TabBase):
    title = "Treat"
    purpose = "Move to each pulse, touch, fire with the pedal, Next."
    planned = ("Pulse card with laser settings", "Next / Previous / Skip / Go to", "Drift and first-crater checks")

    def build(self) -> None:
        st = self.station
        outer = QHBoxLayout(self)
        left = QVBoxLayout()
        outer.addLayout(left, 0)

        self.card = label(name="PulseCard")
        self.card.setMinimumWidth(380)
        self.card.setMinimumHeight(190)
        self.banner = label(name="Banner")
        left.addWidget(self.banner)
        left.addWidget(group("Current pulse", self.card))

        b_start = button("Start", lambda: st.start_treatment() and self.refresh())
        b_resume = button("Resume from session...", self._resume)
        left.addWidget(row(b_start, b_resume))
        self.fired_again = QCheckBox("Fired again on this (already done) pulse")
        self.note = QLineEdit()
        self.note.setPlaceholderText("note for this pulse (optional)")
        b_go = button("Go (move + touch)", st.go_current)
        b_next = button("NEXT  (fired)", self._next)
        b_next.setObjectName("Primary")
        b_prev = button("Previous", st.previous_pulse)
        b_skip = button("Skip", lambda: st.skip_pulse(self.note.text()))
        self.goto = QSpinBox()
        self.goto.setRange(0, 100000)
        b_goto = button("Go to #", lambda: st.goto_pulse(self.goto.value()))
        left.addWidget(row(b_next, b_prev, b_skip))
        left.addWidget(row(b_go, self.goto, b_goto))
        left.addWidget(self.fired_again)
        left.addWidget(self.note)
        b_view = button("Camera view of pulse", lambda: st.view_pulse(done=self._show_view))
        b_crater = button("Look at crater (check)", self._look_crater)
        b_drift = button("Drift check", lambda: st.drift_check())
        b_apply = button("Apply drift", self._apply_drift)
        left.addWidget(row(b_view, b_crater))
        left.addWidget(row(b_drift, b_apply, button("Finish", st.finish_treatment)))
        if st.bench is not None:
            left.addWidget(row(button("(sim) press pedal", st.sim_fire)))
        left.addWidget(row(button("Cancel routine", st.cancel)))
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Pulse", "Outcome", "Visits", "Energy J", "Laser"])
        self.table.verticalHeader().setVisible(False)
        self.table.cellDoubleClicked.connect(lambda r, c: st.goto_pulse(int(self.table.item(r, 0).text())))
        left.addStretch(1)
        busy_guard(st, b_go, b_next, b_prev, b_skip, b_goto, b_view, b_crater, b_drift, b_start)

        right = QVBoxLayout()
        outer.addLayout(right, 1)
        self.view = LiveView(placeholder="Microscope not open")
        self.view.clicked.connect(self._clicked)
        right.addWidget(self.view, 3)
        right.addWidget(self.table, 2)

        # Space = Next, only while this tab is shown. Buttons here take no keyboard focus, so Space can never
        # click Skip or Go by accident; the shortcut goes through the Next button, so it obeys the busy guard.
        for b in self.findChildren(QPushButton):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.b_next = b_next
        b_next.setToolTip("Space")
        next_key = QShortcut(QKeySequence(Qt.Key.Key_Space), self)
        next_key.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        next_key.setAutoRepeat(False)
        next_key.activated.connect(self._next_key)
        self.crater_mode = False
        self.last_drift = None

        st.frameReady.connect(self._frame)
        st.treatChanged.connect(self.refresh)
        st.registrationChanged.connect(self.refresh)
        self.refresh()

    # ------------------------------------------------------------------ actions
    def _next_key(self) -> None:
        if self.b_next.isEnabled() and self.isVisible():
            self.b_next.click()

    def _next(self) -> None:
        self.station.next_pulse(self.fired_again.isChecked(), self.note.text())
        self.fired_again.setChecked(False)
        self.note.clear()

    def _resume(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Session folder to resume", str(self.station.paths["sessions_dir"]))
        if folder:
            self.station.start_treatment(Path(folder))

    def _show_view(self, o) -> None:
        if o.ok:
            self.view.frozen = False
            self.view.set_frame(o.result.frame.image)

    def _look_crater(self) -> None:
        def done(o):
            if o.ok:
                self.crater_mode = True
                self.view.frozen = False
                self.view.set_frame(o.result.frame.image)
                self.view.frozen = True
                self.view.set_caption("Click the centre of the crater (the crosshair is the planned point)")
        t = self.station.treat
        if t is None:
            return
        done_ids = [i for i in t.run.pulse_ids if t.run.records[i].outcome.value == "done"]
        if not done_ids:
            self.station.say("No pulse is done yet")
            return
        self._crater_pid = done_ids[0] if t.crater_error is None else (t.run.current or done_ids[-1])
        self.station.view_pulse(self._crater_pid, done)

    def _clicked(self, u: float, v: float) -> None:
        if not self.crater_mode:
            return
        self.crater_mode = False
        self.view.frozen = False
        self.view.set_caption("")
        self.station.crater_click(self._crater_pid, (u, v))

    def _apply_drift(self) -> None:
        self.station.apply_drift()

    # ------------------------------------------------------------------ display
    def _frame(self, f) -> None:
        if not self.isVisible() or self.view.frozen:
            return
        self.view.set_frame(f.image)
        st = self.station
        t = st.treat
        pose = st.motion.pose()
        if t is None or pose is None or st.cs is None:
            self.view.set_markers([])
            return
        cam_t = {i: t.camera_target(i) for i in t.run.pulse_ids} if t.result.fiber_targets else {}
        px = st.project_targets(pose, cam_t)
        s = st.cs.scale(pose.z - st.cs.z_surface)
        marks = []
        for i, (u, v) in px.items():
            if -50 < u < 690 and -50 < v < 530:
                oc = t.run.records[i].outcome.value
                crater = st.plan.pulse(i).crater_mm or 0.3
                marks.append(Marker(u, v, str(i), OUTCOME_COLOR[oc], crater / 2 * s, False, i == t.run.current))
        self.view.set_markers(marks)

    def refresh(self) -> None:
        st = self.station
        t = st.treat
        if t is None:
            ready = "ready to start" if (st.plan and st.result and st.cs) else "load a stone, set up the camera and accept a registration"
            self.card.setText(f"No treatment running ({ready})")
            self.banner.setText("")
            self.table.setRowCount(0)
            return
        cur = t.run.current
        c = t.run.counts()
        if cur is None:
            self.card.setText(f"<b>Finished</b>: {c['done']} done, {c['skipped']} skipped, {c['pending']} pending")
        else:
            p = st.plan.pulse(cur)
            rec = t.run.records[cur]
            idx = t.run.index(cur) + 1
            visit = t.last_visit if (t.last_visit and t.last_visit.pulse_id == cur) else None
            touch = ""
            if visit and visit.probe and visit.probe.touched:
                pr = visit.probe
                touch = (f"<br>touched at Z {pr.z_touch:.3f}, holding Z {pr.z_final:.3f} "
                         f"(load {pr.backoff_load_g - pr.baseline_g:+.2f} g)")
            elif visit:
                touch = f"<br>{visit.message}"
            par = f"<br>parallax correction {visit.parallax_mm:.3f} mm" if visit and visit.parallax_mm else ""
            self.card.setText(
                f"<span style='font-size:28pt'><b>Pulse {cur}</b></span>  ({idx} of {len(t.run.pulse_ids)})<br>"
                f"<span style='font-size:16pt'>{p.energy_j if p.energy_j is not None else '?'} J  "
                f"{p.laser_type or ''} {p.tfl_duration or ''}</span><br>"
                f"state {t.state[cur].value}, outcome {rec.outcome.value}, visits {rec.visits}"
                f"{', fired again ' + str(rec.fired_again) if rec.fired_again else ''}{touch}{par}<br>"
                f"done {c['done']}, skipped {c['skipped']}, pending {c['pending']}")
        warn = []
        if cur is not None and t.run.index(cur) > 0:
            prev = t.run.pulse_ids[t.run.index(cur) - 1]
            if t.settings_changed(prev, cur):
                warn.append(f"LASER SETTINGS CHANGE from pulse {prev}: set the laser before firing")
        if st.plan and not st.plan.excel_path and st.plan.mode != "bego":
            warn.append("No Excel datasheet: laser type and TFL duration unknown, check the treatment sheet")
        if t.drift_blocked:
            warn.append(f"STONE MOVED {t.last_drift_mm:.3f} mm: re-register")
        elif t.last_drift_mm is not None:
            warn.append(f"last drift {t.last_drift_mm:.3f} mm")
        if t.crater_error is not None:
            warn.append(f"first crater {t.crater_error:.3f} mm from target" + (" BLOCKED" if t.crater_blocked else ""))
        elif t.crater_check_needed:
            warn.append("first-crater check required after the first pulse")
        self.banner.setText("<br>".join(warn))
        self.table.setRowCount(len(t.run.pulse_ids))
        for r, i in enumerate(t.run.pulse_ids):
            rec = t.run.records[i]
            p = st.plan.pulse(i)
            vals = [str(i), rec.outcome.value, str(rec.visits), "" if p.energy_j is None else f"{p.energy_j:g}",
                    f"{p.laser_type or ''} {p.tfl_duration or ''}".strip()]
            for col, v in enumerate(vals):
                it = QTableWidgetItem(v)
                it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
                it.setForeground(QColor(OUTCOME_COLOR[rec.outcome.value]))
                if i == cur:
                    it.setBackground(QColor("#1f6feb"))
                self.table.setItem(r, col, it)
