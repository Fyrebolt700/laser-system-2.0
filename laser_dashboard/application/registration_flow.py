"""From a registration matrix to machine targets, with the checks of design 7.6.

Stones: canvas -> live matrix M (Aligner, or landmarks) and the per-stone CameraSetting give
camera targets T_cam = pose + A(h)(u - c) and fiber targets T_fiber = T_cam + o.
Bego: the disc edge gives the centre; targets come from the plan around the disc centre.
Pure functions (numpy only) so they are tested without hardware.
"""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Optional, Sequence

import numpy as np

from laser_dashboard.core import frames
from laser_dashboard.core.disc import bego_camera_targets, fit_circle
from laser_dashboard.core.models import CameraSetting, Pose, RegistrationResult

BEGO_CENTRE = (10.0, 0.0)


class RegistrationError(RuntimeError):
    pass


class CorrectionTooLarge(RegistrationError):
    """The verification clicks move the plan further than the limit (the operator may allow it)."""


def _m_tuple(M) -> tuple:
    M = np.asarray(M, float)
    return tuple(tuple(float(v) for v in row) for row in M)


def live_pixels(plan, M: np.ndarray) -> dict[int, tuple[float, float]]:
    """Pulse positions on the live image: M . PlanTransform(CSV) (design: one canvas mapping)."""
    canvas = plan.transform.to_canvas([(p.x_mm, p.y_mm) for p in plan.pulses])
    live = frames.apply_affine(M, canvas)
    return {p.pulse_id: (float(u[0]), float(u[1])) for p, u in zip(plan.pulses, live)}


def targets_from_live(cs: CameraSetting, pose: Pose, h: float, live: dict[int, tuple[float, float]]
                      ) -> tuple[dict[int, tuple[float, float]], dict[int, tuple[float, float]]]:
    ids = list(live)
    u = np.array([live[i] for i in ids], float).reshape(-1, 2)
    cam = frames.camera_targets(cs, pose.xy(), h, u)
    cam_t = {i: (float(x), float(y)) for i, (x, y) in zip(ids, cam)}
    fib_t = {i: frames.fiber_target_xy(cs.offset, cam_t[i]) for i in ids}
    return cam_t, fib_t


def scale_check(cs: CameraSetting, h: float, live_px_per_mm: float, limit_pct: float) -> dict:
    expected = cs.scale(h)
    diff = 100.0 * (live_px_per_mm / expected - 1.0)
    return {"measured_px_per_mm": expected, "registration_px_per_mm": live_px_per_mm,
            "diff_pct": diff, "limit_pct": limit_pct, "ok": abs(diff) <= limit_pct}


def stone_result(plan, cs: CameraSetting, pose: Pose, h: float, M: np.ndarray, *, method: str, grade: str,
                 aligner_reliable: bool, inliers: Optional[int], residual_px: Optional[float], settings,
                 notes: Sequence[str] = (), metrics: Optional[dict] = None, offset_version: str = "") -> RegistrationResult:
    live_px_per_mm = frames.affine_scale(M) * plan.transform.px_per_mm
    sc = scale_check(cs, h, live_px_per_mm, settings.registration.scale_check_pct)
    notes = list(notes)
    reliable = aligner_reliable
    if not sc["ok"]:
        reliable = False
        notes.append(f"Scale check failed: registration {live_px_per_mm:.2f} px/mm vs measured {sc['measured_px_per_mm']:.2f} "
                     f"({sc['diff_pct']:+.1f} %, limit {sc['limit_pct']:.1f} %)")
    a_scale = 1.0 / cs.scale(h)
    residual_mm = residual_px * a_scale if residual_px is not None else None
    live = live_pixels(plan, M)
    cam_t, fib_t = targets_from_live(cs, pose, h, live) if reliable else ({}, {})
    return RegistrationResult(
        reliable=reliable, method=method, grade=grade, inliers=inliers, residual_px=residual_px, residual_mm=residual_mm,
        rotation_deg=frames.affine_rotation_deg(M), scale_px_per_mm=live_px_per_mm, matrix=_m_tuple(M),
        capture_pose=pose, stone_id=plan.stone_id, capture_height_mm=h,
        uncertainty_mm=residual_mm, metrics=metrics or {}, scale_check=sc, notes=tuple(notes),
        calibration_versions={"camera": cs.version}, camera_targets=cam_t, fiber_targets=fib_t,
        fiber_offset_version=offset_version)


def landmark_matrix(canvas_pts: Sequence[Sequence[float]], live_pts: Sequence[Sequence[float]]) -> tuple[np.ndarray, float]:
    """Similarity canvas -> live from >= 3 clicked pairs. Returns (M, rms_px)."""
    if len(canvas_pts) < 3 or len(canvas_pts) != len(live_pts):
        raise RegistrationError("Click at least 3 matching points (reference, then live)")
    M = frames.similarity_fit(canvas_pts, live_pts)
    pred = frames.apply_affine(M, canvas_pts)
    rms = float(np.sqrt(np.mean(np.sum((pred - np.asarray(live_pts, float)) ** 2, axis=1))))
    return M, rms


