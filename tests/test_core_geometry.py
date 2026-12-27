import math

import numpy as np
import pytest

from laser_dashboard.core import calibration as C
from laser_dashboard.core import disc as D
from laser_dashboard.core import frames as F
from laser_dashboard.core.models import CameraSetting


def setting(rot_deg=3.0, flip_y=True, s=37.0, dsdh=-1.2, offset=(-20.4, 2.0)):
    r = math.radians(rot_deg)
    R = np.array([[math.cos(r), -math.sin(r)], [math.sin(r), math.cos(r)]])
    G = R @ np.diag([1.0, -1.0 if flip_y else 1.0])
    return CameraSetting(g=tuple(map(tuple, G)), s_ref=s, h_ref=30.0, dsdh=dsdh, offset=offset, z_surface=-40.0)


def test_camera_target_and_projection_round_trip():
    cs = setting()
    pose = (100.0, 50.0)
    u = np.array([[10.0, 20.0], [600.0, 400.0], [319.5, 239.5]])
    t = F.camera_targets(cs, pose, 30.0, u)
    assert np.allclose(t[2], pose)
    assert np.allclose(F.project(cs, pose, 30.0, t), u)
    for i in range(3):
        assert np.allclose(F.camera_target(cs, pose, 30.0, u[i]), t[i])


def test_fiber_offset_and_parallax():
    cs = setting()
    cam = np.array([10.0, 10.0])
    assert np.allclose(F.camera_position_over(cs, F.fiber_target(cs, cam)), cam)
    t, corr = F.parallax_corrected(cs, (0, 0), 30.0, 29.0, (619.5, 239.5))
    # 300 px from c, one mm closer: the scale of a camera at 37/1.2 mm
    assert corr == pytest.approx(300 / 37.0 * 1.2 / 37.0, rel=1e-6)


def test_similarity_fit_and_rigid_correction():
    src = np.random.default_rng(1).uniform(0, 100, (6, 2))
    r = math.radians(25)
    R = np.array([[math.cos(r), -math.sin(r)], [math.sin(r), math.cos(r)]])
    dst = 0.3 * src @ R.T + [5, -7]
    M = F.similarity_fit(src, dst)
    assert np.allclose(F.apply_affine(M, src), dst)
    assert F.affine_scale(M) == pytest.approx(0.3) and F.affine_rotation_deg(M) == pytest.approx(25)
    C1 = F.rigid_correction([(0, 0)], [(1.5, -2.0)])
    assert np.allclose(C1, [[1, 0, 1.5], [0, 1, -2.0]])


def test_estimate_shift_subpixel():
    rng = np.random.default_rng(0)
    base = rng.normal(size=(200, 260))
    import numpy.fft as fft
    for dx, dy in [(3.25, -1.5), (-7.75, 4.0)]:
        ky = fft.fftfreq(200)[:, None]
        kx = fft.fftfreq(260)[None, :]
        moved = fft.ifft2(fft.fft2(base) * np.exp(-2j * np.pi * (kx * dx + ky * dy))).real
        ex, ey, peak = C.estimate_shift(base, moved)
        # old test's limit: sub-0.15 px (0.004 mm at 37 px/mm)
        assert ex == pytest.approx(dx, abs=0.15) and ey == pytest.approx(dy, abs=0.15) and peak > 0.1


def test_fit_affine_recovers_rotation_scale_and_signs():
    M_true = np.array([[36.0, 2.0], [1.5, -37.0]])
    moves = [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1]]
    shifts = [M_true @ m for m in moves]
    r = C.fit_affine(moves, shifts)
    assert np.allclose(r["M"], M_true) and r["rms_px"] < 1e-9
    with pytest.raises(ValueError):
        C.fit_affine([[1, 0], [2, 0]], [[1, 0], [2, 0]])


