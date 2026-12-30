"""Calibration: machine-level records (load-cell scale, fiber offset) and the per-stone camera setup."""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QCheckBox, QComboBox, QDoubleSpinBox, QListWidget, QTabWidget, QVBoxLayout, QWidget

from laser_dashboard.application.lift_test import MAX_LIFT_MM
from laser_dashboard.core import calibration as calib
from laser_dashboard.ui.tabs.base import TabBase, busy_guard
from laser_dashboard.ui.widgets.controls import button, group, label, row, side_column, tab_layout
from laser_dashboard.ui.widgets.live_view import LiveView
from laser_dashboard.ui.widgets.motion_panel import MotionPanel

STONE_AUTO = """Load the stone first (Stone tab). Put the crosshair on it and lower the carriage to within 5 mm of it,
then press <b>Set up stone</b>. It finds the surface, goes to the focus height, checks that the camera scale of the
last stone still holds (measures it only when it does not), takes the picture and registers. You only check the drawing and press Accept. <b>Do not turn the focus</b> between
stones: the camera always stands at the same height above the stone."""

STONE_STEPS = """The same by hand, one step at a time, for the first stone of the day (focus) or when something fails.<br>
1. Jog the crosshair onto the stone and lower the carriage to within 5 mm of it. Press <b>Find surface</b>:
the fiber goes to the crosshair point, touches, and the camera comes back.<br>
2. Press <b>Go to focus height</b> (fiber 0.25 mm above the surface) and focus the microscope. Watch the sharpness number.<br>
3. Press <b>Check last scale</b>: one move shows whether the scale of the last stone still holds. Only if not (or after
you turned the focus or the zoom), press <b>Measure geometry</b>: the CNC moves the camera by known steps; image shifts give the scale, axes and parallax.<br>
The result is saved and used for registration and treatment of this stone."""

OFFSET_STEPS = """<b>Not needed between stones.</b> The default offset stays in use. Measure again only when the fiber was
changed, cleaved, bumped or mounted again (or on a new machine, before any stone). Use a flat test piece at stone height, never the stone.<br>
1. <b>Look at the machine</b> and jog so the <b>fiber</b> is over a clean spot of the test piece, a few mm
above it. Press <b>Touch here</b>: the fiber makes a 0.5 mm move back and forth (so it arrives like in the
treatment, which takes up the slack of the screws) and goes down where it was.<br>
2. <b>Fire one shot</b> with the foot pedal.<br>
3. Press <b>Camera to mark</b>: the camera goes where the best offset so far says the crater is. The first
time the crater may be far off-centre or out of view: jog to find it, or type a rough offset below.<br>
4. <b>Click the crater</b>: it moves under the crosshair. Click again until it is centred, then press
<b>Crosshair is on the crater</b>. If you jogged instead, the camera first comes back to the spot like in the
treatment and you check it again.<br>
After the first mark the offset is already close: for marks 2 and 3 put the crosshair on a clean spot and
press <b>Fiber mode</b> (below) before Touch here. <b>Save offset</b> after 3 marks.<br>
On the stone, <b>Correct from crater</b> (Treat) then takes out what is left."""


LIFT_STEPS = """After every touch the fiber rises a little, so that it still touches the stone but is not bent. How much
differs per laser: find it here once for each fiber.<br>
1. Choose the laser whose fiber is mounted.<br>
2. Put the fiber over Bego or a test piece, less than 5 mm above it. Press <b>Touch and rise</b>.<br>
3. Look at the fiber and at the load. <b>Up</b> and <b>Down</b> change the height in small steps.<br>
4. When it is straight and still touching, press <b>Save as default</b>. Every touch uses it from then on: calibration,
Set up stone and treatment. In the treatment the laser type of the pulse chooses the lift by itself."""


