"""The whole dashboard (Station + real tabs) driven against the simulator, as an operator would.

Stone 27: connect, home, tare, load, camera setup, capture, register (stone_aligner), accept,
treat two pulses (pedal simulated), Previous to a done pulse, skip, drift check, close and resume.
"""

import json
import time

import pytest

pytestmark = pytest.mark.slow

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication

from data_paths import PLAN_DIR, REFERENCE_DIR, needs_aligner, needs_stone_info
from laser_dashboard.app.main_window import MainWindow
from laser_dashboard.application.app_state import AppState
from laser_dashboard.application.command_bus import CommandBus
from laser_dashboard.application.context import AppContext
from laser_dashboard.application.station import Station
from laser_dashboard.core.models import Hold, PositionConfidence
from laser_dashboard.ui.theme import stylesheet


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    app.setStyleSheet(stylesheet())
    return app


def wait(qapp, station, timeout=120.0):
    """Let the routine finish while the event loop runs (callbacks are delivered on the UI thread)."""
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        qapp.processEvents()
        if not station.runner.busy:
            qapp.processEvents()
            return
        time.sleep(0.01)
    raise AssertionError(f"routine {station.runner.name} did not finish")


def outcome(qapp, station, call, *args):
    got = []
    call(*args, done=got.append)
    wait(qapp, station)
    assert got, "no outcome"
    assert got[0].ok, got[0].error
    return got[0].result


@needs_stone_info
@needs_aligner
def test_operator_flow_on_simulator(qapp, settings, session, tmp_path, monkeypatch):
    ctx = AppContext(settings, session, AppState(), CommandBus(session.events))
    st = Station(ctx, sim=True)
    st.store.root = tmp_path / "calibration"  # never touch the real calibration folder
    st.paths.update(reference_dir=REFERENCE_DIR, plan_dir=PLAN_DIR)
    st.bench.grbl.config.speedup = 25.0
    st.bench.grbl.config.homing_time_s = 0.2
    w = MainWindow(ctx, st)
    w.force_close = True
    w.show()
    try:
        outcome(qapp, st, st.connect_sim)
        outcome(qapp, st, st.home)
        assert ctx.state.snapshot.status.confidence is PositionConfidence.KNOWN
        outcome(qapp, st, st.tare)
        w.post(Hold())  # delivered to the CNC now
        st.motion.resume()

        # the fiber offset is machine-level: here the simulator's true value, recorded as a measurement
        st.offset_version = st.store.save_offset(st.offset, [], 0.0, note="simulator truth")
        st._refresh_calibration()
        st.discover()
        plan = st.load_stone("27")
        assert plan.report.ok and st.bench.world.canvas is not None
        assert ctx.state.snapshot.calibration_valid

        wc = st.bench.world.cfg
        st.motion.move_to(*wc.stone_center, -27.0)
        outcome(qapp, st, st.setup_find_surface)
        outcome(qapp, st, st.setup_focus_height)
        st.sim_focus()
        outcome(qapp, st, st.setup_geometry)
        assert st.cs is not None and ctx.state.snapshot.camera_setup_done

        sf = outcome(qapp, st, st.capture_for_registration)
        assert sf.height_mm == pytest.approx(settings.camera_setup.fiber_clearance_mm, abs=0.01)
        res = outcome(qapp, st, st.register_auto)
        assert res.reliable, res.notes
        assert st.accept_registration()
        assert (session.path / "registration.json").is_file() and (session.path / "plan_pulses.csv").is_file()

        assert st.start_treatment()
        t = st.treat
        first = t.run.current
        outcome(qapp, st, st.go_current)
        assert t.state[first].value == "READY"
        st.sim_fire()
        st.next_pulse()  # -> moves to the next pulse
        wait(qapp, st)
        second = t.run.current
        assert second != first and t.state[second].value == "READY"
        st.sim_fire()
        st.next_pulse()
        wait(qapp, st)
        st.previous_pulse()  # back to a done pulse
        wait(qapp, st)
        assert t.run.current == second and t.run.records[second].revisits == 1
        st.skip_pulse("test skip")  # done pulse stays done; moves on
        wait(qapp, st)
        outcome(qapp, st, st.drift_check)
        assert t.last_drift_mm is not None and t.last_drift_mm < settings.registration.drift_warn_mm
        for i in range(w.tabs.count()):
            w.tabs.setCurrentIndex(i)
            qapp.processEvents()

        counts = t.run.counts()
        st.finish_treatment()
        state = json.loads((session.path / "run_state.json").read_text())
        assert state["stone_id"] == "27"
        log = (session.path / "pulse_log.csv").read_text().splitlines()
        assert len(log) > 4 and "ready" in log[1]
        # resume from the same session folder keeps the outcomes
        assert st.start_treatment(session.path)
        assert st.treat.run.counts() == counts
        st.finish_treatment()
    finally:
        w.close()
        qapp.processEvents()


