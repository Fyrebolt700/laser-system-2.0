"""Camera calibration maths (design sections 3 and 6.2). Pure numpy.

Ported from the old `calibration_utils.py` (with its tests): `estimate_shift`,
`fit_affine`, `fit_pinhole`. New: camera geometry from known CNC moves (the automated
form of the old XY calibration tool), fiber offset statistics, sharpness and still-image
checks, and drift measurement.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional, Sequence

import numpy as np

# ----------------------------------------------------------------------------- ported helpers


def estimate_shift(img_a, img_b) -> tuple[float, float, float]:
    """Sub-pixel translation of img_b relative to img_a by phase correlation.

    Returns (dx_px, dy_px, peak). Positive dx = scene content moved RIGHT, positive dy =
    content moved DOWN. `peak` in (0, 1]; below about 0.1 the match is unreliable.
    """
    a = np.asarray(img_a, dtype=float)
    b = np.asarray(img_b, dtype=float)
    if a.shape != b.shape or a.ndim != 2:
        raise ValueError("estimate_shift needs two equal-shaped 2-D arrays")
    win = np.outer(np.hanning(a.shape[0]), np.hanning(a.shape[1]))
    a = (a - a.mean()) * win
    b = (b - b.mean()) * win

    cross = np.fft.fft2(b) * np.conj(np.fft.fft2(a))
    cross /= np.abs(cross) + 1e-12
    corr = np.fft.ifft2(cross).real

    iy, ix = np.unravel_index(np.argmax(corr), corr.shape)
    h, w = corr.shape

    def refine(vm, v0, vp):
        den = vm - 2 * v0 + vp
        return 0.0 if abs(den) < 1e-12 else 0.5 * (vm - vp) / den

    fx = refine(corr[iy, (ix - 1) % w], corr[iy, ix], corr[iy, (ix + 1) % w])
    fy = refine(corr[(iy - 1) % h, ix], corr[iy, ix], corr[(iy + 1) % h, ix])
    dx, dy = ix + fx, iy + fy
    if dx > w / 2:
        dx -= w
    if dy > h / 2:
        dy -= h
    return float(dx), float(dy), float(corr[iy, ix])


def fit_affine(moves_mm, shifts_px) -> dict:
    """Least-squares map shift_px = M @ move_mm (2x2, no translation)."""
    mv = np.asarray(moves_mm, dtype=float).reshape(-1, 2)
    sh = np.asarray(shifts_px, dtype=float).reshape(-1, 2)
    if len(mv) < 2 or len(mv) != len(sh):
        raise ValueError("need >= 2 matching move/shift pairs")
    if np.linalg.matrix_rank(mv) < 2:
        raise ValueError("moves must span both X and Y")
    Mt, *_ = np.linalg.lstsq(mv, sh, rcond=None)
    M = Mt.T
    cx, cy = M[:, 0], M[:, 1]
    ang_x = float(np.degrees(np.arctan2(cx[1], cx[0])))
    ang_y = float(np.degrees(np.arctan2(cy[1], cy[0])))
    between = float((ang_y - ang_x + 180.0) % 360.0 - 180.0)
    resid = sh - mv @ Mt
    return {"M": M,
            "px_per_mm_x": float(np.hypot(*cx)), "px_per_mm_y": float(np.hypot(*cy)),
            "angle_x_deg": ang_x, "angle_y_deg": ang_y, "angle_between_deg": between,
            "rms_px": float(np.sqrt(np.mean(resid ** 2)))}


def fit_pinhole(distance, px_per_mm_x, px_per_mm_y) -> Optional[dict]:
    """Fit mm_per_px = a * distance + b per axis (validation only, never extrapolation).

    a = 1 / f_px and b / a = c (label offset). Returns None with fewer than 2 points.
    """
    d = np.asarray(distance, float)
    if len(d) < 2:
        return None
    res: dict = {"n": int(len(d))}
    for ax, vals in (("x", px_per_mm_x), ("y", px_per_mm_y)):
        mm_px = 1.0 / np.asarray(vals, float)
        a, b = np.polyfit(d, mm_px, 1)
        resid_pct = 100.0 * (mm_px - (a * d + b)) / mm_px
        res[ax] = {"slope": float(a), "intercept": float(b),
                   "f_px": float(1.0 / a) if a > 0 else None,
                   "c_mm": float(b / a) if a != 0 else None,
                   "rms_pct": float(np.sqrt(np.mean(resid_pct ** 2))),
                   "max_pct": float(np.max(np.abs(resid_pct)))}
    res["aspect_pct"] = float(100.0 * np.mean(np.asarray(px_per_mm_x, float) / np.asarray(px_per_mm_y, float) - 1.0))
    return res


# ----------------------------------------------------------------------------- camera geometry


@dataclass(frozen=True)
class GeometryResult:
    g: tuple[tuple[float, float], tuple[float, float]]
    s: float  # px/mm
    rms_px: float
    min_peak: float
    angle_between_deg: float
    aspect: float  # px_per_mm_x / px_per_mm_y


def geometry_from_shifts(moves_mm: Sequence[Sequence[float]], shifts_px: Sequence[Sequence[float]], peaks: Sequence[float]) -> GeometryResult:
    """Camera geometry from known CNC moves and measured image shifts (CNC as the ruler).

    Moving the camera by d shifts the scene by -A^-1 d, so with shift = F @ d the map is
    A = -F^-1, the scale s = sqrt(|det F|) and G = A * s.
    """
    fit = fit_affine(moves_mm, shifts_px)
    F = fit["M"]
    s = math.sqrt(abs(float(np.linalg.det(F))))
    if s <= 0:
        raise ValueError("degenerate camera geometry")
    A = -np.linalg.inv(F)
    G = A * s
    return GeometryResult(
        g=((float(G[0, 0]), float(G[0, 1])), (float(G[1, 0]), float(G[1, 1]))),
        s=s, rms_px=fit["rms_px"], min_peak=float(min(peaks)) if len(peaks) else 0.0,
        angle_between_deg=fit["angle_between_deg"], aspect=fit["px_per_mm_x"] / fit["px_per_mm_y"],
    )


@dataclass(frozen=True)
class HeightResult:
    distance_mm: float  # W: at dz higher the scale is W / (W + dz) of what it was
    lean: tuple[float, float]  # mm the point under the crosshair moves on the stone per mm of height
    misfit_pct: float  # largest difference between a measured scale ratio and the fit


def heights_from_pictures(dz_mm: Sequence[float], similarities: Sequence, centre_px: Sequence[float], a_ref) -> HeightResult:
    """How the picture changes with the camera height, from the similarity (picture at h_ref -> picture dz higher)
    of each height. Far more exact than two scales measured with CNC moves: every feature of the stone counts."""
    dz = np.asarray(dz_mm, float)
    c, A = np.asarray(centre_px, float), np.asarray(a_ref, float)
    k = np.array([math.sqrt(abs(np.linalg.det(np.asarray(M, float)[:, :2]))) for M in similarities])
    inv_w = float(dz @ (1.0 / k - 1.0) / (dz @ dz))
    if not 1 / 500.0 < inv_w < 1 / 5.0:
        raise ValueError(f"the picture does not shrink with height as a camera's does (ratio {k[-1]:.4f} at {dz[-1]:.2f} mm)")
    fit = 1.0 / (1.0 + dz * inv_w)
    # the point under the crosshair at h_ref appears t px beside it, dz higher
    t = np.array([np.asarray(M, float) @ np.append(c, 1.0) - c for M in similarities])
    moved = -(t / k[:, None]) @ A.T
    lean = dz @ moved / (dz @ dz)
    return HeightResult(1.0 / inv_w, (float(lean[0]), float(lean[1])), float(100.0 * np.max(np.abs(k / fit - 1.0))))


def g_angle_deg(g) -> float:
    """Rotation of the machine X axis in the image (for 'camera was rotated' warnings)."""
    G = np.asarray(g, float)
    return float(math.degrees(math.atan2(G[1, 0], G[0, 0])))


def dsdh_from(h_values: Sequence[float], s_values: Sequence[float]) -> float:
    h = np.asarray(h_values, float)
    s = np.asarray(s_values, float)
    if len(h) < 2 or np.ptp(h) == 0:
        return 0.0
    return float(np.polyfit(h, s, 1)[0])


# ----------------------------------------------------------------------------- fiber offset


@dataclass(frozen=True)
class OffsetStats:
    offset: tuple[float, float]
    spread_mm: float  # max distance of a single measurement from the mean
    n: int


def offset_from_marks(fiber_positions: Sequence[Sequence[float]], camera_positions: Sequence[Sequence[float]]) -> OffsetStats:
    """o = fiber position when the mark was made - camera position centred on the mark (old calculate_offset)."""
    f = np.asarray(fiber_positions, float).reshape(-1, 2)
    c = np.asarray(camera_positions, float).reshape(-1, 2)
    if len(f) == 0 or len(f) != len(c):
        raise ValueError("need matching fiber and camera positions")
    d = f - c
    m = d.mean(0)
    spread = float(np.max(np.hypot(*(d - m).T))) if len(d) > 1 else 0.0
    return OffsetStats((float(m[0]), float(m[1])), spread, len(d))


def blend_offset(current: Sequence[float], measured: Sequence[float], n: int, average_mm: float,
                 min_weight: float = 0.3) -> tuple[tuple[float, float], int]:
    """New fiber offset from one crater: (offset, craters averaged into it).

    A difference above `average_mm` is a real change (or the first correction): taken in full. A smaller one is
    mostly click and positioning scatter, so it is averaged with the `n` craters before it: a running mean that
    keeps at least `min_weight` for the newest, so it still follows a slow drift."""
    cur, new = np.asarray(current, float), np.asarray(measured, float)
    if n <= 0 or float(np.hypot(*(new - cur))) > average_mm:
        return (float(new[0]), float(new[1])), 1
    out = cur + max(1.0 / (n + 1), min_weight) * (new - cur)
    return (float(out[0]), float(out[1])), n + 1


# ----------------------------------------------------------------------------- image measures


def to_gray(img) -> np.ndarray:
    a = np.asarray(img)
    if a.ndim == 3:
        a = a[..., :3].astype(float) @ np.array([0.114, 0.587, 0.299])  # BGR
    return a.astype(float)


def sharpness(img) -> float:
    """Variance of a 4-neighbour Laplacian (focus score; higher is sharper)."""
    g = to_gray(img)
    lap = -4 * g[1:-1, 1:-1] + g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:]
    return float(lap.var())


def frame_difference(img_a, img_b) -> float:
    """Mean absolute grey-level difference (raw pixels: camera noise alone gives about 1.1 x noise sigma)."""
    return float(np.mean(np.abs(to_gray(img_a) - to_gray(img_b))))


def _blocks(g: np.ndarray, k: int) -> np.ndarray:
    h, w = (g.shape[0] // k) * k, (g.shape[1] // k) * k
    b = g[:h, :w].reshape(h // k, k, w // k, k).mean(axis=(1, 3))
    return b - b.mean()


def motion_difference(img_a, img_b, block: int = 8) -> float:
    """How much the picture moved between two frames (ripples, vibration), ignoring camera noise and exposure.

    Mean absolute difference of 8 x 8 block averages with each frame's mean brightness removed. Averaging
    64 pixels divides the sensor noise by 8 (noise sigma 3 -> about 0.4), while a real shift of the picture
    survives (1 px -> about 2 on a textured stone). Auto-exposure flicker is removed with the mean.
    """
    return float(np.mean(np.abs(_blocks(to_gray(img_a), block) - _blocks(to_gray(img_b), block))))


@dataclass(frozen=True)
class DriftResult:
    dx_px: float
    dy_px: float
    peak: float
    shift_mm: float
    machine_dx: float
    machine_dy: float


def measure_drift(reference_img, current_img, a_matrix: np.ndarray) -> DriftResult:
    """Stone drift between the registration frame and a frame taken at the same pose.

    With the camera at the same pose, a feature at pixel u lies at machine pose + A (u - c);
    if it now appears at u + shift, the stone moved by A @ shift in machine mm.
    """
    dx, dy, peak = estimate_shift(to_gray(reference_img), to_gray(current_img))
    m = np.asarray(a_matrix, float) @ np.array([dx, dy])
    return DriftResult(dx, dy, peak, float(np.hypot(*m)), float(m[0]), float(m[1]))
