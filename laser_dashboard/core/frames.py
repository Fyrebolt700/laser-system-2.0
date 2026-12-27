"""Coordinate chain P -> C -> L -> M (design section 3). Pure numpy, no Qt, no OpenCV.

- P: plan mm (+Y up, origin at fiducial A)
- C: overlay canvas px (+Y down)            P -> C : PlanTransform (from the CSV)
- L: live microscope px (640 x 480)         C -> L : registration matrix M (2 x 3)
- M: machine mm (GRBL machine coordinates)  L -> M : A(h) = G / s(h) around the reference pixel c

A(h) converts an image offset (u - c) into the machine move that puts the camera's
reference pixel on that point. The fiber target is the camera target plus the offset o.
"""

from __future__ import annotations

import math
from typing import Iterable, Sequence

import numpy as np

from laser_dashboard.core.models import CameraSetting


def reference_pixel(width: int = 640, height: int = 480) -> np.ndarray:
    """Crosshair c: centre of the pixel grid with pixel centres at integer coordinates."""
    return np.array([(width - 1) / 2.0, (height - 1) / 2.0])


def a_matrix(cs: CameraSetting, h: float) -> np.ndarray:
    return np.asarray(cs.g, float) / cs.scale(h)


def _looking_at(cs: CameraSetting, pose_xy: Sequence[float], h: float) -> np.ndarray:
    """The point under the crosshair at height h, as the camera XY that has it under the crosshair at h_ref."""
    return np.asarray(pose_xy, float) + np.asarray(cs.lean, float) * (h - cs.h_ref)


def camera_target(cs: CameraSetting, pose_xy: Sequence[float], h: float, u: Sequence[float]) -> np.ndarray:
    """Machine XY that puts the camera reference pixel, at the focus height h_ref, on image point u seen from
    pose_xy at height h. (The fiber offset is measured at h_ref too.)"""
    c = reference_pixel(cs.width, cs.height)
    return _looking_at(cs, pose_xy, h) + a_matrix(cs, h) @ (np.asarray(u, float) - c)


def camera_targets(cs: CameraSetting, pose_xy: Sequence[float], h: float, u: np.ndarray) -> np.ndarray:
    c = reference_pixel(cs.width, cs.height)
    u = np.asarray(u, float).reshape(-1, 2)
    return _looking_at(cs, pose_xy, h) + (u - c) @ a_matrix(cs, h).T


def project(cs: CameraSetting, pose_xy: Sequence[float], h: float, machine_xy: np.ndarray) -> np.ndarray:
    """Where machine points appear in the live image when the camera is at pose_xy, height h."""
    c = reference_pixel(cs.width, cs.height)
    inv = np.linalg.inv(a_matrix(cs, h))
    d = np.asarray(machine_xy, float).reshape(-1, 2) - _looking_at(cs, pose_xy, h)
    return c + d @ inv.T


def fiber_target(cs: CameraSetting, camera_xy: Sequence[float]) -> np.ndarray:
    return np.asarray(camera_xy, float) + np.asarray(cs.offset, float)


def fiber_target_xy(offset: Sequence[float], camera_xy: Sequence[float]) -> tuple[float, float]:
    """Machine XY that puts the fiber where the camera reference pixel is now looking."""
    return (float(camera_xy[0]) + float(offset[0]), float(camera_xy[1]) + float(offset[1]))


def camera_position_over(cs: CameraSetting, fiber_xy: Sequence[float]) -> np.ndarray:
    """Camera position that looks at the point the fiber is (or was) on."""
    return np.asarray(fiber_xy, float) - np.asarray(cs.offset, float)


def parallax_corrected(
    cs: CameraSetting, pose_xy: Sequence[float], h_capture: float, h_local: float, u: Sequence[float]
) -> tuple[np.ndarray, float]:
    """Camera target recomputed with the local height; returns (target, correction_mm)."""
    t0 = camera_target(cs, pose_xy, h_capture, u)
    t1 = camera_target(cs, pose_xy, h_local, u)
    return t1, float(np.hypot(*(t1 - t0)))


def apply_affine(M: np.ndarray, pts: np.ndarray) -> np.ndarray:
    M = np.asarray(M, float)
    pts = np.asarray(pts, float).reshape(-1, 2)
    return pts @ M[:, :2].T + M[:, 2]


def compose(M_outer: np.ndarray, M_inner: np.ndarray) -> np.ndarray:
    """2x3 affine of outer(inner(x))."""
    a = np.vstack([np.asarray(M_outer, float), [0, 0, 1]])
    b = np.vstack([np.asarray(M_inner, float), [0, 0, 1]])
    return (a @ b)[:2]


def affine_scale(M: np.ndarray) -> float:
    M = np.asarray(M, float)
    return float(math.sqrt(abs(np.linalg.det(M[:, :2]))))


def affine_rotation_deg(M: np.ndarray) -> float:
    M = np.asarray(M, float)
    return float(math.degrees(math.atan2(M[1, 0], M[0, 0])))


def similarity_fit(src: np.ndarray, dst: np.ndarray, allow_reflection: bool = False) -> np.ndarray:
    """Least-squares similarity (Umeyama) mapping src -> dst; 2x3."""
    src = np.asarray(src, float).reshape(-1, 2)
    dst = np.asarray(dst, float).reshape(-1, 2)
    if len(src) < 2 or len(src) != len(dst):
        raise ValueError("need at least 2 matching points")
    ms, md = src.mean(0), dst.mean(0)
    a, b = src - ms, dst - md
    cov = b.T @ a / len(src)
    U, S, Vt = np.linalg.svd(cov)
    d = np.eye(2)
    if not allow_reflection and np.linalg.det(U @ Vt) < 0:
        d[1, 1] = -1
    R = U @ d @ Vt
    var = (a ** 2).sum() / len(src)
    s = float(np.trace(np.diag(S) @ d) / var) if var > 0 else 1.0
    t = md - s * R @ ms
    return np.hstack([s * R, t[:, None]])


def rigid_correction(planned_px: Iterable[Sequence[float]], clicked_px: Iterable[Sequence[float]]) -> np.ndarray:
    """2x3 rigid (rotation + translation) correction from verification clicks; translation only for one point."""
    p = np.asarray(list(planned_px), float).reshape(-1, 2)
    q = np.asarray(list(clicked_px), float).reshape(-1, 2)
    if len(p) == 0:
        return np.array([[1.0, 0, 0], [0, 1.0, 0]])
    if len(p) == 1:
        d = q[0] - p[0]
        return np.array([[1.0, 0, d[0]], [0, 1.0, d[1]]])
    M = similarity_fit(p, q)
    s = affine_scale(M)
    R = M[:, :2] / s
    t = q.mean(0) - R @ p.mean(0)
    return np.hstack([R, t[:, None]])