def test_geometry_from_shifts_gives_a_consistent_camera_model():
    cs = setting(rot_deg=-4.0, s=35.0)
    A = F.a_matrix(cs, 30.0)
    moves = np.array([[1.5, 0], [-1.5, 0], [0, 1.5], [0, -1.5]])
    shifts = np.array([-np.linalg.solve(A, m) for m in moves])  # scene moves opposite to the camera
    geo = C.geometry_from_shifts(moves, shifts, [0.5] * 4)
    assert geo.s == pytest.approx(35.0) and np.allclose(geo.g, cs.g, atol=1e-9)
    assert C.g_angle_deg(geo.g) == pytest.approx(-4.0)


def test_pinhole_fit_recovers_focal_length():
    d = np.linspace(20, 40, 6)
    f, c = 1100.0, 3.0
    pxmm = f / (d + c)
    fit = C.fit_pinhole(d, pxmm, pxmm)
    assert fit["x"]["f_px"] == pytest.approx(f) and fit["x"]["c_mm"] == pytest.approx(c)
    assert C.fit_pinhole([30], [37], [37]) is None


def test_offset_from_marks_matches_old_sign():
    # old calculate_offset: offset = position when the mark was made - camera position over the mark
    st = C.offset_from_marks([(0, 0), (5, 5)], [(20.4, -2.0), (25.38, 3.02)])
    assert st.offset == pytest.approx((-20.39, 1.99)) and st.n == 2 and st.spread_mm < 0.05


def test_sharpness_and_still_image():
    rng = np.random.default_rng(2)
    sharp = rng.uniform(0, 255, (60, 80))
    blurred = (sharp + np.roll(sharp, 1, 0) + np.roll(sharp, 1, 1) + np.roll(sharp, 1, (0, 1))) / 4
    assert C.sharpness(sharp) > C.sharpness(blurred)
    assert C.frame_difference(sharp, sharp) == 0.0


def test_drift_measured_in_machine_mm():
    rng = np.random.default_rng(3)
    img = rng.normal(size=(240, 320))
    moved = np.roll(img, (0, 4), axis=(0, 1))
    A = np.eye(2) / 40.0
    d = C.measure_drift(img, moved, A)
    assert d.dx_px == pytest.approx(4, abs=0.05) and d.shift_mm == pytest.approx(0.1, abs=0.002)


def test_circle_fit_and_bego_targets():
    rng = np.random.default_rng(4)
    ang = rng.uniform(0, 2 * math.pi, 6)
    pts = np.column_stack([50 + 10 * np.cos(ang), 30 + 10 * np.sin(ang)]) + rng.normal(0, 0.01, (6, 2))
    fit = D.fit_circle(pts)
    assert fit.cx == pytest.approx(50, abs=0.02) and fit.cy == pytest.approx(30, abs=0.02) and fit.r == pytest.approx(10, abs=0.02)
    with pytest.raises(ValueError):
        D.fit_circle(pts[:2])
    g = ((1.0, 0.0), (0.0, -1.0))
    t = D.bego_camera_targets((50, 30), g, 0.0, np.array([[10.0, 0.0], [12.3, 0.0], [10.0, 2.3]]))
    assert np.allclose(t[0], (50, 30))
    assert np.linalg.norm(t[1] - t[0]) == pytest.approx(2.3) and np.linalg.norm(t[2] - t[0]) == pytest.approx(2.3)


def test_motion_difference_ignores_noise_and_flicker_but_sees_a_shift():
    """Real cameras have noise: the old raw difference (limit 2.0) never called a noisy frame still."""
    rng = np.random.default_rng(1)
    scene = np.kron(rng.random((60, 80)) * 120 + 60, np.ones((8, 8)))
    a = scene + rng.normal(0, 3, scene.shape)
    b = scene + 5 + rng.normal(0, 3, scene.shape)  # new noise and an exposure step
    assert C.frame_difference(a, b) > 2.0
    assert C.motion_difference(a, b) < 0.6
    shifted = np.roll(scene, 2, axis=1) + rng.normal(0, 3, scene.shape)
    assert C.motion_difference(a, shifted) > 1.5
