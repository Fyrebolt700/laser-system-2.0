"""Motion panel: the jog pad plus fiber <-> camera moves and Touch, on every tab that shows the microscope.

Jogging used to exist only on the Setup tab, so the camera could not be nudged while setting up a stone,
measuring the fiber offset, registering or treating. Every tab now gets the same panel.
"""

from __future__ import annotations

from PySide6.QtWidgets import QMessageBox, QVBoxLayout, QWidget

from laser_dashboard.core.models import Jog, JogCancel, PositionConfidence
from laser_dashboard.ui.widgets.controls import JogPad, button, group, label, row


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
        lay.addWidget(self.jog)
        self.pos = label(name="Caption")
        self.buttons = []
        if swap:
            b_fiber = button("Fiber → crosshair", lambda: self._swap(station.fiber_to_crosshair),
                             "Lift, move by the fiber offset so the fiber is where the crosshair is looking, lower again")
            b_cam = button("Camera → fiber", lambda: self._swap(station.camera_to_fiber),
                           "Lift, move back by the fiber offset so the crosshair looks where the fiber was, lower again")
            b_touch = button("Touch", station.touch_here,
                             "Move down until the load cell feels the stone, then back off (fiber must be over the stone)",
                             kind="Quiet")
            self.buttons = [b_fiber, b_cam, b_touch]
            lay.addWidget(group("Fiber and camera", row(b_fiber, b_cam), row(b_touch), self.pos))
        else:
            lay.addWidget(self.pos)
        station.routineChanged.connect(lambda busy, _n: [b.setEnabled(not busy) for b in self.buttons])
        station.statusChanged.connect(self._status)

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
