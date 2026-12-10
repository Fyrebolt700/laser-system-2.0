"""Calibration: machine-level records (load-cell scale, fiber offset) and the per-stone camera setup."""

from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDoubleSpinBox, QHBoxLayout, QListWidget, QTabWidget, QVBoxLayout, QWidget

from laser_dashboard.core import calibration as calib
from laser_dashboard.ui.tabs.base import TabBase, busy_guard
from laser_dashboard.ui.theme import OVERLAY
from laser_dashboard.ui.widgets.controls import button, group, label, row, tab_layout
from laser_dashboard.ui.widgets.live_view import LiveView, Marker

STONE_STEPS = """Every stone needs its own focus and height. The stone is in the water tank.<br>
1. Jog the crosshair onto the stone and lower the carriage to within 5 mm of it. Press <b>Find surface</b>:
the fiber goes to the crosshair point, touches, and the camera comes back.<br>
2. Press <b>Go to focus height</b> (fiber 0.25 mm above the surface) and focus the microscope. Watch the sharpness number.<br>
3. Press <b>Measure geometry</b>: the CNC moves the camera by known steps; image shifts give the scale, axes and parallax.<br>
The result is saved and used for registration and treatment of this stone."""

OFFSET_STEPS = """Machine level: measure it once, and again whenever the fiber mount changes.<br>
1. Put the crosshair on a clean spot of a test piece. Press <b>Prepare mark</b>: the fiber moves there and touches.<br>
2. <b>Fire one shot</b> with the foot pedal.<br>
3. Press <b>Look at mark</b>: the camera returns; click the centre of the crater. Repeat on 3 spots, then <b>Save offset</b>."""


