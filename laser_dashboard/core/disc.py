"""Bego phantom registration by the disc edge (design section 6.7). Pure numpy."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

import numpy as np


@dataclass(frozen=True)
class CircleFit:
    cx: float
    cy: float
    r: float
    rms: float
    n: int


def fit_circle(points: Sequence[Sequence[float]]) -> CircleFit:
    """Algebraic (Kasa) fit refined by a few Gauss-Newton steps on the geometric distance."""
    p = np.asarray(points, float).reshape(-1, 2)
    if len(p) < 3:
        raise ValueError("need at least 3 edge points")
    x, y = p[:, 0], p[:, 1]
    A = np.column_stack([x, y, np.ones_like(x)])
    b = x ** 2 + y ** 2
    sol, *_ = np.linalg.lstsq(A, b, rcond=None)
    cx, cy = sol[0] / 2, sol[1] / 2
    r = math.sqrt(max(sol[2] + cx ** 2 + cy ** 2, 1e-12))
    for _ in range(20):
        dx, dy = x - cx, y - cy
        d = np.hypot(dx, dy)
        d[d == 0] = 1e-12
        res = d - r
        J = np.column_stack([-dx / d, -dy / d, -np.ones_like(d)])
        step, *_ = np.linalg.lstsq(J, -res, rcond=None)
        cx, cy, r = cx + step[0], cy + step[1], r + step[2]
        if np.abs(step).max() < 1e-10:
            break
    res = np.hypot(x - cx, y - cy) - r
    return CircleFit(float(cx), float(cy), float(abs(r)), float(np.sqrt(np.mean(res ** 2))), len(p))


def bego_camera_targets(
    centre_xy: Sequence[float], g: Sequence[Sequence[float]], theta_deg: float, plan_xy: np.ndarray, plan_centre=(10.0, 0.0)
) -> np.ndarray:
    """Machine camera targets: T = C + G @ R(theta) @ (x - xc, -(y - yc)).

    The plan's +X is drawn along the image's +x and +Y along the image's up direction, so
    the overlay looks the same on screen as `bego_overlay.png`.
    """
    G = np.asarray(g, float)
    t = math.radians(theta_deg)
    R = np.array([[math.cos(t), -math.sin(t)], [math.sin(t), math.cos(t)]])
    p = np.asarray(plan_xy, float).reshape(-1, 2)
    v = np.column_stack([p[:, 0] - plan_centre[0], -(p[:, 1] - plan_centre[1])])
    return np.asarray(centre_xy, float) + v @ (G @ R).T
