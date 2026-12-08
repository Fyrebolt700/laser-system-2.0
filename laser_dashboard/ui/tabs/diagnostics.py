"""Diagnostics: GRBL settings (read only), event log tail, resync, and the simulator's fault switches."""

from __future__ import annotations

import json

from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QPlainTextEdit, QVBoxLayout

from laser_dashboard.ui.tabs.base import TabBase
from laser_dashboard.ui.widgets.controls import button, group, label, row


class DiagnosticsTab(TabBase):
    title = "Diagnostics"
    purpose = "Look inside: controller settings, events, faults."
    planned = ("GRBL $$ and $I (read only)", "Event log", "Simulator fault injection")

    def build(self) -> None:
        st = self.station
        outer = QHBoxLayout(self)
        left = QVBoxLayout()
        outer.addLayout(left, 1)
        self.grbl = QPlainTextEdit()
        self.grbl.setReadOnly(True)
        left.addWidget(group("GRBL settings ($$, $I): read only, the dashboard never writes them", self.grbl), 1)
        left.addWidget(row(button("Refresh", self.refresh), button("Resync command stream", st.resync),
                           button("Cancel routine", st.cancel)))
        self.info = label()
        left.addWidget(self.info)
        if st.bench is not None:
            left.addWidget(self._sim_panel())
        self.events = QPlainTextEdit()
        self.events.setReadOnly(True)
        outer.addWidget(group("Event log (last 300)", self.events), 1)
        self.refresh()

    def _sim_panel(self):
        b = self.station.bench
        sw = []

        def toggle(text, obj, attr):
            cb = QCheckBox(text)
            cb.setChecked(bool(getattr(obj, attr)))
            cb.toggled.connect(lambda v: setattr(obj, attr, v))
            sw.append(cb)

        toggle("CNC: drop next ok", b.grbl.config, "drop_ok")
        toggle("CNC: late next ok", b.grbl.config, "late_ok")
        toggle("CNC: alarm at next command", b.grbl.config, "alarm")
        toggle("CNC: stop status reports", b.grbl.config, "status_loss")
        toggle("Load cell: stale", b.loadcell.config, "stale")
        toggle("Load cell: spikes", b.loadcell.config, "spikes")
        toggle("Microscope: stall", b.camera.config, "stall")
        return group("Simulator", label("Faults (one-shot switches reset themselves)"), *sw,
                     row(button("Press pedal", self.station.sim_fire), button("Focus here", self.station.sim_focus)))

    def on_shown(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        st = self.station
        self.grbl.setPlainText("\n".join(st.motion.build_info + [""] + st.motion.grbl_settings) or "not connected")
        ok, txt = st.registration.available()
        drv = st.motion.driver
        self.info.setText(f"Aligner: {txt}<br>CNC: {'connected' if st.motion.connected else 'not connected'}"
                          f"{', desync' if drv and drv.desync else ''}{', ' + drv.alarm if drv and drv.alarm else ''}<br>"
                          f"Session folder: {self.ctx.session.path}")
        try:
            lines = (self.ctx.session.path / "events.jsonl").read_text(encoding="utf-8").splitlines()[-300:]
        except OSError:
            lines = []
        out = []
        for ln in lines:
            try:
                e = json.loads(ln)
                out.append(f"{e['wall'][11:23]} {e['kind']:<13} {json.dumps(e['data'])[:200]}")
            except (ValueError, KeyError):
                continue
        self.events.setPlainText("\n".join(out))
        self.events.verticalScrollBar().setValue(self.events.verticalScrollBar().maximum())
