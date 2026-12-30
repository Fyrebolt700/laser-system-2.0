"""Treat: one pulse at a time. The CNC puts the fiber on the target and touches; the operator fires with the
foot pedal (the dashboard is not connected to the laser) and presses Next."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFrame, QLineEdit, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from laser_dashboard.ui.tabs.base import TabBase, busy_guard
from laser_dashboard.ui.theme import COLORS, DISPLAY, OUTCOME, OVERLAY, SIZES
from laser_dashboard.ui.widgets.controls import PulseTrack, button, group, label, row, side_column, tab_layout
from laser_dashboard.ui.widgets.motion_panel import MotionPanel
from laser_dashboard.ui.widgets.live_view import LiveView, Marker

CHECKS_HELP = """<b>Crater check</b>: like Correct from crater (above), but it only measures how far the crater is
from its target and changes nothing.<br>
<b>Drift check</b>: the camera goes back to where the registration picture was taken and compares the two
pictures. It measures whether the stone moved. <b>Apply drift</b> shifts the targets by that much."""

CRATER_ZOOM = 5.0  # start zoom for clicking a crater: about 4 mm of stone across the view


class TreatTab(TabBase):
    title = "Treat"
    purpose = "Move to each pulse, touch, fire with the pedal, Next."
    planned = ("Pulse card with laser settings", "Next / Previous / Skip / Go to", "Drift and first-crater checks")

    def build(self) -> None:
        st = self.station
        outer = tab_layout(self)
        left = side_column(outer, 440)

        # how this run is done: the setting the laser is on now, and ink mode
        self.laser = QComboBox()
        self.laser.setToolTip("Choose what the laser is set to: only the pulses with that setting are visited")
        self.laser.setMinimumWidth(270)
        self.laser.activated.connect(lambda i: st.set_laser_filter(self.laser.itemData(i)))
        self.ink = QCheckBox("Ink mode: lift between pulses")
        self.ink.setToolTip("Next, Previous, Skip and Go to lift the fiber this far above the stone before they move, "
                            "so you can put ink on its tip")
        self.ink_lift = QDoubleSpinBox()
        self.ink_lift.setRange(self.ctx.settings.motion.clearance_mm, 40.0)
        self.ink_lift.setDecimals(1)
        self.ink_lift.setSuffix(" mm")
        self.ink_lift.setValue(st.ink_lift_mm)
        self.ink_lift.setKeyboardTracking(False)
        self.ink.toggled.connect(lambda on: st.set_ink(on, self.ink_lift.value()))
        self.ink_lift.valueChanged.connect(lambda mm: st.set_ink(self.ink.isChecked(), mm))
        left.addWidget(group("Treatment options", row(label("Laser is set to", wrap=False), self.laser),
                             row(self.ink, self.ink_lift)))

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

        b_next = button("Next (fired)", self._next, "Space or Right arrow. Marks this pulse fired and moves to the next one", kind="Primary")
        b_prev = button("Previous", st.previous_pulse, "Left arrow. Back to the pulse before (done pulses too)")
        b_skip = button("Skip", lambda: st.skip_pulse(self.note.text()), "Leave this pulse unfired and move on")
        b_next.setMinimumHeight(48)
        left.addWidget(b_next)
        left.addWidget(row(b_prev, b_skip))
        b_correct = button("Correct from crater", lambda: self._look_crater(correct=True),
                           "After firing: the camera goes to the crater, you click its centre, and the fiber aim is "
                           "corrected by how far it was off, for the remaining pulses and the next stones")
        self.b_undo = button("Undo correction", st.undo_correction, "Take the last correction back", kind="Quiet")
        left.addWidget(row(b_correct, self.b_undo))
        self.fired_again = QCheckBox("Fired again on this (already done) pulse")
        self.note = QLineEdit()
        self.note.setPlaceholderText("Note for this pulse (optional)")
        left.addWidget(self.fired_again)
        left.addWidget(self.note)

        b_go = button("Go (move + touch)", st.go_current, "Move the fiber to the current pulse and touch")
        b_view = button("Camera view", self._view, "Look at the current pulse with the camera")
        self.goto = QSpinBox()
        self.goto.setRange(0, 100000)
        self.goto.setPrefix("# ")
        b_goto = button("Go to", lambda: st.goto_pulse(self.goto.value()), "Go to the pulse with this number")
        left.addWidget(group("Move", row(b_go, b_view), row(self.goto, b_goto)))

        self.motion_panel = MotionPanel(self.ctx, st)
        left.addWidget(self.motion_panel.tool_box)

        b_crater = button("Crater check", lambda: self._look_crater(correct=False), "Look at a fired crater and click its centre. Only measures", kind="Quiet")
        b_drift = button("Drift check", lambda: st.drift_check(), "Has the stone moved since registration?", kind="Quiet")
        b_apply = button("Apply drift", self._apply_drift, "Correct the targets by the measured drift", kind="Quiet")
        checks = group("Checks (optional)", row(b_crater), row(b_drift, b_apply), label(CHECKS_HELP, name="Help"))

        b_start = button("Start", lambda: st.start_treatment() and self.refresh(), "Start treating the registered stone, or go on where it stopped")
        b_resume = button("Resume from session...", self._resume, "Continue an interrupted run", kind="Quiet")
        run_rows = [row(b_start, b_resume),
                    row(button("Finish", st.finish_treatment, "End the run and write the records", kind="Quiet"),
                        button("Cancel routine", st.cancel, "Stop the routine that is running", kind="Quiet"))]
        if st.bench is not None:
            run_rows.append(row(button("Press pedal (simulator)", st.sim_fire, kind="Sim")))
        b_swap = button("Next stone", st.next_stone, "End this stone: the fiber goes up, the camera back over the spot, and the "
                        "Stone tab opens. The fiber offset stays")
        run_rows.append(row(b_swap, button("Start over", st.start_over, "Forget which pulses of this stone are done and begin again "
                                           "(asks first)", kind="Quiet")))
        self.b_out = button("Take stone out", st.take_stone_out, "To test pulses on Bego or check something: the fiber goes up, the plan and "
                            "the fired pulses of this stone are kept")
        self.b_back = button("Stone is back", st.put_stone_back, "The stone lies in the tank again (in any direction): load it, set it up, "
                             "Accept, and its run goes on")
        run_rows.append(row(self.b_out, self.b_back))
        left.addWidget(group("Run", *run_rows))
        left.addWidget(self.motion_panel)
        left.addWidget(checks)
        left.addStretch(1)
        busy_guard(st, b_go, b_next, b_prev, b_skip, b_goto, b_view, b_crater, b_correct, b_drift, b_start, b_swap, self.b_out, self.b_back, self.laser)
        st.routineChanged.connect(self._routine)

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
        self.view = LiveView(placeholder="Microscope not open", zoomable=True)
        self.view.clicked.connect(self._clicked)
        right.addWidget(self.view, 3)
        right.addWidget(self.table, 2)

        # Space or Right = Next and Left = Previous, only while this tab is shown. Buttons here take no keyboard focus, so Space can never
        # click Skip or Go by accident; the shortcut goes through the Next button, so it obeys the busy guard.
        for b in (*self.findChildren(QPushButton), self.laser, self.ink):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)  # a click beside a text box gives the keys back to the page
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.b_next, self.b_prev = b_next, b_prev
        for key, b in ((Qt.Key.Key_Space, b_next), (Qt.Key.Key_Right, b_next), (Qt.Key.Key_Left, b_prev)):
            sc = QShortcut(QKeySequence(key), self)
            sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            sc.setAutoRepeat(False)
            sc.activated.connect(lambda b=b: self._press(b))
        self.crater_mode = False
        self.crater_correct = False
        self.last_drift = None

        st.frameReady.connect(self._frame)
        st.treatChanged.connect(self.refresh)
        st.registrationChanged.connect(self.refresh)
        self.refresh()

    # ------------------------------------------------------------------ actions
    def on_shown(self) -> None:
        QTimer.singleShot(0, self._take_keys)

    def _take_keys(self) -> None:
        """So the arrow keys and Space work at once, unless something on this tab is already being used."""
        w = QApplication.focusWidget()
        if self.isVisible() and (w is None or not self.isAncestorOf(w)):
            self.setFocus()

    def _press(self, b: QPushButton) -> None:
        if b.isEnabled() and self.isVisible():
            b.click()

    def _routine(self, busy: bool, _name: str) -> None:
        if busy and self.crater_mode:  # the stage moves on without a crater click: show the live image again
            self._end_crater_click()

    def _end_crater_click(self) -> None:
        self.crater_mode = False
        self.view.frozen = False
        self.view.set_caption("")
        self.view.reset_view()

    def _next(self) -> None:
        self.station.next_pulse(self.fired_again.isChecked(), self.note.text())
        self.fired_again.setChecked(False)
        self.note.clear()

    def _resume(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Session folder to resume", str(self.station.paths["sessions_dir"]))
        if folder:
            self.station.start_treatment(Path(folder))

    def _view(self) -> None:
        self.station.view_pulse(done=self._show_view)

    def _show_view(self, o) -> None:
        if o.ok:
            self.view.frozen = False
            self.view.set_frame(o.result.frame.image)

    def _look_crater(self, correct: bool) -> None:
        """Camera to the last fired crater, frozen and zoomed in on where it should be; the next click measures it."""
        def done(o):
            if o.ok:
                self.crater_mode = True
                self.view.frozen = False
                self.view.set_frame(o.result.frame.image)
                self.view.frozen = True
                self.view.set_markers([])
                self.view.reset_view()
                self.view.zoom_at(self.view.width() / 2, self.view.height() / 2, CRATER_ZOOM)
                self.view.set_caption(f"Click the centre of the crater of pulse {self._crater_pid} (the crosshair is where "
                                      "it should be). Scroll to zoom, drag to pan")
        self.crater_correct = correct
        self._crater_pid = self.station.view_crater(done)

    def _clicked(self, u: float, v: float) -> None:
        if not self.crater_mode:
            return
        self._end_crater_click()
        self.station.crater_click(self._crater_pid, (u, v), self.crater_correct)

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
                color = OVERLAY[oc] if t.run.is_active(i) else COLORS["text_faint"]
                marks.append(Marker(u, v, str(i), color, crater / 2 * s, False, i == t.run.current))
        self.view.set_markers(marks)

    def _set_banner(self, lines: list[str], blocking: bool) -> None:
        self.banner.setText("<br>".join(lines))
        self.banner.setVisible(bool(lines))
        level = "bad" if blocking else "warn"
        if self.banner.property("level") != level:
            self.banner.setProperty("level", level)
            self.banner.style().unpolish(self.banner)
            self.banner.style().polish(self.banner)

    def _refresh_options(self) -> None:
        st = self.station
        want = [("All settings", None)] + [(f"{name}   ({left} of {n} left)", key) for key, name, n, left in st.laser_settings()]
        if want != [(self.laser.itemText(i), self.laser.itemData(i)) for i in range(self.laser.count())]:
            self.laser.clear()
            for text, key in want:
                self.laser.addItem(text, key)
        self.laser.setCurrentIndex(next((i for i, (_, key) in enumerate(want) if key == st.laser_filter), 0))

    def refresh(self) -> None:
        st = self.station
        t = st.treat
        self._refresh_options()
        self.b_undo.setVisible(bool(st.offset_undo))
        self.b_back.setVisible(st.stone_out is not None)
        self.b_out.setVisible(st.stone_out is None)
        if t is None:
            ready = ("Ready: press Start." if (st.plan and st.result and st.cs) else
                     "Load a stone, set up the camera and accept a registration first.")
            self.card.setText(f"<span style='font-family:{DISPLAY}; font-size:22px'>No treatment running</span>")
            c = st.saved_counts()
            if c:
                ready = f"Stone {st.plan.stone_id}: {c['done']} done, {c['skipped']} skipped, {c['pending']} pending, kept. " + (
                    "Press Start to go on." if st.result and st.cs else "It goes on after you accept its registration.")
            if st.stone_out is not None:
                ready += f"<br>Stone {st.stone_out.stone_id} is out. When it is in the tank again, press Stone is back."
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
            left = len(t.run.pending(active_only=False))
            head = f"{st.laser_filter_label()} finished" if left and st.laser_filter is not None else "Finished"
            self.card.setText(f"<span style='font-family:{DISPLAY}; font-size:30px'>{head}</span>")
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
                lines.append(f"touched at Z {pr.z_touch:.3f}, now {pr.z_final - pr.z_touch:.2f} mm higher, "
                             f"load {pr.backoff_load_g - pr.baseline_g:+.2f} g")
            elif visit:
                lines.append(visit.message)
            lines.append(f"{st.fiber} fiber: rises {st.lifts[st.fiber]:.2f} mm after the touch")
            if visit and visit.parallax_mm:
                lines.append(f"parallax correction {visit.parallax_mm:.3f} mm")
            lines.append(f"{c['done']} done, {c['skipped']} skipped, {c['pending']} pending"
                         + (f" ({len(t.run.pending())} with {st.laser_filter_label()})" if st.laser_filter is not None else ""))
            if t.crater_corrected is not None:
                lines.append(f"fiber aim corrected by {t.crater_corrected[1]:.3f} mm from the crater of pulse {t.crater_corrected[0]}")
            self.detail.setText("<br>".join(lines))
        warn, blocking = [], False
        if cur is not None and not t.run.is_active(cur):
            warn.append(f"Pulse {cur} needs {st.plan.pulse(cur).setting_label()}, not {st.laser_filter_label()}. "
                        "Set the laser before firing.")
        elif cur is not None and st.laser_filter is None and t.run.index(cur) > 0:
            prev = ids[t.run.index(cur) - 1]
            if t.settings_changed(prev, cur):
                warn.append(f"Laser settings change from pulse {prev}. Set the laser before firing.")
        if st.plan and not st.plan.excel_path and st.plan.mode != "bego":
            warn.append("No Excel datasheet: laser type and TFL duration unknown. Check the treatment sheet.")
        if t.drift_blocked:
            over = t.drift_key() in t.overrides
            warn.append(f"Stone moved {t.last_drift_mm:.3f} mm. "
                        + ("Continuing by your override." if over else "Register again, or press Next / Go to override."))
            blocking = not over
        elif t.last_drift_mm is not None:
            warn.append(f"Last drift {t.last_drift_mm:.3f} mm.")
        if t.crater_error is not None:
            over = t.crater_key() in t.overrides
            warn.append(f"Crater {t.crater_error:.3f} mm from its target."
                        + ("" if not t.crater_blocked else " Continuing by your override." if over else
                           " Too far: press Correct from crater, or press Next / Go to override."))
            blocking = blocking or (t.crater_blocked and not over)
        elif t.crater_check_needed and t.crater_corrected is None and "crater_unchecked" not in t.overrides:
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
                it.setForeground(QColor(OUTCOME[rec.outcome.value] if t.run.is_active(i) else COLORS["text_faint"]))
                if i == cur:
                    it.setBackground(current_bg)
                self.table.setItem(r, col, it)
        if cur is not None:
            self.table.scrollToItem(self.table.item(t.run.index(cur), 0), QTableWidget.ScrollHint.PositionAtCenter)
