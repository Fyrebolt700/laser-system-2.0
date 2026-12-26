"""Motion panel: the jog pad plus fiber <-> camera moves and Touch, on every tab that shows the microscope.

Jogging used to exist only on the Setup tab, so the camera could not be nudged while setting up a stone,
measuring the fiber offset, registering or treating. Every tab now gets the same panel.
"""

from __future__ import annotations

from PySide6.QtWidgets import QMessageBox, QVBoxLayout, QWidget

from laser_dashboard.core.models import Jog, JogCancel, PositionConfidence
from laser_dashboard.ui.widgets.controls import JogPad, button, group, label, row
from laser_dashboard.ui.widgets.keyboard_jog import HELP, KeyboardJog


class MotionPanel(QWidget):
    def __init__(self, ctx, station, swap: bool = True, parent: QWidget | None = None):
        super().__init__(parent)
        self.station = station
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        self.jog = JogPad()
        self.jog.jogRequested.connect(lambda dx, dy, dz, f: ctx.bus.post(Jog(dx, dy, dz, f)))
        self.jog.stopRequested.connect(lambda: ctx.bus.post(JogCancel()))
        # One keyboard-jog switch for the whole window: ticking it on any tab ticks it on every tab.
        self.keyboard = kj = KeyboardJog.of(ctx, station)
        self.jog.keyboard.setToolTip(HELP)
        self.jog.keyboard.setChecked(kj.enabled)
        self.jog.set_keyboard_title(kj.enabled)
        self.jog.keyboard.toggled.connect(kj.set_enabled)
        kj.toggled.connect(self._keyboard_toggled)
        lay.addWidget(self.jog)
        self.pos = label(name="Caption")
        self.buttons = []
        if swap:
            b_cam = button("Camera mode", lambda: self._swap(station.camera_mode),
                           "Put the camera where the fiber is: lift, move back by the fiber offset, lower again")
            b_fiber = button("Fiber mode", lambda: self._swap(station.fiber_mode),
                             "Put the fiber where the crosshair is looking: lift, move by the fiber offset, lower again")
            for b in (b_cam, b_fiber):
                b.setCheckable(True)  # shows the mode the station is in
            self.b_cam, self.b_fiber = b_cam, b_fiber
            station.toolChanged.connect(self._show_tool)
            b_touch = button("Touch", station.touch_here,
                             "Move down until the load cell feels the stone, then back off (fiber must be over the stone)",
                             kind="Quiet")
            self.buttons = [b_cam, b_fiber, b_touch]
            self.mode = label(name="Caption")
            # a tab may move this box to another place in its column (Treat does)
            self.tool_box = group("Camera and fiber", row(b_cam, b_fiber), self.mode, row(b_touch), self.pos)
            lay.addWidget(self.tool_box)
            self._show_tool(station.tool)
        else:
            lay.addWidget(self.pos)
        station.routineChanged.connect(lambda busy, _n: [b.setEnabled(not busy) for b in self.buttons])
        station.statusChanged.connect(self._status)

    def _show_tool(self, tool) -> None:
        self.b_cam.setChecked(tool == "camera")
        self.b_fiber.setChecked(tool == "fiber")
        self.mode.setText({"camera": "Camera mode: the crosshair shows the work point",
                           "fiber": "Fiber mode: the fiber is over the work point"}.get(
                              tool, "Mode not known (after homing or a move): either button switches"))

    def _keyboard_toggled(self, on: bool) -> None:
        if self.jog.keyboard.isChecked() != on:
            self.jog.keyboard.blockSignals(True)
            self.jog.keyboard.setChecked(on)
            self.jog.keyboard.blockSignals(False)
        self.jog.set_keyboard_title(on)

    def _swap(self, move) -> None:
        if not self.station.offset_known():
            o, what = self.station.working_offset()
            ans = QMessageBox.warning(
                self, "Fiber offset not measured",
                f"The fiber offset is not measured ({what}: {o[0]:.2f}, {o[1]:.2f} mm).\n\nThe switch can be off by "
                "millimetres, so the fiber may NOT land where the crosshair shows. Measure the offset first "
                "(Calibration > Fiber offset).\n\nMove anyway?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if ans != QMessageBox.StandardButton.Yes:
                return
        move()
        self._show_tool(self.station.tool)  # a click toggles the check box; the station decides

    def _status(self, snap) -> None:
        if not self.isVisible():
            return
        p = snap.machine_pos
        if p is None:
            self.pos.setText("No position")
            return
        conf = "" if snap.confidence is PositionConfidence.KNOWN else "   (position NOT known: home)"
        o, what = self.station.working_offset()
        self.pos.setText(f"X {p.x:.3f}  Y {p.y:.3f}  Z {p.z:.3f}{conf}<br>offset {o[0]:.3f}, {o[1]:.3f} mm ({what})")