class CalibrationTab(TabBase):
    title = "Calibration"
    purpose = "Machine-level calibration records and the per-stone camera setup."
    planned = ("Load-cell weight calibration", "Fiber offset (mark -> crosshair)", "Per-stone focus, surface and geometry")

    def build(self) -> None:
        st = self.station
        outer = tab_layout(self)
        tabs = QTabWidget()
        tabs.setObjectName("SubTabs")
        tabs.setDocumentMode(True)
        tabs.tabBar().setDrawBase(False)
        tabs.setFixedWidth(470)
        outer.addWidget(tabs, 0)
        self.view = LiveView(placeholder="Microscope not open")
        self.view.clicked.connect(self._clicked)
        outer.addWidget(self.view, 1)
        self.mode = ""

        # --- per-stone setup
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 10, 0, 0)
        v.setSpacing(10)
        v.addWidget(label(STONE_STEPS, name="Help"))
        b1 = button("1. Find surface", st.setup_find_surface)
        b2 = button("2. Go to focus height", st.setup_focus_height)
        b3 = button("3. Measure geometry", st.setup_geometry)
        b_reuse = button("Reuse last setting for this stone", self._reuse)
        b_reuse.setObjectName("Quiet")
        v.addWidget(row(b1, b2, b3))
        v.addWidget(row(b_reuse))
        if st.bench is not None:
            v.addWidget(row(button("Focus microscope here (simulator)", st.sim_focus, kind="Sim")))
        self.sharp = label(name="Big")
        v.addWidget(group("Sharpness (higher is sharper)", self.sharp))
        self.setup_info = label()
        v.addWidget(group("Camera setting", self.setup_info))
        v.addStretch(1)
        tabs.addTab(w, "Stone camera setup")

        # --- fiber offset
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 10, 0, 0)
        v.setSpacing(10)
        v.addWidget(label(OFFSET_STEPS, name="Help"))
        b_prep = button("Prepare mark (touch)", st.offset_prepare_mark)
        b_look = button("Look at mark", self._look)
        b_save = button("Save offset", self._save_offset)
        b_clear = button("Clear marks", self._clear_marks, kind="Quiet")
        sim = [button("Press pedal (simulator)", st.sim_fire, kind="Sim")] if st.bench is not None else []
        v.addWidget(row(b_prep, *sim, b_look))
        v.addWidget(row(b_save, b_clear))
        self.z_surface = QDoubleSpinBox()
        self.z_surface.setRange(-50, 0)
        self.z_surface.setDecimals(3)
        self.z_surface.setToolTip("Z of the test-piece surface (fiber touching). Filled in from 'Prepare mark'")
        v.addWidget(row(label("Test surface Z", wrap=False), self.z_surface))
        self.marks = QListWidget()
        v.addWidget(self.marks)
        self.offset_info = label(name="Caption")
        v.addWidget(self.offset_info)
        v.addStretch(1)
        tabs.addTab(w, "Fiber offset")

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
        v.addWidget(row(button("Tare", st.tare), self.weight, button("Calibrate with weight", lambda: st.calibrate_weight(self.weight.value()))))
        self.notes = label()
        v.addWidget(group("Machine calibration status", self.notes))
        v.addStretch(1)
        tabs.addTab(w, "Load cell / status")

        busy_guard(st, b1, b2, b3, b_prep, b_look)
        st.frameReady.connect(self._frame)
        st.setupChanged.connect(self.refresh)
        st.planChanged.connect(self.refresh)
        st.message.connect(lambda _t: self._after_message())
        self._sharp_timer = QTimer(self)
        self._sharp_timer.timeout.connect(self._update_sharpness)
        self._sharp_timer.start(500)
        self.refresh()

    def _frame(self, f) -> None:
        if self.isVisible() and self.mode != "mark":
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
            self.z_surface.setValue(st.pending_shot.fiber_pose.z)

    def _look(self) -> None:
        st = self.station
        if st.pending_shot is None:
            st.say("Prepare a mark first")
            return
        z_cam = self.z_surface.value() + self.ctx.settings.camera_setup.fiber_clearance_mm
        if st.cs is not None:
            z_cam = self.z_surface.value() + st.cs.h_ref

        def done(o):
            if o.ok:
                self.mode = "mark"
                self.view.set_frame(o.result.frame.image)
                self.view.set_caption("Click the centre of the crater")
        st.offset_look(z_cam, done)

    def _clicked(self, u: float, v: float) -> None:
        if self.mode != "mark":
            return
        mark = self.station.offset_click((u, v), self.z_surface.value())
        self.mode = ""
        self.view.set_caption("")
        if mark:
            self.view.set_points([Marker(u, v, "mark", OVERLAY["mark"], 4)])
            self.marks.addItem(f"o = {mark['offset'][0]:.4f}, {mark['offset'][1]:.4f} mm   (h {mark['h_mm']:.3f} mm)")
        self.refresh()

    def _save_offset(self) -> None:
        if self.station.offset_save():
            self.marks.clear()
        self.refresh()

    def _clear_marks(self) -> None:
        self.station.offset_marks = []
        self.marks.clear()
        self.refresh()

    def _reuse(self) -> None:
        if not self.station.reuse_camera_setting():
            self.station.say("No saved camera setting for this stone")

    def refresh(self) -> None:
        st = self.station
        cs = st.cs
        stone = st.plan.stone_id if st.plan else "(no stone loaded)"
        if cs is None:
            surf = f"surface Z {st.surface.z_surface:.3f}" if st.surface else "surface not found yet"
            self.setup_info.setText(f"Stone {stone}: not set up ({surf})")
        else:
            ang = calib.g_angle_deg(cs.g)
            self.setup_info.setText(
                f"Stone {stone}: {cs.version}<br>surface Z {cs.z_surface:.3f}; focus height h_ref {cs.h_ref:.3f} mm<br>"
                f"scale {cs.s_ref:.3f} px/mm (ds/dh {cs.dsdh:.3f}); camera rotation {ang:.2f} deg; "
                f"rms {cs.geometry_rms_px or 0:.3f} px<br>offset {cs.offset[0]:.3f}, {cs.offset[1]:.3f} mm")
        o = st.offset
        self.offset_info.setText(f"Offset in use: {o[0]:.4f}, {o[1]:.4f} mm ({st.offset_version or 'DEFAULT, not measured'})"
                                 f"   marks pending: {len(st.offset_marks)}")
        self.notes.setText("<br>".join(st.calibration_notes()))
