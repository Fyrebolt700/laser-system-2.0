"""Phases 3 and 4 against the simulated bench: load cell, probe with back-off, microscope capture."""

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


def test_probe_touches_and_backs_off(bench, settings):
    b, motion, sensor, camera = bench
    assert sensor.tare()[0]
    z_contact = _over_stone(b, motion)
    res = probe(motion, sensor, settings.touch, CancelToken(), z_start=z_contact + 0.5)
    assert res.touched, res.message
    assert res.z_touch < z_contact and res.z_touch > z_contact - 0.2
    assert res.z_final > res.z_touch
    assert z_contact - res.z_final > 0  # still in contact
    assert res.backoff_load_g < res.baseline_g - settings.touch.contact_min_g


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
    """The continuous descent finds the same surface with a handful of fine steps instead of ~50."""
    from dataclasses import replace
    b, motion, sensor, camera = bench
    assert sensor.tare()[0]
    z_contact = _over_stone(b, motion)
    t = replace(settings.touch, fast_approach=fast)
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