def test_swap_goto_order_and_soft_reset_keep_position(qapp, settings, session, tmp_path):
    from laser_dashboard.core.models import SoftReset
    ctx = AppContext(settings, session, AppState(), CommandBus(session.events))
    st = Station(ctx, sim=True)
    st.store.root = tmp_path / "calibration"
    try:
        outcome(qapp, st, st.connect_sim)
        assert outcome(qapp, st, st.home).ok
        # no measured offset: Find surface refuses (it would touch where the crosshair is NOT)
        assert not st.offset_known() and st.working_offset()[1].startswith("DEFAULT")
        st.setup_find_surface()
        assert not st.runner.busy and "fiber offset first" in ctx.state.snapshot.last_message
        st.set_rough_offset(-20.0, 2.5)
        assert st.working_offset() == ((-20.0, 2.5), "ROUGH (typed in), not measured")
        st.offset_marks = [{"fiber_pose": (0.0, 0.0, 0.0), "camera_over_mark": [20.1, -2.3]}]
        assert st.offset_known() and st.working_offset()[0] == pytest.approx((-20.1, 2.3))
        st.offset_marks, st.rough_offset = [], None
        assert outcome(qapp, st, st.move_to, -100.0, -60.0, -5.0).ok
        p0 = st.motion.pose()
        assert outcome(qapp, st, st.fiber_mode) is not None
        assert st.tool == "fiber"
        p1 = st.motion.pose()
        st.fiber_mode()  # already in fiber mode: must not move by the offset again
        assert not st.runner.busy and st.motion.fresh_pose().xy() == pytest.approx(p1.xy(), abs=0.01)
        p1 = st.motion.pose()
        assert p1.x == pytest.approx(p0.x + st.offset[0], abs=0.01)
        assert p1.y == pytest.approx(p0.y + st.offset[1], abs=0.01)
        assert p1.z == pytest.approx(p0.z, abs=0.01)
        outcome(qapp, st, st.camera_mode)
        assert st.tool == "camera"
        p2 = st.motion.pose()
        assert (p2.x, p2.y, p2.z) == pytest.approx((p0.x, p0.y, p0.z), abs=0.01)

        # Go to machine position downwards: XY first, Z alone and last (never a diagonal into the stone)
        n = len(st.bench.grbl.lines_received)
        assert outcome(qapp, st, st.move_to, -90.0, -50.0, -8.0).ok
        moves = [ln for ln in st.bench.grbl.lines_received[n:] if ln.startswith("G53 G1")]
        assert "Z" not in moves[0] and moves[-1].startswith("G53 G1 Z") and "X" not in moves[-1]

        # soft reset while stopped: no homing needed
        ctx.bus.post(SoftReset())
        t0 = time.monotonic()
        while time.monotonic() - t0 < 3 and st.motion.confidence is not PositionConfidence.KNOWN:
            qapp.processEvents()
            time.sleep(0.02)
        assert st.motion.confidence is PositionConfidence.KNOWN
        assert outcome(qapp, st, st.move_to, -91.0, -50.0, -8.0).ok
    finally:
        st.shutdown()
