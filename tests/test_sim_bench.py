"""Phases 3 and 4 against the simulated bench: load cell, probe (stops in contact), microscope capture."""

import time

import numpy as np
import pytest

pytestmark = pytest.mark.slow

from laser_dashboard.application.probe import probe
from laser_dashboard.application.routines import CancelToken
from laser_dashboard.core.models import PositionConfidence, ProbeReason
from laser_dashboard.drivers.loadcell import LoadCellDriver
from laser_dashboard.services.camera import CameraService
from laser_dashboard.services.motion import MotionService
from laser_dashboard.services.sensor import SensorService
from laser_dashboard.sim.bench import make_bench
from laser_dashboard.sim.fake_loadcell import FakeLoadCell, FakeLoadCellConfig


@pytest.fixture
def bench(settings, tmp_path):
    b = make_bench(speedup=20.0, homing_time_s=0.2)
    motion = MotionService(settings)
    ok, msg = motion.connect_transport(b.grbl)
    assert ok, msg
    assert motion.home().ok
    sensor = SensorService(settings, tmp_path / "cal")
    ok, msg = sensor.connect_transport(b.loadcell)
    assert ok, msg
    camera = CameraService(settings)
    ok, msg = camera.open_capture(b.camera, "sim microscope")
    assert ok, msg
    yield b, motion, sensor, camera
    camera.close()
    sensor.disconnect()
    motion.disconnect()


def test_loadcell_driver_parses_v2_legacy_and_gaps():
    lc = FakeLoadCell(FakeLoadCellConfig(sample_hz=100, drop_every=10), load_fn=lambda: 2.0)
    drv = LoadCellDriver(lc, scale_g_per_count=lc.scale)
    assert drv.wait_banner(2).startswith("LOADCELL v2")
    got = drv.wait_fresh(20, timeout=3)
    drv.set_tare(lc.tare)
    g = drv.wait_fresh(3, timeout=2)
    assert all(abs(s.grams - 2.0) < 0.01 for s in g)
    assert drv.dropped >= 1 and len(got) == 20
    drv.close()
    old = FakeLoadCell(FakeLoadCellConfig(sample_hz=100, legacy=True))
    drv = LoadCellDriver(old, scale_g_per_count=old.scale)
    assert drv.wait_fresh(5, timeout=2) and drv.legacy and drv.banner is None
    drv.close()


def test_tare_refuses_noise_and_stale(bench):
    b, motion, sensor, camera = bench
    assert sensor.tare()[0]
    b.loadcell.config.noise_g = 1.0
    ok, msg = sensor.tare()
    assert not ok and "noisy" in msg
    b.loadcell.config.noise_g = 0.0
    b.loadcell.config.stale = True
    time.sleep(1.2)
    assert not sensor.fresh()


def _over_stone(b, motion):
    w = b.world
    # fiber over a plain floor point (no stone loaded): contact at z_floor
    fx, fy = -150.0, -100.0
    pose_xy = (fx - w.cfg.true_offset[0], fy - w.cfg.true_offset[1])
    assert motion.move_to(*pose_xy, -20.0).ok
    return w.cfg.z_floor


def test_probe_touches_and_stays_in_contact(bench, settings):
    """Field request: go down, feel the stone and STOP THERE, in contact, ready to fire (no lift, no back-off)."""
    b, motion, sensor, camera = bench
    assert sensor.tare()[0]
    z_contact = _over_stone(b, motion)
    b.grbl.config.speedup = 1.0  # real time, as the load cell: sped up, every jog overshoots between two samples
    res = probe(motion, sensor, settings.touch, CancelToken(), z_start=z_contact + 0.5)
    assert res.touched, res.message
    assert z_contact - 0.2 < res.z_touch < z_contact
    assert res.z_touch <= res.z_final < z_contact  # risen as far as the contact allows
    assert motion.pose().z == pytest.approx(res.z_final, abs=0.002)
    assert res.backoff_load_g < res.baseline_g - settings.touch.contact_min_g  # pressing on the stone
    time.sleep(0.3)
    assert float(np.median(sensor.wait_fresh_grams(5, timeout=3.0))) < res.baseline_g - settings.touch.contact_min_g


