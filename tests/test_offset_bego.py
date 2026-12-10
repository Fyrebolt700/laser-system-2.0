"""Fiber offset by the old mark -> crosshair method (sim), Bego disc-edge registration, landmarks, corrections."""

import math
from dataclasses import replace

import numpy as np
import pytest



from data_paths import PLAN_DIR, REFERENCE_DIR, needs_stone_info
from laser_dashboard.application import camera_setup as setup
from laser_dashboard.application import registration_flow as rf
from laser_dashboard.application.routines import CancelToken
from laser_dashboard.core import frames
from laser_dashboard.core.models import CameraSetting, Pose
from laser_dashboard.core.plan import load_plan
from laser_dashboard.services.camera import CameraService
from laser_dashboard.services.motion import MotionService
from laser_dashboard.services.sensor import SensorService
from laser_dashboard.sim.bench import make_bench
from laser_dashboard.sim.world import WorldConfig


def crater_centre(img):
    """What the operator clicks: the centre of the dark crater."""
    g = img.astype(float).mean(axis=2)
    ys, xs = np.nonzero(g < 60)
    return float(xs.mean()), float(ys.mean())


@pytest.mark.slow
def test_offset_marks_recover_the_true_offset(settings, tmp_path):
    true = (20.1, -2.3)  # fiber relative to camera: o = -true
    b = make_bench(WorldConfig(true_offset=true), speedup=25.0, homing_time_s=0.2)
    motion, sensor, camera = MotionService(settings), SensorService(settings, tmp_path), CameraService(settings)
    assert motion.connect_transport(b.grbl)[0] and motion.home().ok
    assert sensor.connect_transport(b.loadcell)[0] and camera.open_capture(b.camera, "sim")[0]
    assert sensor.tare()[0]
    tok, say = CancelToken(), (lambda s: None)
    w = b.world
    start_offset = (-20.4, 2.0)  # old default, 0.4 mm wrong on purpose
    try:
        # plain floor as the test piece; camera geometry measured first (needs texture -> use the true one here)
        z_floor = w.cfg.z_floor
        cs = CameraSetting(g=tuple(map(tuple, w.true_g())), s_ref=w.true_scale(z_floor + 0.25, z_floor),
                           h_ref=0.25, dsdh=0.0, offset=start_offset, z_surface=z_floor)
        marks = []
        # far apart: one crater per view
        for i, (x, y) in enumerate([(-150.0, -90.0), (-136.0, -90.0), (-150.0, -76.0)]):
            assert motion.move_to(x, y, z_floor + 0.8).ok
            shot = setup.prepare_mark(motion, sensor, settings.touch, start_offset, tok, say)
            w.fire()  # foot pedal
            w.focus_h = 0.25  # in focus at the viewing height
            view = setup.look_at_mark(motion, camera, shot, z_floor + 0.25)
            u = crater_centre(view.frame.image)
            cs_view = replace(cs, s_ref=w.true_scale(view.pose.z, z_floor))
            marks.append(setup.mark_offset(cs_view, shot, view, z_floor, u))
        st = setup.offset_summary(marks)
        assert st.offset == pytest.approx((-true[0], -true[1]), abs=0.02)
        assert st.spread_mm < 0.02
    finally:
        camera.close(); sensor.disconnect(); motion.disconnect()


def _cs(s=40.0, rot=3.0):
    r = math.radians(rot)
    g = ((math.cos(r), math.sin(r)), (math.sin(r), -math.cos(r)))
    return CameraSetting(g=g, s_ref=s, h_ref=0.25, dsdh=-1.4, offset=(-20.4, 2.0), z_surface=-30.0)


@needs_stone_info
def test_bego_disc_edge_registration(settings):
    plan = load_plan("bego", REFERENCE_DIR, PLAN_DIR)
    cs = _cs()
    pose = Pose(-100.0, -60.0, -29.75)
    h = 0.25
    s = cs.scale(h)
    centre_px = np.array([300.0, 250.0])
    r_px = settings.bego.radius_mm * s
    # only part of a 20 mm disc fits a 640 x 480 view at 40 px/mm: click the visible arc
    angles = np.radians([200, 215, 230, 245, 260])
    edge = [(centre_px[0] + r_px * math.cos(a), centre_px[1] + r_px * math.sin(a)) for a in angles]
    res = rf.bego_result(plan, cs, pose, h, edge, 0.0, settings.bego)
    assert res.reliable, res.notes
    assert len(res.fiber_targets) == len(plan.pulses) == 49
    C = frames.camera_target(cs, pose.xy(), h, centre_px)
    # plan centre (10, 0) -> disc centre; plan +X along image +x
    p = min(plan.pulses, key=lambda q: math.hypot(q.x_mm - 10, q.y_mm))
    t = np.asarray(res.camera_targets[p.pulse_id])
    expect = C + np.asarray(cs.g) @ np.array([p.x_mm - 10, -p.y_mm])
    assert np.allclose(t, expect, atol=1e-9)
    live = rf.pulse_live_pixels(plan, res)
    back = frames.camera_targets(cs, pose.xy(), h, np.array([live[p.pulse_id]]))[0]
    assert np.allclose(back, t, atol=1e-6)
    # wrong radius (scale) is refused and publishes no targets
    bad = rf.bego_result(plan, replace(cs, s_ref=s * 1.05), pose, h, edge, 0.0, settings.bego)
    assert not bad.reliable and not bad.fiber_targets


