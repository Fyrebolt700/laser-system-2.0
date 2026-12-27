"""The planned circles must follow the stone when the camera goes up or down: scale and position with height."""

import json
import math

import numpy as np
import pytest

from laser_dashboard.application.calibration_store import camera_setting_from_dict, camera_setting_to_dict
from laser_dashboard.core import calibration as calib
from laser_dashboard.core import frames
from laser_dashboard.core.models import CameraSetting

G = ((1.0, 0.0), (0.0, -1.0))


def cs(**k):
    return CameraSetting(**{**dict(g=G, s_ref=31.0, h_ref=0.25, dsdh=-31.0 / 25.0, offset=(-16.0, 4.9), z_surface=-27.9), **k})


def test_scale_follows_a_camera_over_many_mm():
    c = cs()
    for h in (-0.2, 0.25, 2.25, 12.0):
        assert c.scale(h) == pytest.approx(31.0 * 25.0 / (25.0 + h - 0.25))
    assert cs(dsdh=0.0).scale(9.0) == 31.0


def test_project_is_the_inverse_of_camera_target_at_every_height():
    c = cs(lean=(0.03, -0.02))
    for h in (0.25, 1.5, 6.0):
        t = frames.camera_target(c, (60.0, 80.0), h, (500.0, 90.0))
        assert np.allclose(frames.project(c, (60.0, 80.0), h, t), (500.0, 90.0))


def test_heights_from_pictures_finds_distance_and_lean():
    c = cs(lean=(0.03, -0.02))
    pose, ctr, maps = (60.0, 80.0), frames.reference_pixel(), []
    pts = np.array([[100.0, 100.0], [500.0, 90.0], [300.0, 400.0]])
    world = frames.camera_targets(c, pose, c.h_ref, pts)
    for dz in (2.0, 1.0):
        maps.append(frames.similarity_fit(pts, frames.project(c, pose, c.h_ref + dz, world)))
    r = calib.heights_from_pictures((2.0, 1.0), maps, ctr, frames.a_matrix(c, c.h_ref))
    assert r.distance_mm == pytest.approx(25.0) and r.lean == pytest.approx((0.03, -0.02)) and r.misfit_pct < 1e-6
    with pytest.raises(ValueError):
        calib.heights_from_pictures((2.0,), [np.array([[1.1, 0, 0], [0, 1.1, 0]])], ctr, frames.a_matrix(c, c.h_ref))


def test_old_camera_records_still_load():
    d = json.loads(json.dumps(camera_setting_to_dict(cs(lean=(0.01, 0.02)))))
    assert camera_setting_from_dict(d).lean == (0.01, 0.02)
    d.pop("lean"), d.pop("slope_from")
    assert camera_setting_from_dict(d).lean == (0.0, 0.0)


@pytest.mark.slow
def test_circles_stay_on_the_stone_at_other_heights(settings, tmp_path):
    """Measured on the simulated bench: a point of the stone and its circle, from the focus height to 6 mm higher."""
    from laser_dashboard.application import camera_setup as setup
    from laser_dashboard.application.routines import CancelToken
    from laser_dashboard.services.camera import CameraService
    from laser_dashboard.services.motion import MotionService
    from laser_dashboard.sim.bench import make_bench
    import cv2

    b = make_bench(speedup=25.0, homing_time_s=0.2)
    w = b.world
    w.cfg.lean, w.cfg.stone_tilt = (0.03, -0.02), (0.0, 0.0)
    rng = np.random.default_rng(1)
    photo = np.full((1200, 1600, 3), 120, np.uint8)
    for _ in range(2500):
        x, y = rng.integers(0, (1600, 1200))
        cv2.circle(photo, (int(x), int(y)), int(rng.integers(3, 14)), tuple(int(v) for v in rng.integers(20, 235, 3)), -1)
    cv2.imwrite(str(tmp_path / "s.png"), photo)
    w.load_stone(tmp_path / "s.png", None, (1600, 1200), 1 / 60.0)
    motion, camera = MotionService(settings), CameraService(settings)
    try:
        assert motion.connect_transport(b.grbl)[0] and motion.home().ok and camera.open_capture(b.camera, "sim")[0]
        z_s = w.cfg.z_stone
        assert motion.move_to(*w.cfg.stone_center, z_s + 5).ok and motion.move_to(z=z_s + 0.25).ok
        w.focus_here()
        geo = setup.measure_geometry(motion, camera, settings.camera_setup, z_s, CancelToken(), lambda s: None)
        assert geo.slope_from == "pictures", geo.detail
        c = setup.make_camera_setting(geo, (0.0, 0.0), z_s, "sim", None)
        print(geo.detail)
        assert motion.pose().z == pytest.approx(z_s + 0.25, abs=0.002)
        assert -c.s_ref / c.dsdh == pytest.approx(25.25, rel=0.03) and c.lean == pytest.approx((0.03, -0.02), abs=0.003)
        pose = motion.pose().xy()
        for h in (0.0, 0.25, 2.0, 6.0):
            assert c.scale(h) == pytest.approx(w.true_scale(z_s + h), rel=0.01)
            m = np.asarray(pose) + (4.0, 3.0)  # a stone point, as the camera at the focus height knows it
            at = np.asarray(pose) + np.asarray(w.cfg.lean) * (h - 0.25)
            true_px = frames.reference_pixel() + np.linalg.inv(w.true_a(z_s + h)) @ (m - at)
            shown = frames.project(c, pose, h, m)[0]
            assert math.dist(shown, true_px) / c.scale(h) < 0.05
    finally:
        camera.close()
        motion.disconnect()
