"""Matching two microscope pictures of the same stone taken at different heights (scale and shift)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import cv2
import numpy as np

RADIUS_PX = 190  # only features this close to the crosshair: the tank floor beside the stone has another scale
MIN_MATCHES = 25


@dataclass(frozen=True)
class Match:
    M: np.ndarray  # 2x3 similarity: pixel in the first picture -> pixel in the second
    inliers: int
    rms_px: float


def _gray(img) -> np.ndarray:
    a = np.asarray(img)
    return a if a.ndim == 2 else cv2.cvtColor(a, cv2.COLOR_BGR2GRAY)


def match_similarity(first, second) -> Optional[Match]:
    """Similarity that maps `first` onto `second` around the picture centre, or None without a safe match."""
    a, b = _gray(first), _gray(second)
    h, w = a.shape
    mask = np.zeros((h, w), np.uint8)
    cv2.circle(mask, (w // 2, h // 2), RADIUS_PX, 255, -1)
    sift = cv2.SIFT_create(4000, contrastThreshold=0.02)
    ka, da = sift.detectAndCompute(a, mask)
    kb, db = sift.detectAndCompute(b, None)
    if da is None or db is None or len(ka) < MIN_MATCHES or len(kb) < MIN_MATCHES:
        return None
    pairs = [m[0] for m in cv2.BFMatcher().knnMatch(da, db, k=2) if len(m) == 2 and m[0].distance < 0.75 * m[1].distance]
    if len(pairs) < MIN_MATCHES:
        return None
    p = np.array([ka[m.queryIdx].pt for m in pairs], float)
    q = np.array([kb[m.trainIdx].pt for m in pairs], float)
    M, ok = cv2.estimateAffinePartial2D(p, q, method=cv2.RANSAC, ransacReprojThreshold=1.5, maxIters=5000, confidence=0.999)
    if M is None or int(ok.sum()) < MIN_MATCHES:
        return None
    k = ok.ravel().astype(bool)
    r = p[k] @ M[:, :2].T + M[:, 2] - q[k]
    return Match(M, int(k.sum()), float(np.sqrt(np.mean(np.sum(r ** 2, axis=1)))))