def test_probe_rises_0_2_mm_off_a_bent_fiber(bench, settings, monkeypatch):
    """Field, 2026-12-26: the load went to about 8 g at every pulse, where the fiber buckles."""
    b, motion, sensor, camera = bench
    b.world.cfg.k_g_per_mm, b.world.cfg.buckle_g = 100.0, 8.0
    assert sensor.tare()[0]
    z_contact = _over_stone(b, motion)
    b.grbl.config.speedup = 1.0
    cancel = motion.jog_cancel

    def late():  # the load cell answers late: the fiber is pressed in further
        out = cancel()
        motion.wait_idle(5.0)
        motion.move_to(z=z_contact - 0.32, feed=200.0)
        return out
    monkeypatch.setattr(motion, "jog_cancel", late)
    res = probe(motion, sensor, settings.touch, CancelToken(), z_start=z_contact + 0.5)
    assert res.touched, res.message
    assert res.z_final - res.z_touch == pytest.approx(0.2, abs=0.003)
    assert z_contact - res.z_final > 0 and res.backoff_load_g < res.baseline_g - settings.touch.contact_min_g


@pytest.mark.parametrize("backoff", [0.0, 0.04])
def test_probe_back_off_can_be_changed(bench, settings, backoff):
    from dataclasses import replace
    b, motion, sensor, camera = bench
    assert sensor.tare()[0]
    z_contact = _over_stone(b, motion)
    b.grbl.config.speedup = 1.0  # real time, as the load cell: sped up, every jog overshoots between two samples
    res = probe(motion, sensor, replace(settings.touch, backoff_mm=backoff), CancelToken(), z_start=z_contact + 0.5)
    assert res.touched, res.message
    assert res.z_final - res.z_touch <= backoff + 0.002 and (backoff or res.z_final == res.z_touch)
    assert z_contact - res.z_final > 0  # still in contact


def test_probe_stale_sensor_lifts_and_reports(bench, settings):
    b, motion, sensor, camera = bench
    assert sensor.tare()[0]
    z_contact = _over_stone(b, motion)
    b.loadcell.config.stale = True
    time.sleep(1.2)
    res = probe(motion, sensor, settings.touch, CancelToken(), z_start=z_contact + 0.5)
    assert not res.touched and res.reason is ProbeReason.NOT_READY


def test_probe_rise_aborts(bench, settings):
    b, motion, sensor, camera = bench
    assert sensor.tare()[0]
    z_contact = _over_stone(b, motion)
    b.world.cfg.k_g_per_mm = -40.0  # load rises on contact (wrong sign or something pushing)
    res = probe(motion, sensor, settings.touch, CancelToken(), z_start=z_contact + 0.5)
    assert res.reason is ProbeReason.ABORTED_RISE
    assert abs(motion.pose().z - (z_contact + 0.5)) < 0.01  # lifted back


def test_probe_travel_limit(bench, settings):
    b, motion, sensor, camera = bench
    assert sensor.tare()[0]
    _over_stone(b, motion)
    from dataclasses import replace
    t = replace(settings.touch, max_travel_mm=0.4)
    res = probe(motion, sensor, t, CancelToken(), z_start=-25.0)
    assert res.reason is ProbeReason.TRAVEL_LIMIT


def test_stationary_capture_waits_for_ripples(bench):
    b, motion, sensor, camera = bench
    assert motion.move_to(-100, -60, -29.75).ok
    t0 = time.monotonic()
    sf, why = camera.capture_stationary(motion)
    assert sf is not None, why
    assert sf.frame.width == 640 and sf.frame.height == 480
    assert sf.frame.t_monotonic > t0
    assert sf.pose.x == pytest.approx(-100, abs=0.002)


def test_capture_refuses_when_motion_unknown(bench):
    b, motion, sensor, camera = bench
    b.grbl.config.speedup = 1.0
    motion.driver.move_machine(-60, -60, -1, 300)  # moving: a reset now loses the position (ALARM:3)
    time.sleep(0.2)
    motion.soft_reset()
    time.sleep(0.3)
    assert motion.confidence is not PositionConfidence.KNOWN
    assert not motion.move_to(-10, -10, -1).ok


@pytest.mark.parametrize("fast", [True, False])
def test_probe_from_far_above_fast_descent_matches_stepping(bench, settings, fast):
    """The continuous descent finds the same surface without the ~50 fine steps."""
    from dataclasses import replace
    b, motion, sensor, camera = bench
    assert sensor.tare()[0]
    z_contact = _over_stone(b, motion)
    t = replace(settings.touch, fast_approach=fast)
    if fast:
        b.grbl.config.speedup = 1.0  # real time, as the load cell: sped up, every jog overshoots between two samples
    n0 = len(b.grbl.lines_received)
    res = probe(motion, sensor, t, CancelToken(), z_start=z_contact + 4.0)
    assert res.touched, res.message
    assert z_contact - 0.2 < res.z_touch < z_contact
    assert z_contact - res.z_final > 0
    steps = sum(1 for ln in b.grbl.lines_received[n0:] if ln.startswith("G53 G1 Z"))
    if fast:
        assert any(ln.startswith("$J=") for ln in b.grbl.lines_received[n0:])
        assert steps < 15, steps
    else:
        assert steps > 45, steps


