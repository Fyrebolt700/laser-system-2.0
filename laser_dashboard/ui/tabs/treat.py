"""Treat: one pulse at a time. The CNC puts the fiber on the target and touches; the operator fires with the
foot pedal (the dashboard is not connected to the laser) and presses Next."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox, QFileDialog, QFrame, QLineEdit, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from laser_dashboard.ui.tabs.base import TabBase, busy_guard
from laser_dashboard.ui.theme import COLORS, DISPLAY, OUTCOME, OVERLAY, SIZES
from laser_dashboard.ui.widgets.controls import PulseTrack, button, group, label, row, side_column, tab_layout
from laser_dashboard.ui.widgets.motion_panel import MotionPanel
from laser_dashboard.ui.widgets.live_view import LiveView, Marker


class TreatTab(TabBase):
    title = "Treat"
    purpose = "Move to each pulse, touch, fire with the pedal, Next."
    planned = ("Pulse card with laser settings", "Next / Previous / Skip / Go to", "Drift and first-crater checks")

    def build(self) -> None:
        st = self.station
        outer = tab_layout(self)
        left = side_column(outer, 440)

        # the readout: the one big element on this screen
        self.readout = QFrame()
        self.readout.setObjectName("Readout")
        rl = QVBoxLayout(self.readout)
        rl.setContentsMargins(16, 12, 16, 14)
        rl.setSpacing(6)
        self.card = label(name="PulseCard")
        self.card.setTextFormat(Qt.TextFormat.RichText)
        self.detail = label(name="Caption")
        self.track = PulseTrack()
        rl.addWidget(self.card)
        rl.addWidget(self.track)
        rl.addWidget(self.detail)
        left.addWidget(self.readout)
        self.banner = label(name="Banner")
        left.addWidget(self.banner)

        b_next = button("Next (fired)", self._next, "Space. Marks this pulse fired and moves to the next one", kind="Primary")
        b_prev = button("Previous", st.previous_pulse, "Back to the pulse before (done pulses too)")
        b_skip = button("Skip", lambda: st.skip_pulse(self.note.text()), "Leave this pulse unfired and move on")
        b_next.setMinimumHeight(48)
        left.addWidget(b_next)
        left.addWidget(row(b_prev, b_skip))
        self.fired_again = QCheckBox("Fired again on this (already done) pulse")
        self.note = QLineEdit()
        self.note.setPlaceholderText("Note for this pulse (optional)")
        left.addWidget(self.fired_again)
        left.addWidget(self.note)

        b_go = button("Go (move + touch)", st.go_current, "Move the fiber to the current pulse and touch")
        self.goto = QSpinBox()
        self.goto.setRange(0, 100000)
        self.goto.setPrefix("# ")
        b_goto = button("Go to", lambda: st.goto_pulse(self.goto.value()), "Go to the pulse with this number")
        left.addWidget(group("Move", row(b_go), row(self.goto, b_goto)))

        b_view = button("Camera view", lambda: st.view_pulse(done=self._show_view), "Look at the current pulse with the camera",
                        kind="Quiet")
        b_crater = button("Crater check", self._look_crater, "Look at a fired crater and click its centre", kind="Quiet")
        b_drift = button("Drift check", lambda: st.drift_check(), "Has the stone moved since registration?", kind="Quiet")
        b_apply = button("Apply drift", self._apply_drift, "Correct the targets by the measured drift", kind="Quiet")
        left.addWidget(group("Checks", row(b_view, b_crater), row(b_drift, b_apply)))

        b_start = button("Start", lambda: st.start_treatment() and self.refresh(), "Start treating the registered stone")
        b_resume = button("Resume from session...", self._resume, "Continue an interrupted run", kind="Quiet")
        run_rows = [row(b_start, b_resume),
                    row(button("Finish", st.finish_treatment, "End the run and write the records", kind="Quiet"),
                        button("Cancel routine", st.cancel, "Stop the routine that is running", kind="Quiet"))]
        if st.bench is not None:
            run_rows.append(row(button("Press pedal (simulator)", st.sim_fire, kind="Sim")))
        left.addWidget(group("Run", *run_rows))
        self.motion_panel = MotionPanel(self.ctx, st)
        left.addWidget(self.motion_panel)
        left.addStretch(1)
        busy_guard(st, b_go, b_next, b_prev, b_skip, b_goto, b_view, b_crater, b_drift, b_start)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Pulse", "Outcome", "Visits", "Energy (J)", "Laser"])
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        hh = self.table.horizontalHeader()
        hh.setStretchLastSection(True)
        hh.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.table.setToolTip("Double-click a row to go to that pulse")
        self.table.cellDoubleClicked.connect(lambda r, c: st.goto_pulse(int(self.table.item(r, 0).text())))

        right = QVBoxLayout()
        right.setSpacing(10)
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
                marks.append(Marker(u, v, str(i), OVERLAY[oc], crater / 2 * s, False, i == t.run.current))
        self.view.set_markers(marks)

    def _set_banner(self, lines: list[str], blocking: bool) -> None:
        self.banner.setText("<br>".join(lines))
        self.banner.setVisible(bool(lines))
        level = "bad" if blocking else "warn"
        if self.banner.property("level") != level:
            self.banner.setProperty("level", level)
            self.banner.style().unpolish(self.banner)
            self.banner.style().polish(self.banner)

    def refresh(self) -> None:
        st = self.station
        t = st.treat
        if t is None:
            ready = ("Ready: press Start." if (st.plan and st.result and st.cs) else
                     "Load a stone, set up the camera and accept a registration first.")
            self.card.setText(f"<span style='font-family:{DISPLAY}; font-size:22px'>No treatment running</span>")
            self.detail.setText(ready)
            self.track.set_run([], None)
            self._set_banner([], False)
            self.table.setRowCount(0)
            return
        cur = t.run.current
        c = t.run.counts()
        ids = t.run.pulse_ids
        self.track.set_run([t.run.records[i].outcome.value for i in ids], t.run.index(cur) if cur is not None else None)
        dim = COLORS["text_dim"]
        if cur is None:
            self.card.setText(f"<span style='font-family:{DISPLAY}; font-size:30px'>Finished</span>")
            self.detail.setText(f"{c['done']} done, {c['skipped']} skipped, {c['pending']} pending")
        else:
            p = st.plan.pulse(cur)
            rec = t.run.records[cur]
            idx = t.run.index(cur) + 1
            visit = t.last_visit if (t.last_visit and t.last_visit.pulse_id == cur) else None
            energy = f"{p.energy_j:g} J" if p.energy_j is not None else "energy ?"
            laser = " ".join(x for x in (p.laser_type, p.tfl_duration) if x)
            self.card.setText(
                f"<span style='font-family:{DISPLAY}; font-size:{SIZES['readout_px']}px'>{cur}</span>"
                f"<span style='font-family:{DISPLAY}; font-size:16px; color:{dim}'>&nbsp;&nbsp;pulse {idx} of {len(ids)}</span>"
                f"<br><span style='font-family:{DISPLAY}; font-size:22px'>{energy}</span>"
                + (f"<span style='font-size:14px; color:{dim}'>&nbsp;&nbsp;{laser}</span>" if laser else ""))
            lines = [f"{t.state[cur].value.lower()}, {rec.outcome.value}, visit {rec.visits}"
                     + (f", fired again {rec.fired_again}" if rec.fired_again else "")]
            if visit and visit.probe and visit.probe.touched:
                pr = visit.probe
                lines.append(f"touched at Z {pr.z_touch:.3f}, holding {pr.z_final:.3f} mm, "
                             f"load {pr.backoff_load_g - pr.baseline_g:+.2f} g")
            elif visit:
                lines.append(visit.message)
            if visit and visit.parallax_mm:
                lines.append(f"parallax correction {visit.parallax_mm:.3f} mm")
            lines.append(f"{c['done']} done, {c['skipped']} skipped, {c['pending']} pending")
            self.detail.setText("<br>".join(lines))
        warn, blocking = [], False
        if cur is not None and t.run.index(cur) > 0:
            prev = ids[t.run.index(cur) - 1]
            if t.settings_changed(prev, cur):
                warn.append(f"Laser settings change from pulse {prev}. Set the laser before firing.")
        if st.plan and not st.plan.excel_path and st.plan.mode != "bego":
            warn.append("No Excel datasheet: laser type and TFL duration unknown. Check the treatment sheet.")
        if t.drift_blocked:
            warn.append(f"Stone moved {t.last_drift_mm:.3f} mm. Register again before continuing.")
            blocking = True
        elif t.last_drift_mm is not None:
            warn.append(f"Last drift {t.last_drift_mm:.3f} mm.")
        if t.crater_error is not None:
            warn.append(f"First crater {t.crater_error:.3f} mm from its target"
                        + (". Treatment is blocked." if t.crater_blocked else "."))
            blocking = blocking or t.crater_blocked
        elif t.crater_check_needed:
            warn.append("First-crater check needed after the first pulse.")
        self._set_banner(warn, blocking)
        self.table.setRowCount(len(ids))
        current_bg = QColor(COLORS["optic_dim"])
        for r, i in enumerate(ids):
            rec = t.run.records[i]
            p = st.plan.pulse(i)
            vals = [str(i), rec.outcome.value, str(rec.visits), "" if p.energy_j is None else f"{p.energy_j:g}",
                    f"{p.laser_type or ''} {p.tfl_duration or ''}".strip()]
            for col, v in enumerate(vals):
                it = QTableWidgetItem(v)
                it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
                it.setForeground(QColor(OUTCOME[rec.outcome.value]))
                if i == cur:
                    it.setBackground(current_bg)
                self.table.setItem(r, col, it)
        if cur is not None:
            self.table.scrollToItem(self.table.item(t.run.index(cur), 0), QTableWidget.ScrollHint.PositionAtCenter)