def corrected(result: RegistrationResult, plan, cs: CameraSetting, planned_px: Sequence[Sequence[float]],
              clicked_px: Sequence[Sequence[float]], max_mm: float) -> RegistrationResult:
    """Verification clicks (where the planned point really is on the live image) -> rigid correction of M."""
    C = frames.rigid_correction(planned_px, clicked_px)
    h = result.capture_height_mm
    moved = frames.apply_affine(C, planned_px) - np.asarray(planned_px, float)
    corr_mm = float(np.max(np.hypot(*moved.T))) / cs.scale(h) if len(moved) else 0.0
    if corr_mm > max_mm:
        raise CorrectionTooLarge(f"Correction {corr_mm:.3f} mm is larger than the limit {max_mm:.3f} mm: re-register instead")
    M = frames.compose(C, np.asarray(result.matrix, float))
    live = live_pixels(plan, M)
    cam_t, fib_t = targets_from_live(cs, result.capture_pose, h, live) if result.reliable else ({}, {})
    return replace(result, matrix=_m_tuple(M), camera_targets=cam_t, fiber_targets=fib_t,
                   notes=result.notes + (f"verification correction {corr_mm:.3f} mm from {len(planned_px)} point(s)",),
                   method=result.method + " + verified")


# ----------------------------------------------------------------------------- Bego


def bego_result(plan, cs: CameraSetting, pose: Pose, h: float, edge_px: Sequence[Sequence[float]], theta_deg: float,
                bego_settings, offset_version: str = "") -> RegistrationResult:
    fit = fit_circle(edge_px)
    s = cs.scale(h)
    r_mm = fit.r / s
    rms_mm = fit.rms / s
    notes = [f"disc radius {r_mm:.3f} mm from {fit.n} edge points (rms {rms_mm:.3f} mm)"]
    reliable = True
    if abs(r_mm - bego_settings.radius_mm) > bego_settings.radius_tolerance_mm:
        reliable = False
        notes.append(f"Radius {r_mm:.3f} mm differs from {bego_settings.radius_mm:.1f} mm by more than "
                     f"{bego_settings.radius_tolerance_mm:.2f} mm: check the scale (camera setup) or the clicks")
    if rms_mm > bego_settings.fit_max_rms_mm:
        reliable = False
        notes.append(f"Edge points do not lie on one circle (rms {rms_mm:.3f} mm): click on the disc edge")
    centre = frames.camera_target(cs, pose.xy(), h, (fit.cx, fit.cy))
    plan_xy = np.array([(p.x_mm, p.y_mm) for p in plan.pulses], float)
    cam = bego_camera_targets(centre, cs.g, theta_deg, plan_xy, BEGO_CENTRE)
    ids = [p.pulse_id for p in plan.pulses]
    cam_t = {i: (float(x), float(y)) for i, (x, y) in zip(ids, cam)} if reliable else {}
    fib_t = {i: frames.fiber_target_xy(cs.offset, cam_t[i]) for i in cam_t}
    # plan (x, -y) mm -> live px: u = u_centre + s R(theta) ((x, -y) - (10, 0))
    t = math.radians(theta_deg)
    R = np.array([[math.cos(t), -math.sin(t)], [math.sin(t), math.cos(t)]]) * s
    off = np.array([fit.cx, fit.cy]) - R @ np.array([BEGO_CENTRE[0], -BEGO_CENTRE[1]])
    M = np.hstack([R, off[:, None]])
    return RegistrationResult(
        reliable=reliable, method="disc-edge", grade="DISC" if reliable else "BAD", inliers=fit.n, residual_px=fit.rms,
        residual_mm=rms_mm, rotation_deg=theta_deg, scale_px_per_mm=s, matrix=_m_tuple(M), capture_pose=pose,
        stone_id=plan.stone_id, capture_height_mm=h, uncertainty_mm=rms_mm,
        metrics={"radius_mm": r_mm, "centre_px": [fit.cx, fit.cy], "centre_machine": [float(centre[0]), float(centre[1])]},
        scale_check={"radius_mm": r_mm, "expected_mm": bego_settings.radius_mm}, notes=tuple(notes),
        calibration_versions={"camera": cs.version}, camera_targets=cam_t, fiber_targets=fib_t,
        fiber_offset_version=offset_version)


def bego_live_pixels(plan, M) -> dict[int, tuple[float, float]]:
    pts = np.array([(p.x_mm, -p.y_mm) for p in plan.pulses], float)
    live = frames.apply_affine(M, pts)
    return {p.pulse_id: (float(u[0]), float(u[1])) for p, u in zip(plan.pulses, live)}


def pulse_live_pixels(plan, result: RegistrationResult) -> dict[int, tuple[float, float]]:
    if result.method.startswith("disc-edge"):
        return bego_live_pixels(plan, result.matrix)
    return live_pixels(plan, np.asarray(result.matrix, float))


def with_operator_override(result: RegistrationResult, plan, cs: CameraSetting) -> RegistrationResult:
    """The operator uses a registration that is not reliable: publish the targets its matrix gives. It stays
    marked as not reliable, so the status strip and the session record show what it is."""
    h = result.capture_height_mm if result.capture_height_mm is not None else cs.h_ref
    cam_t, fib_t = targets_from_live(cs, result.capture_pose, h, pulse_live_pixels(plan, result))
    if not np.all(np.isfinite(np.array(list(fib_t.values()), float))):
        raise RegistrationError("This registration gives no usable positions: register again")
    return replace(result, overridden=True, camera_targets=cam_t, fiber_targets=fib_t,
                   notes=result.notes + ("accepted by the operator although it is not reliable",))


def crater_error_mm(cs: CameraSetting, h: float, clicked_px: Sequence[float]) -> float:
    """Camera centred on the planned point: the crater's distance from the crosshair, in mm."""
    c = frames.reference_pixel(cs.width, cs.height)
    d = frames.a_matrix(cs, h) @ (np.asarray(clicked_px, float) - c)
    return float(np.hypot(*d))
