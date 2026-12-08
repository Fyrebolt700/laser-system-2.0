from dataclasses import replace

from laser_dashboard.application.status import Level, build_indicators
from laser_dashboard.core.models import (
    AppSnapshot, DeviceHealth, MachineState, Pose, PositionConfidence, RegistrationResult, SensorSample, StatusSnapshot,
)


def by_key(snap, now=10.0, stale=1.0):
    return {i.key: i for i in build_indicators(snap, now, stale)}


def test_startup_state_is_red_except_recorder():
    ind = by_key(AppSnapshot())
    assert [i.key for i in ind.values()] == ["cnc", "xyz", "position", "sensor", "microscope", "recorder", "calibration", "registration"]
    assert all(i.level is Level.BAD for k, i in ind.items() if k != "recorder")
    assert ind["recorder"].level is Level.WARN
    assert all(i.reason for i in ind.values())


def test_cnc_and_position_levels():
    st = StatusSnapshot(1.0, MachineState.IDLE, Pose(1, 2, -3), Pose(1, 2, -3), 15, PositionConfidence.KNOWN)
    ind = by_key(AppSnapshot(status=st))
    assert ind["cnc"].level is Level.OK and ind["position"].level is Level.OK
    assert ind["xyz"].value == "1.000  2.000  -3.000"
    for state, level in [(MachineState.HOLD, Level.WARN), (MachineState.ALARM, Level.BAD), (MachineState.DOOR, Level.BAD)]:
        assert by_key(AppSnapshot(status=replace(st, state=state)))["cnc"].level is level
    unc = by_key(AppSnapshot(status=replace(st, confidence=PositionConfidence.UNCERTAIN)))
    assert unc["position"].level is Level.WARN


def test_sensor_fresh_and_stale():
    fresh = AppSnapshot(sensor=SensorSample(1, 9.8, 100, grams=12.34))
    assert by_key(fresh, now=10.0)["sensor"].level is Level.OK
    assert by_key(fresh, now=10.0)["sensor"].value == "12.34 g"
    stale = by_key(fresh, now=12.0)["sensor"]
    assert stale.level is Level.BAD and "Stale" in stale.reason
    assert by_key(AppSnapshot(sensor=SensorSample(1, 9.8, 100)))["sensor"].level is Level.BAD  # not calibrated


def test_devices_and_calibration():
    snap = AppSnapshot(microscope=DeviceHealth(True), recorder=DeviceHealth(True), calibration_valid=True, camera_setup_done=True)
    ind = by_key(snap)
    assert all(ind[k].level is Level.OK for k in ("microscope", "recorder", "calibration"))
    # machine calibration valid but no per-stone camera setup yet: amber
    assert by_key(replace(snap, camera_setup_done=False))["calibration"].level is Level.WARN


def test_registration_levels():
    base = dict(method="SIFT", grade="A", inliers=40, residual_px=0.8, residual_mm=0.02, rotation_deg=0.0,
                scale_px_per_mm=37.0, matrix=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)), capture_pose=Pose(0, 0, 0))
    ok = by_key(AppSnapshot(registration=RegistrationResult(reliable=True, **base)))["registration"]
    bad = by_key(AppSnapshot(registration=RegistrationResult(reliable=False, **base)))["registration"]
    assert ok.level is Level.OK and bad.level is Level.BAD