class CalibrationTab(TabBase):
    title = "Calibration"
    purpose = "Machine-level calibration records and the per-stone camera setup."
    planned = ("Load-cell weight calibration", "Fiber offset (mark -> crosshair)", "Per-stone focus, surface and geometry")

    def build(self) -> None:
        st = self.station
        outer = tab_layout(self)
        left = side_column(outer, 470)
        tabs = QTabWidget()
        tabs.setObjectName("SubTabs")
        tabs.setDocumentMode(True)
        tabs.tabBar().setDrawBase(False)
        self.sub = tabs
        left.addWidget(tabs)
        self.motion_panel = MotionPanel(self.ctx, st)
        left.addWidget(self.motion_panel)
        left.addStretch(1)
        self.view = LiveView(placeholder="Microscope not open", zoomable=True)
        self.view.clicked.connect(self._clicked)
        outer.addWidget(self.view, 1)

        # --- per-stone setup
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 10, 0, 0)
        v.setSpacing(10)
        v.addWidget(label(STONE_AUTO, name="Help"))
        b_auto = button("Set up stone", st.setup_stone_auto, "Surface, focus height, camera scale, picture and registration in one go",
                        kind="Primary")
        v.addWidget(row(b_auto, button("Cancel", st.cancel, "Stop the setup", kind="Quiet")))
        v.addWidget(label(STONE_STEPS, name="Help"))
        b1 = button("1. Find surface", st.setup_find_surface)
        b2 = button("2. Go to focus height", st.setup_focus_height)
        b3 = button("3. Check last scale", st.setup_check_scale, "Keep the scale of the last stone when it still holds")
        b3_full = button("Measure geometry", st.setup_geometry, "Measure the camera scale from scratch")
        b_reuse = button("Reuse last setting for this stone", self._reuse)
        b_reuse.setObjectName("Quiet")
        v.addWidget(row(b1, b2))
        v.addWidget(row(b3, b3_full))
        v.addWidget(row(b_reuse))
        if st.bench is not None:
            v.addWidget(row(button("Focus microscope here (simulator)", st.sim_focus, kind="Sim")))
        self.sharp = label(name="Big")
        v.addWidget(group("Sharpness (higher is sharper)", self.sharp))
        self.setup_info = label()
        v.addWidget(group("Camera setting", self.setup_info))
        self.page_stone = w
        tabs.addTab(w, "Stone setup")

        # --- fiber offset
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 10, 0, 0)
        v.setSpacing(10)
        v.addWidget(label(OFFSET_STEPS, name="Help"))
        b_prep = button("1. Touch here", st.offset_prepare_mark, "Touch straight down where the fiber is now")
        b_cam = button("3. Camera to mark", self._camera_to_mark)
        self.b_record = button("4. Crosshair is on the crater", self._record, kind="Primary")
        b_save = button("Save offset", self._save_offset)
        b_clear = button("Clear marks", self._clear_marks, kind="Quiet")
        sim = [button("2. Press pedal (simulator)", st.sim_fire, kind="Sim")] if st.bench is not None else []
        v.addWidget(row(b_prep, *sim))
        v.addWidget(row(b_cam))
        v.addWidget(row(self.b_record))
        v.addWidget(row(b_save, b_clear))
        self.default_info = label(name="Caption")
        v.addWidget(group("Default offset", self.default_info,
                          row(button("Use default", st.use_default_offset, "Go back to the default offset. Nothing else has to be done again"),
                              button("Set as default", st.set_default_offset, "The offset in use worked well on a stone: keep it",
                                     kind="Quiet"))))
        self.click_centre = QCheckBox("Clicking the image moves the crater under the crosshair")
        self.click_centre.setChecked(True)
        v.addWidget(self.click_centre)
        self.rough_x, self.rough_y = QDoubleSpinBox(), QDoubleSpinBox()
        for sp in (self.rough_x, self.rough_y):
            sp.setRange(-100, 100)
            sp.setDecimals(2)
            sp.setSuffix(" mm")
        o, _ = st.working_offset()
        self.rough_x.setValue(o[0])
        self.rough_y.setValue(o[1])
        b_rough = button("Use", lambda: st.set_rough_offset(self.rough_x.value(), self.rough_y.value()),
                         "Only to find the first crater: fiber position minus camera position, measured with a ruler",
                         kind="Quiet")
        v.addWidget(group("Rough offset (fiber minus camera, X and Y)", row(self.rough_x, self.rough_y, b_rough)))
        self.z_surface = QDoubleSpinBox()
        self.z_surface.setRange(-1000, 1000)
        self.z_surface.setDecimals(3)
        self.z_surface.setToolTip("Z of the test-piece surface (fiber touching). Filled in by 'Prepare mark'")
        v.addWidget(row(label("Test surface Z", wrap=False), self.z_surface))
        self.marks = QListWidget()
        self.marks.setMinimumHeight(80)
        v.addWidget(self.marks)
        self.offset_info = label(name="Caption")
        v.addWidget(self.offset_info)
        self.page_offset = w
        tabs.addTab(w, "Fiber offset")

        # --- rise after the touch, per laser
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 10, 0, 0)
        v.setSpacing(10)
        v.addWidget(label(LIFT_STEPS, name="Help"))
        self.fiber = QComboBox()
        for name in st.lifts:
            self.fiber.addItem(name)
        self.fiber.activated.connect(lambda i: st.set_fiber(self.fiber.itemText(i)))
        v.addWidget(row(label("Fiber mounted", wrap=False), self.fiber))
        self.lift = QDoubleSpinBox()
        self.lift.setRange(0.0, MAX_LIFT_MM)
        self.lift.setDecimals(2)
        self.lift.setSingleStep(0.05)
        self.lift.setSuffix(" mm")
        b_try = button("Touch and rise", lambda: st.try_lift(self.lift.value()), "Touch where the fiber is now, then rise by this much",
                       kind="Primary")
        b_up = button("Up 0.05", lambda: self._lift_step(+0.05))
        b_down = button("Down 0.05", lambda: self._lift_step(-0.05))
        v.addWidget(row(label("Rise after the touch", wrap=False), self.lift))
        v.addWidget(row(b_try, b_up, b_down))
        self.b_lift_save = button("Save as default", lambda: st.save_lift(self.lift.value()))
        v.addWidget(row(self.b_lift_save))
        self.lift_tries = label()
        v.addWidget(group("Tried at this spot", self.lift_tries))
        self.lift_saved = label()
        v.addWidget(group("Saved defaults", self.lift_saved))
        v.addStretch(1)
        self._lift_fiber = ""
        self.page_lift = w
        tabs.addTab(w, "Fiber lift")

        # --- load cell
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 10, 0, 0)
        v.setSpacing(10)
        v.addWidget(label("Tare with nothing on the load cell, put a known weight on it, then press Calibrate.", name="Help"))
        self.weight = QDoubleSpinBox()
        self.weight.setRange(0.1, 1000)
        self.weight.setValue(10.0)
        self.weight.setSuffix(" g")
        v.addWidget(row(button("Tare", st.tare), self.weight))
        v.addWidget(row(button("Calibrate with weight", lambda: st.calibrate_weight(self.weight.value()))))
        self.notes = label()
        v.addWidget(group("Machine calibration status", self.notes))
        tabs.addTab(w, "Load cell")

        busy_guard(st, b_auto, b1, b2, b3, b3_full, b_reuse, b_try, b_up, b_down, self.b_lift_save, self.fiber, b_prep, b_cam, self.b_record)
        st.frameReady.connect(self._frame)
        st.setupChanged.connect(self.refresh)
        st.planChanged.connect(self.refresh)
        st.message.connect(lambda _t: self._after_message())
        self._sharp_timer = QTimer(self)
        self._sharp_timer.timeout.connect(self._update_sharpness)
        self._sharp_timer.start(500)
        self.refresh()

    def open_next_step(self) -> None:
        self.sub.setCurrentWidget(self.page_stone)

    def _frame(self, f) -> None:
        if self.isVisible():
            self.view.set_frame(f.image)

    def _update_sharpness(self) -> None:
        if not self.isVisible():
            return
        f = self.station.camera.latest()
        if f is not None:
            self.sharp.setText(f"{calib.sharpness(f.image):.0f}")

    def _after_message(self) -> None:
        st = self.station
        if st.pending_shot is not None:
            shot = st.pending_shot
            self.z_surface.setValue(shot.z_surface if shot.z_surface is not None else shot.fiber_pose.z)
        self.refresh()

    def _lift_step(self, mm: float) -> None:
        self.lift.setValue(self.lift.value() + mm)
        self.station.try_lift(self.lift.value())

    def _refresh_lift(self) -> None:
        st = self.station
        self.fiber.setCurrentText(st.fiber)
        if self._lift_fiber != st.fiber:
            self._lift_fiber = st.fiber
            self.lift.setValue(st.lifts[st.fiber])
        self.b_lift_save.setText(f"Save as default for {st.fiber}")
        tries = st.lift_test.tries[-8:] if st.lift_test is not None else []
        self.lift_tries.setText("<br>".join(f"{t.lift_mm:.2f} mm up: load {t.load_g:+.2f} g, " + ("touching" if t.touching else "<b>not touching</b>")
                                            for t in tries) or "nothing yet")
        self.lift_saved.setText("<br>".join(f"{k}: {mm:.2f} mm" + (" (in use)" if k == st.fiber else "") for k, mm in st.lifts.items()))

    def _z_camera(self) -> float:
        st = self.station
        h = st.cs.h_ref if st.cs is not None else self.ctx.settings.camera_setup.fiber_clearance_mm
        return self.z_surface.value() + h

    def _camera_to_mark(self) -> None:
        self.view.set_caption("Put the crosshair on the crater centre")
        self.station.offset_camera_to_mark(self._z_camera())

    def _record(self) -> None:
        mark = self.station.offset_record_crosshair()
        if mark:
            self.view.set_caption("")
            self.marks.addItem(f"o = {mark['offset'][0]:.4f}, {mark['offset'][1]:.4f} mm   "
                               f"(offset in use was {mark['predicted_error_mm']:.3f} mm off)")
        self.refresh()

    def _clicked(self, u: float, v: float) -> None:
        """On the Fiber offset page: move the clicked point (the crater) under the crosshair."""
        st = self.station
        if self.sub.currentWidget() is not self.page_offset or not self.click_centre.isChecked():
            return
        if st.pending_shot is None:
            st.say("Prepare a mark, fire and press 'Camera to mark' first")
            return
        st.centre_on_pixel((u, v), surface_z=self.z_surface.value())

    def _save_offset(self) -> None:
        if self.station.offset_save():
            self.marks.clear()
        self.refresh()

    def _clear_marks(self) -> None:
        self.station.offset_marks = []
        self.station.pending_shot = None
        self.marks.clear()
        self.view.set_caption("")
        self.refresh()

    def _reuse(self) -> None:
        if not self.station.reuse_camera_setting():
            self.station.say("No saved camera setting for this stone")

    def refresh(self) -> None:
        st = self.station
        self._refresh_lift()
        cs = st.cs
        stone = st.plan.stone_id if st.plan else "(no stone loaded)"
        if cs is None:
            surf = f"surface Z {st.surface.z_surface:.3f}" if st.surface else "surface not found yet"
            self.setup_info.setText(f"Stone {stone}: not set up ({surf})")
        else:
            ang = calib.g_angle_deg(cs.g)
            self.setup_info.setText(
                f"Stone {stone}: {cs.version}<br>surface Z {cs.z_surface:.3f}; focus height h_ref {cs.h_ref:.3f} mm<br>"
                f"scale {cs.s_ref:.3f} px/mm (ds/dh {cs.dsdh:.3f}{"" if cs.slope_from else ", rough: press Measure geometry"}); camera rotation {ang:.2f} deg; "
                f"rms {cs.geometry_rms_px or 0:.3f} px<br>offset {cs.offset[0]:.3f}, {cs.offset[1]:.3f} mm")
        if not st.offset_marks:
            self.marks.clear()
        o, what = st.working_offset()
        shot = "a shot is waiting to be recorded" if st.pending_shot is not None else "no shot pending"
        saved = (f"{st.offset[0]:.4f}, {st.offset[1]:.4f} mm ({st.offset_version})" if st.offset_version
                 else "none: Find surface and treatment ask before they go on")
        self.offset_info.setText(f"Best offset now: {o[0]:.4f}, {o[1]:.4f} mm ({what})<br>Saved offset: {saved}"
                                 f"<br>marks: {len(st.offset_marks)}; {shot}")
        d = st.store.default_offset()
        if d is None:
            self.default_info.setText("none yet (saving 3 marks sets it)")
        else:
            far = float(np.hypot(st.offset[0] - d["offset"][0], st.offset[1] - d["offset"][1]))
            self.default_info.setText(f"{d['offset'][0]:.4f}, {d['offset'][1]:.4f} mm ({d['version']})<br>"
                                      + ("in use" if far < 1e-6 else f"the offset in use is {far:.3f} mm away from it"))
        self.notes.setText("<br>".join(st.calibration_notes()))