class _LowestZ:
    """Records the lowest machine Z the simulated CNC reaches (how far the fiber was pushed)."""

    def __init__(self, grbl):
        import threading
        self.grbl, self.low, self._stop = grbl, float("inf"), False
        self._t = threading.Thread(target=self._run, daemon=True)
        self._t.start()

    def _run(self):
        while not self._stop:
            self.low = min(self.low, self.grbl.position()[2])
            time.sleep(0.002)

    def stop(self):
        self._stop = True
        self._t.join()
        return self.low


def _treat_controller(motion, sensor, camera, settings, tmp_path, fiber_xy, z_predicted):
    """A TreatController for one pulse at fiber_xy whose surface prediction is z_predicted (no plan files needed)."""
    from types import SimpleNamespace
    from laser_dashboard.application.treat import TreatController
    from laser_dashboard.core.models import PulseState
    t = TreatController.__new__(TreatController)
    t.hw = SimpleNamespace(motion=motion, sensor=sensor, camera=camera, recorder=None)
    t.settings, t.session_path = settings, tmp_path
    t.cs = SimpleNamespace(z_surface=z_predicted, offset=(0.0, 0.0))
    t.result = SimpleNamespace(capture_height_mm=None, method="test", fiber_targets={1: fiber_xy})
    t.touched, t.drift_xy, t.live_px, t.last_visit = {}, (0.0, 0.0), {}, None
    t.state = {1: PulseState.PENDING}
    t.gate = lambda need_touch: (True, "")
    t._log_visit = lambda visit, event: None
    t.save_state = lambda: None
    return t


@pytest.mark.parametrize("higher_mm", [0.6, 1.5])
def test_treat_feels_a_surface_higher_than_predicted_before_bending_the_fiber(bench, settings, tmp_path, higher_mm):
    """Field bug: the stone at a pulse was higher than predicted, the fiber was lowered blind into it and the
    'no contact' baseline was taken while it was already bent, so the probe never saw a drop and kept pressing."""
    b, motion, sensor, camera = bench
    b.world.cfg.buckle_g = 3.0  # a real fiber bends: past this, pressing harder shows no more load
    assert sensor.tare()[0]
    z_contact = _over_stone(b, motion)
    w = b.world
    fiber_xy = (-150.0, -100.0)
    t = _treat_controller(motion, sensor, camera, settings, tmp_path, fiber_xy, z_contact - higher_mm)
    # the controller's fiber targets are machine XY: put the fiber tip over the floor point
    t.result.fiber_targets[1] = (fiber_xy[0] - w.cfg.true_offset[0], fiber_xy[1] - w.cfg.true_offset[1])
    b.grbl.config.speedup = 1.0  # real time, as the load cell: sped up, every jog overshoots between two samples
    low = _LowestZ(b.grbl)
    try:
        visit = t.go_to_pulse(1, CancelToken(), lambda s: None)
    finally:
        pushed = z_contact - low.stop()
    assert visit.probe.touched, visit.probe.message
    assert z_contact - 0.2 < visit.probe.z_touch < z_contact
    assert z_contact - visit.probe.z_final > 0  # in contact
    assert motion.pose().z == pytest.approx(visit.probe.z_final, abs=0.002)  # left there
    assert pushed < 0.3, f"fiber pushed {pushed:.2f} mm into the stone"


def test_probe_started_while_already_touching_lifts_clear_first(bench, settings):
    b, motion, sensor, camera = bench
    b.world.cfg.buckle_g = 3.0
    assert sensor.tare()[0]
    z_contact = _over_stone(b, motion)
    free = float(np.median(sensor.wait_fresh_grams(5, timeout=3.0)))
    assert motion.move_to(z=z_contact - 0.3).ok  # already pressing (and bent) where the probe starts
    b.grbl.config.speedup = 1.0  # real time, as the load cell: sped up, every jog overshoots between two samples
    res = probe(motion, sensor, settings.touch, CancelToken(), free_load_g=free)
    assert res.touched, res.message
    assert z_contact - 0.2 < res.z_touch < z_contact
    assert z_contact - res.z_final > 0
