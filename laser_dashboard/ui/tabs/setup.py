"""Setup: bring hardware online (ports, cameras, home, tare, recorder, jog)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDoubleSpinBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QScrollArea, QVBoxLayout, QWidget)
from laser_dashboard.core.models import Jog, JogCancel
from laser_dashboard.ui.tabs.base import TabBase, busy_guard
from laser_dashboard.ui.widgets.controls import ForcePlot, JogPad, button, group, label, row
from laser_dashboard.ui.widgets.live_view import LiveView


class SetupTab(TabBase):
    title = "Setup"
    purpose = "Bring hardware online."
    planned = ("Port and camera pickers, connect and disconnect", "Home with progress", "Load-cell tare",
               "Recorder on/off", "Jog pad")

    def build(self) -> None:
        st = self.station
        outer = QHBoxLayout(self)
        left_host = QWidget()
        left = QVBoxLayout(left_host)
        left.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidget(left_host)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(scroll, 0)

        # CNC
        self.cnc_port = QComboBox()
        self.sensor_port = QComboBox()
        self.cam_pick = QComboBox()
        self.rec_pick = QComboBox()
        refresh = button("Refresh lists", self.refresh_lists)
        b_cnc = button("Connect CNC", lambda: st.connect_cnc(self.cnc_port.currentData() or ""))
        b_home = button("Home", st.home, "Runs $H. GRBL answers only when homing has finished")
        b_unlock = button("Unlock ($X)", st.unlock, "Clears an alarm WITHOUT homing: position stays uncertain")
        left.addWidget(group("CNC (GRBL)", row(self.cnc_port, b_cnc), row(b_home, b_unlock)))

        b_lc = button("Connect load cell", lambda: st.connect_sensor(self.sensor_port.currentData() or ""))
        b_tare = button("Tare", st.tare, "Fiber free (or submerged at the start height): zero the load")
        self.sensor_info = label()
        left.addWidget(group("Load cell", row(self.sensor_port, b_lc), row(b_tare), self.sensor_info))

        b_cam = button("Open microscope", lambda: st.open_microscope(*(self.cam_pick.currentData() or (0, ""))))
        b_file = button("Load frame from file...", self.load_frame, "For testing registration without the microscope")
        left.addWidget(group("Microscope (640 x 480)", row(self.cam_pick, b_cam), row(b_file)))

        b_rec = button("Start recording", lambda: st.start_recorder((self.rec_pick.currentData() or (1, ""))[0]))
        b_rec_stop = button("Stop", st.stop_recorder)
        self.rec_info = label()
        left.addWidget(group("Recorder (secondary camera)", row(self.rec_pick, b_rec, b_rec_stop), self.rec_info))

        sim_row = []
        if st.bench is not None:
            sim_row.append(button("Connect SIMULATOR (all devices)", st.connect_sim))
        left.addWidget(row(refresh, button("Disconnect all", st.disconnect_all), *sim_row))

        self.jog = JogPad()
        self.jog.jogRequested.connect(lambda dx, dy, dz, f: self.ctx.bus.post(Jog(dx, dy, dz, f)))
        self.jog.stopRequested.connect(lambda: self.ctx.bus.post(JogCancel()))
        left.addWidget(self.jog)

        self.gx, self.gy, self.gz = (QDoubleSpinBox() for _ in range(3))
        for sp, lo in ((self.gx, -300), (self.gy, -200), (self.gz, -50)):
            sp.setRange(lo, 0)
            sp.setDecimals(3)
        b_go = button("Move to (G53)", lambda: st.move_to(self.gx.value(), self.gy.value(), self.gz.value()))
        b_here = button("Use current", self._use_current)
        left.addWidget(group("Go to machine position", row(self.gx, self.gy, self.gz), row(b_go, b_here)))
        left.addStretch(1)
        # Keep the column from being narrower than its content (leave room for the scrollbar)
        scroll.setMinimumWidth(left_host.sizeHint().width() + 24)
        busy_guard(st, b_cnc, b_home, b_unlock, b_lc, b_tare, b_cam, b_go)

        right = QVBoxLayout()
        outer.addLayout(right, 1)
        self.view = LiveView(placeholder="Microscope not open")
        right.addWidget(self.view, 3)
        self.plot = ForcePlot()
        right.addWidget(group("Load (g)", self.plot), 1)

        st.frameReady.connect(lambda f: self.view.set_frame(f.image) if self.isVisible() else None)
        st.sampleReceived.connect(self._on_sample)
        self.refresh_lists()

    def refresh_lists(self) -> None:
        st = self.station
        ports = st.ports()
        for combo, pref in ((self.cnc_port, self.ctx.settings.motion.port), (self.sensor_port, self.ctx.settings.sensor.port)):
            combo.clear()
            for dev, desc in ports:
                combo.addItem(f"{dev}  {desc}", dev)
            i = combo.findData(pref)
            if i >= 0:
                combo.setCurrentIndex(i)
        cams = st.cameras()
        for combo, pref in ((self.cam_pick, self.ctx.settings.microscope), (self.rec_pick, self.ctx.settings.recorder)):
            combo.clear()
            for idx, name in cams:
                combo.addItem(f"{idx}: {name}", (idx, name))
            if not cams:
                for idx in range(3):
                    combo.addItem(f"index {idx}", (idx, ""))
            match = next((i for i in range(combo.count()) if pref.camera_name and pref.camera_name in combo.itemText(i)), None)
            if match is None:
                match = next((i for i in range(combo.count()) if combo.itemData(i)[0] == pref.camera_index), 0)
            combo.setCurrentIndex(match)

    def _use_current(self) -> None:
        p = self.station.motion.pose()
        if p:
            self.gx.setValue(p.x)
            self.gy.setValue(p.y)
            self.gz.setValue(p.z)

    def _on_sample(self, s) -> None:
        self.plot.add(s.t_monotonic, s.grams)
        drv = self.station.sensor.driver
        if drv is not None and self.isVisible():
            g = "not tared" if s.grams is None else f"{s.grams:.3f} g"
            self.sensor_info.setText(f"{g}   raw {s.raw}   seq {s.seq}   dropped {drv.dropped}   "
                                     f"scale {self.station.sensor.scale:.4e} ({self.station.sensor.scale_source})"
                                     + ("   LEGACY FIRMWARE" if drv.legacy else ""))
        ok, txt = self.station.recorder.health()
        self.rec_info.setText(txt)

    def load_frame(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Load a microscope frame", "", "Images (*.png *.jpg *.bmp)")
        if not path:
            return
        from PySide6.QtGui import QImage
        import numpy as np

        q = QImage(path).convertToFormat(QImage.Format.Format_BGR888)
        if q.isNull():
            self.station.say("Cannot read that image")
            return
        w, h = q.width(), q.height()
        arr = np.frombuffer(q.constBits(), np.uint8).reshape(h, q.bytesPerLine())[:, : w * 3].reshape(h, w, 3).copy()
        self.station.load_frame_file(arr)
        self.view.set_frame(arr)