@needs_stone_info
def test_landmarks_scale_check_and_verification(settings):
    plan = load_plan("27", REFERENCE_DIR, PLAN_DIR)
    cs = _cs(s=36.5)
    pose, h = Pose(-100.0, -60.0, -29.75), 0.25
    k = cs.scale(h) / plan.transform.px_per_mm
    r = math.radians(20)
    M = np.array([[k * math.cos(r), -k * math.sin(r), 100.0], [k * math.sin(r), k * math.cos(r), 50.0]])
    canvas = np.array([[100, 100], [700, 150], [400, 600], [800, 500]], float)
    live = frames.apply_affine(M, canvas)
    M2, rms = rf.landmark_matrix(canvas, live)
    assert rms < 1e-6 and np.allclose(M2, M)
    res = rf.stone_result(plan, cs, pose, h, M2, method="landmarks", grade="MANUAL", aligner_reliable=True,
                          inliers=4, residual_px=rms, settings=settings)
    assert res.reliable and res.scale_check["ok"]
    # 5 % scale error -> refused (limit 3 %)
    bad = rf.stone_result(plan, cs, pose, h, M2 * np.array([[1.05], [1.05]]), method="landmarks", grade="MANUAL",
                          aligner_reliable=True, inliers=4, residual_px=0.0, settings=settings)
    assert not bad.reliable and not bad.camera_targets
    # verification: the planned point is really 2 px right -> targets move by 2 px * A
    lp = rf.pulse_live_pixels(plan, res)
    pid = plan.pulses[0].pulse_id
    fixed = rf.corrected(res, plan, cs, [lp[pid]], [(lp[pid][0] + 2, lp[pid][1])], settings.registration.shape_correction_max_mm)
    moved = np.asarray(fixed.camera_targets[pid]) - np.asarray(res.camera_targets[pid])
    assert np.allclose(moved, frames.a_matrix(cs, h) @ np.array([2.0, 0.0]), atol=1e-9)
    with pytest.raises(rf.RegistrationError):
        rf.corrected(res, plan, cs, [lp[pid]], [(lp[pid][0] + 50, lp[pid][1])], settings.registration.shape_correction_max_mm)


@pytest.mark.slow
def test_crosshair_offset_workflow_needs_no_camera_scale(settings, tmp_path):
    """New workflow: camera goes where the (wrong) offset says, operator centres the crosshair, records.

    The recorded offset uses only machine positions, so it is right even though the scale and axes used
    to help centre (click-to-centre) are rough."""
    true = (20.1, -2.3)
    b = make_bench(WorldConfig(true_offset=true), speedup=25.0, homing_time_s=0.2)
    motion, sensor, camera = MotionService(settings), SensorService(settings, tmp_path), CameraService(settings)
    assert motion.connect_transport(b.grbl)[0] and motion.home().ok
    assert sensor.connect_transport(b.loadcell)[0] and camera.open_capture(b.camera, "sim")[0]
    assert sensor.tare()[0]
    tok, say = CancelToken(), (lambda s: None)
    w = b.world
    start_offset = (-20.4, 2.0)  # 0.42 mm wrong
    try:
        z_floor = w.cfg.z_floor
        # a rough geometry: scale 10 % off (as a guess would be)
        rough = CameraSetting(g=tuple(map(tuple, w.true_g())), s_ref=w.true_scale(z_floor + 0.25, z_floor) * 1.1,
                              h_ref=0.25, dsdh=0.0, offset=start_offset, z_surface=z_floor)
        marks = []
        for x, y in [(-150.0, -90.0), (-136.0, -90.0), (-150.0, -76.0)]:
            assert motion.move_to(x, y, z_floor + 0.8).ok  # the operator put the fiber over a clean spot
            before = motion.fresh_pose()
            shot = setup.touch_mark(motion, sensor, settings.touch, start_offset, tok, say)
            assert (shot.fiber_pose.x, shot.fiber_pose.y) == pytest.approx((before.x, before.y), abs=0.003)  # no XY move
            w.fire()
            w.focus_h = 0.25
            setup.camera_to_mark(motion, shot, z_floor + 0.25, settings.motion.clearance_mm)
            for _ in range(4):  # the operator clicks the crater until it sits under the crosshair
                sf = setup.capture(camera, motion)
                u = crater_centre(sf.frame.image)
                p = sf.pose
                t = frames.camera_target(rough, (p.x, p.y), p.z - z_floor, u)
                setup.goto_xy(motion, float(t[0]), float(t[1]))
            mark = setup.crosshair_mark(shot, motion.fresh_pose())
            assert 0.3 < mark["predicted_error_mm"] < 0.6
            marks.append(mark)
        st = setup.offset_summary(marks)
        assert st.offset == pytest.approx((-true[0], -true[1]), abs=0.02)
    finally:
        camera.close(); sensor.disconnect(); motion.disconnect()
