import dataclasses
import math

import pytest

from laser_dashboard.core import models as m


def test_pose_rejects_non_finite():
    with pytest.raises(ValueError):
        m.Pose(math.nan, 0, 0)
    with pytest.raises(ValueError):
        m.Pose(0, math.inf, 0)
    assert m.Pose(1, 2, 3).as_tuple() == (1, 2, 3)


def test_contracts_are_frozen():
    for obj in (m.Pose(0, 0, 0), m.StatusSnapshot.disconnected(), m.SensorSample(0, 0.0, 1), m.CommandDone(1, True)):
        with pytest.raises(dataclasses.FrozenInstanceError):
            obj.__setattr__(dataclasses.fields(obj)[0].name, 5)


def test_disconnected_status_has_lost_position():
    s = m.StatusSnapshot.disconnected(1.5)
    assert s.state is m.MachineState.DISCONNECTED
    assert s.machine_pos is None and s.confidence is m.PositionConfidence.LOST


def test_sensor_sample_validation():
    with pytest.raises(ValueError):
        m.SensorSample(-1, 0.0, 0)
    with pytest.raises(ValueError):
        m.SensorSample(0, 0.0, 0, grams=math.nan)


def test_frame_validation_and_image_not_compared():
    with pytest.raises(ValueError):
        m.Frame(0, 0.0, 0, 480)
    assert m.Frame(1, 0.0, 640, 480, image=object()) == m.Frame(1, 0.0, 640, 480, image=object())


def test_pulse_spec_validation():
    assert m.PulseSpec(0, 1.0, 2.0).pulse_id == 0
    for bad in (-1, True, 1.5):
        with pytest.raises(ValueError):
            m.PulseSpec(bad, 0.0, 0.0)
    with pytest.raises(ValueError):
        m.PulseSpec(1, math.nan, 0.0)


def test_probe_result_consistency():
    assert m.ProbeResult(True, m.ProbeReason.TOUCHED, z_touch=-3.2).touched
    with pytest.raises(ValueError):
        m.ProbeResult(True, m.ProbeReason.TOUCHED)  # no z
    with pytest.raises(ValueError):
        m.ProbeResult(True, m.ProbeReason.STALE_SENSOR, z_touch=1.0)
    with pytest.raises(ValueError):
        m.ProbeResult(False, m.ProbeReason.TOUCHED, z_touch=1.0)
    assert not m.ProbeResult(False, m.ProbeReason.TRAVEL_LIMIT).touched


def _reg(**kw):
    base = dict(
        reliable=True, method="SIFT", grade="A", inliers=40, residual_px=0.8, residual_mm=0.02,
        rotation_deg=3.0, scale_px_per_mm=37.0, matrix=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
        capture_pose=m.Pose(0, 0, 0),
    )
    base.update(kw)
    return m.RegistrationResult(**base)


def test_registration_targets_only_when_reliable():
    assert _reg(fiber_targets={1: (1.0, 2.0)}).fiber_targets == {1: (1.0, 2.0)}
    with pytest.raises(ValueError):
        _reg(reliable=False, fiber_targets={1: (1.0, 2.0)})
    with pytest.raises(ValueError):
        _reg(reliable=False, camera_targets={1: (1.0, 2.0)})
    assert _reg(reliable=False).fiber_targets == {}


def test_shape_registration_has_no_inliers():
    r = _reg(method="Shape (mask IoU)", inliers=None, residual_px=None, residual_mm=None)
    assert r.inliers is None and r.stone_id == ""


def test_camera_setting_scale_model():
    cs = m.CameraSetting(g=((1.0, 0.0), (0.0, -1.0)), s_ref=37.0, h_ref=30.0, dsdh=-1.2, offset=(-20.4, 2.0), z_surface=-40.0)
    assert cs.scale(30.0) == 37.0 and cs.scale(31.0) == pytest.approx(37.0 / (1 + 1.2 / 37.0))
    with pytest.raises(ValueError):
        m.CameraSetting(g=((1.0, 0.0), (0.0, 1.0)), s_ref=0.0, h_ref=1, dsdh=0, offset=(0, 0), z_surface=0)


def test_probe_result_backoff_fields():
    r = m.ProbeResult(True, m.ProbeReason.TOUCHED, z_touch=-3.20, z_final=-3.16, backoff_load_g=-0.6)
    assert r.z_final == -3.16
    assert not m.ProbeResult(False, m.ProbeReason.CONTACT_LOST).touched


def test_registration_matrix_shape():
    with pytest.raises(ValueError):
        _reg(matrix=((1.0, 0.0), (0.0, 1.0)))


def test_command_ids_unique_and_increasing():
    ids = [m.Hold().id, m.Home().id, m.MoveMachine(1, 2, 3, 100).id]
    assert ids == sorted(ids) and len(set(ids)) == 3


def test_realtime_commands():
    assert all(c.realtime for c in (m.Hold(), m.Resume(), m.SoftReset(), m.JogCancel()))
    assert not any(c.realtime for c in (m.Home(), m.Jog(1, 0, 0, 100), m.Lift(1.0), m.Unlock(), m.Connect("COM3")))


def test_commands_carry_arguments():
    c = m.MoveMachine(1.0, 2.0, -3.0, 500)
    assert (c.x, c.y, c.z, c.feed) == (1.0, 2.0, -3.0, 500)
    assert not hasattr(m, "MoveToolToMachine")  # tool geometry is not the motion service's job


def test_pulse_states_match_design():
    assert [s.value for s in m.PulseState] == ["PENDING", "MOVING", "SETTLING", "TOUCHING", "READY", "DONE", "SKIPPED", "FAULT"]


def test_app_snapshot_defaults_are_safe():
    s = m.AppSnapshot()
    assert s.status.state is m.MachineState.DISCONNECTED
    assert not s.calibration_valid and s.registration is None and not s.microscope.connected
