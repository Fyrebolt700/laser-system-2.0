"""Registration core for the Stone Alignment Workbench.

Everything here is GUI-free so it can be tested or scripted on its own.

COORDINATE CONVENTIONS (important - read once)
----------------------------------------------
* "canvas"  = the pixel grid of <n>_overlay.png / <n>_silhouette.png / <n>_annotated.png
              (e.g. 2082x1514). 2.jpg is the same picture at a different size
              (it is resized to the canvas; no rotation).
* "live"    = the pixel grid of the positioning-camera image (e.g. 640x480).
* "plan mm" = coordinates in <n>_coords.txt (+Y up, origin at fiducial A).
* Every registration result is a 2x3 affine matrix M mapping canvas -> live:
        live_xy = M @ [canvas_x, canvas_y, 1]
  and is constrained to a similarity (rotation + uniform scale + translation).
* plan mm -> canvas uses the plan transform (A pixel, px/mm, rotation), applied
  to (x_mm, -y_mm) because the canvas y axis points down.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------
def odd(v: int) -> int:
    v = max(1, int(v))
    return v if v % 2 else v + 1


def to3(M: np.ndarray) -> np.ndarray:
    return np.vstack([M, [0, 0, 1]])


def apply_M(M: np.ndarray, pts) -> np.ndarray:
    pts = np.asarray(pts, float).reshape(-1, 2)
    return pts @ M[:, :2].T + M[:, 2]


def M_scale(M: np.ndarray) -> float:
    return float(math.sqrt(abs(np.linalg.det(M[:, :2]))))


def M_rot_deg(M: np.ndarray) -> float:
    """Rotation in degrees, positive = clockwise on screen (image y points down)."""
    return float(math.degrees(math.atan2(M[1, 0], M[0, 0])))


def similarity_M(s: float, rot_deg: float, centre_src, centre_dst) -> np.ndarray:
    """p' = s*R(rot)*(p - centre_src) + centre_dst ; rot positive = clockwise on screen."""
    r = math.radians(rot_deg)
    a, b = s * math.cos(r), s * math.sin(r)
    R = np.array([[a, -b], [b, a]])
    off = np.asarray(centre_dst, float) - R @ np.asarray(centre_src, float)
    return np.hstack([R, off[:, None]])


def umeyama(src, dst):
    """Least-squares similarity (rotation+uniform scale+translation) src->dst, n>=2."""
    src = np.asarray(src, float)
    dst = np.asarray(dst, float)
    mu_s, mu_d = src.mean(0), dst.mean(0)
    s0, d0 = src - mu_s, dst - mu_d
    var = (s0 ** 2).sum() / len(src)
    cov = d0.T @ s0 / len(src)
    U, D, Vt = np.linalg.svd(cov)
    S = np.eye(2)
    if np.linalg.det(U) * np.linalg.det(Vt) < 0:
        S[1, 1] = -1
    R = U @ S @ Vt
    scale = (D * np.diag(S)).sum() / max(var, 1e-12)
    t = mu_d - scale * R @ mu_s
    return np.hstack([scale * R, t[:, None]])


# --------------------------------------------------------------------------
# Segmentation of the brown "exposed face"
# --------------------------------------------------------------------------
@dataclass
class SegParams:
    mode: str = "Brown face (a*, L)"   # or "Whole stone vs background (b*)"
    a_min: int = 137          # brown mode: Lab a* minimum (brown is high, cream/marker ~128)
    l_max: int = 125          # brown mode: Lab L maximum (cream rim is bright, face is dark)
    b_min: int = 0            # b* mode: threshold on Lab b* (yellow-blue); 0 = automatic (Otsu)
    invert: bool = False      # b* mode: stone is BLUER than the background instead of yellower
    blur_sigma: float = 0.0
    open_k: int = 3
    close_k: int = 7
    grow_px: int = 0          # +dilate / -erode the final mask (compensates systematic bias)
    keep_largest: bool = True
    fill_holes: bool = True


MODE_BROWN = "Brown face (a*, L)"
MODE_BSTAR = "Whole stone vs background (b*)"


def segment_face(img_bgr: np.ndarray, p: SegParams) -> np.ndarray:
    img = img_bgr
    sigma = p.blur_sigma
    if p.mode == MODE_BSTAR:
        sigma = max(sigma, 1.5)   # b* is noisy on small camera images; Otsu needs it smooth
    if sigma > 0:
        img = cv2.GaussianBlur(img, (0, 0), sigma)
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    L, a, b = cv2.split(lab)
    if p.mode == MODE_BSTAR:
        thr = p.b_min
        if thr <= 0:
            thr, _ = cv2.threshold(b, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        m = ((b < thr) if p.invert else (b >= thr)).astype(np.uint8) * 255
    else:
        m = ((a >= p.a_min) & (L < p.l_max)).astype(np.uint8) * 255
    if p.open_k > 1:
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (odd(p.open_k),) * 2))
    if p.close_k > 1:
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (odd(p.close_k),) * 2))
    if p.keep_largest:
        n, lb, st, _ = cv2.connectedComponentsWithStats(m)
        if n > 1:
            m = ((lb == 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))) * 255).astype(np.uint8)
    if p.fill_holes:
        cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        m = np.zeros_like(m)
        cv2.drawContours(m, cs, -1, 255, cv2.FILLED)
    if p.grow_px:
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * abs(p.grow_px) + 1,) * 2)
        m = cv2.dilate(m, k) if p.grow_px > 0 else cv2.erode(m, k)
    return m


def silhouette_to_mask(sil: np.ndarray) -> np.ndarray:
    """255 = stone. Handles either polarity by assuming the stone is the smaller region."""
    if sil.ndim == 3:
        sil = cv2.cvtColor(sil[:, :, :3], cv2.COLOR_BGR2GRAY)
    m = (sil < 128).astype(np.uint8) * 255
    if cv2.countNonZero(m) > 0.5 * m.size:
        m = 255 - m
    return m


# --------------------------------------------------------------------------
# Treatment plan (pulses, plan->canvas transform)
# --------------------------------------------------------------------------
@dataclass
class Pulse:
    id: int
    x_mm: float
    y_mm: float
    energy_j: float = 0.0
    duration_us: float = 0.0
    crater_mm: float = 0.5


_PULSE_RE = re.compile(
    r"Pulse\s+(\d+):\s*\(\s*([-\d.]+)\s*,\s*([-\d.]+)\s*\)\s*mm\s+([\d.]+)\s*J,\s*([\d.]+)\s*us,\s*crater\s*([\d.]+)\s*mm")


def parse_coords(path: Path) -> list[Pulse]:
    out = []
    for line in Path(path).read_text(encoding="utf-8", errors="ignore").splitlines():
        m = _PULSE_RE.search(line)
        if m:
            out.append(Pulse(int(m[1]), float(m[2]), float(m[3]), float(m[4]), float(m[5]), float(m[6])))
    return out


@dataclass
class PlanTransform:
    """plan mm -> canvas px.   canvas = A + s * R(rot) @ (x, -y)."""
    ax: float = 378.15
    ay: float = 745.30
    px_per_mm: float = 191.77
    rot_deg: float = -3.68

    def matrix(self) -> np.ndarray:
        r = math.radians(self.rot_deg)
        s = self.px_per_mm
        return np.array([[s * math.cos(r), -s * math.sin(r), self.ax],
                         [s * math.sin(r), s * math.cos(r), self.ay]])

    def to_canvas(self, pulses: list[Pulse]) -> np.ndarray:
        pts = np.array([[p.x_mm, -p.y_mm] for p in pulses], float)
        return apply_M(self.matrix(), pts)


def detect_overlay_circles(overlay_rgba: np.ndarray, min_r=20, max_r=300):
    """Find coloured pulse circles in the transparent overlay. Returns [(x, y, r_px)]."""
    if overlay_rgba.ndim != 3 or overlay_rgba.shape[2] != 4:
        return []
    alpha = overlay_rgba[:, :, 3] > 128
    hsv = cv2.cvtColor(overlay_rgba[:, :, :3], cv2.COLOR_BGR2HSV)
    sat = ((hsv[:, :, 1] > 120) & (hsv[:, :, 2] > 120) & alpha).astype(np.uint8) * 255
    merged = cv2.dilate(sat, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
    n, lb, st, _ = cv2.connectedComponentsWithStats(merged)
    out = []
    for i in range(1, n):
        if st[i, cv2.CC_STAT_AREA] < 400:
            continue
        ys, xs = np.nonzero((lb == i) & (sat > 0))
        if len(xs) < 30:
            continue
        (x, y), r = cv2.minEnclosingCircle(np.column_stack([xs, ys]).astype(np.float32))
        if min_r <= r <= max_r:
            out.append((float(x), float(y), float(r)))
    return out


def fit_plan_from_overlay(overlay_rgba: np.ndarray, pulses: list[Pulse], time_limit_s: float = 6.0):
    """Recover (A pixel, px/mm, rotation) by matching overlay circles to coords.txt pulses.

    Circle radius (= crater size) gives a scale cue. Hypotheses are generated from a few
    anchor circles x all other circles x all pulse pairs (not all circle pairs), scored with
    vectorised numpy, with an early exit and a hard time limit, so it stays fast for 50+ pulses.
    Returns (PlanTransform, n_inliers, rms_px) or None.
    """
    import time
    cands = detect_overlay_circles(overlay_rgba)
    if len(cands) < 3 or len(pulses) < 3:
        return None
    q = np.array([[p.x_mm, -p.y_mm] for p in pulses])
    d = np.array([p.crater_mm for p in pulses])
    C = np.array([[c[0], c[1]] for c in cands])
    Rr = np.array([c[2] for c in cands])
    n_q, n_c = len(q), len(C)
    good_enough = int(0.9 * min(n_q, n_c))
    t0 = time.time()
    best = None   # (n_pairs, s, phi, t)
    # anchors: circles nearest the centroid are the least likely to be spurious edge detections
    order = np.argsort(np.linalg.norm(C - C.mean(0), axis=1))
    for i in order[:4]:
        for j in range(n_c):
            if j == i:
                continue
            V = C[j] - C[i]
            Vn = np.linalg.norm(V)
            for k in range(n_q):
                for l in range(n_q):
                    if k == l:
                        continue
                    u = q[l] - q[k]
                    un = np.linalg.norm(u)
                    if un < 1e-6:
                        continue
                    s = Vn / un
                    if abs(2 * Rr[i] / d[k] - s) > 0.10 * s or abs(2 * Rr[j] / d[l] - s) > 0.10 * s:
                        continue
                    phi = math.atan2(V[1], V[0]) - math.atan2(u[1], u[0])
                    Rm = s * np.array([[math.cos(phi), -math.sin(phi)], [math.sin(phi), math.cos(phi)]])
                    t = C[i] - Rm @ q[k]
                    pred = q @ Rm.T + t                                   # (n_q, 2)
                    dist = np.linalg.norm(pred[:, None, :] - C[None, :, :], axis=2)   # (n_q, n_c)
                    near = dist.argmin(1)
                    ok = (dist[np.arange(n_q), near] < 8) & (np.abs(2 * Rr[near] / d - s) < 0.12 * s)
                    cnt = int(ok.sum())
                    if best is None or cnt > best[0]:
                        best = (cnt, np.flatnonzero(ok), near[ok])
                        if cnt >= good_enough:
                            break
                if best is not None and best[0] >= good_enough:
                    break
            if best is not None and best[0] >= good_enough:
                break
            if time.time() - t0 > time_limit_s:
                break
        if (best is not None and best[0] >= good_enough) or time.time() - t0 > time_limit_s:
            break
    if best is None or best[0] < 3:
        return None
    qi, ci = best[1], best[2]
    M = umeyama(q[qi], C[ci])
    rot = math.degrees(math.atan2(M[1, 0], M[0, 0]))
    rms = float(np.sqrt(((apply_M(M, q[qi]) - C[ci]) ** 2).sum(1).mean()))
    return PlanTransform(float(M[0, 2]), float(M[1, 2]), M_scale(M), rot), len(qi), rms


# --------------------------------------------------------------------------
# Registration results
# --------------------------------------------------------------------------
@dataclass
class RegResult:
    method: str
    M: np.ndarray                      # canvas -> live (2x3)
    score: float = 0.0                 # method specific (IoU for shape, inliers for SIFT)
    info: dict = field(default_factory=dict)
    debug: dict = field(default_factory=dict)   # images / arrays for the viewer (not saved)

    @property
    def scale(self):
        return M_scale(self.M)

    @property
    def rot_deg(self):
        return M_rot_deg(self.M)


def mask_iou(ref_mask_canvas: np.ndarray, M: np.ndarray, live_mask: np.ndarray) -> float:
    h, w = live_mask.shape
    s = M_scale(M)
    g = min(1.0, max(0.1, 1.5 * s))
    small = cv2.resize(ref_mask_canvas, None, fx=g, fy=g, interpolation=cv2.INTER_AREA)
    Mg = M @ np.diag([1 / g, 1 / g, 1.0])
    wm = cv2.warpAffine(small, Mg[:2], (w, h), flags=cv2.INTER_LINEAR) > 127
    lm = live_mask > 127
    return float((wm & lm).sum() / max(1, (wm | lm).sum()))


def boundary_residuals(ref_mask_canvas: np.ndarray, M: np.ndarray, live_mask: np.ndarray, n_pts=600):
    """Distance (live px) from the transformed reference outline to the nearest live-mask boundary."""
    cs, _ = cv2.findContours(ref_mask_canvas, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not cs:
        return np.zeros((0, 2)), np.zeros(0)
    c = max(cs, key=cv2.contourArea).reshape(-1, 2).astype(np.float32)
    c = c[np.linspace(0, len(c) - 1, min(n_pts, len(c))).astype(int)]
    edge = cv2.morphologyEx(live_mask, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))
    dt = cv2.distanceTransform(255 - edge, cv2.DIST_L2, 3)
    pts = apply_M(M, c)
    h, w = dt.shape
    ix = np.clip(np.round(pts[:, 0]).astype(int), 0, w - 1)
    iy = np.clip(np.round(pts[:, 1]).astype(int), 0, h - 1)
    d = dt[iy, ix].copy()
    d[(pts[:, 0] < 0) | (pts[:, 0] >= w) | (pts[:, 1] < 0) | (pts[:, 1] >= h)] = 99.0
    return pts, d


# --------------------------------------------------------------------------
# Method 1: shape (mask) registration - coarse exhaustive search + local refine
# --------------------------------------------------------------------------
@dataclass
class ShapeParams:
    scale_min: float = 0.12       # canvas->live scale range (live px per canvas px)
    scale_max: float = 0.30
    scale_step: float = 0.01
    angle_step: float = 4.0       # degrees, full 360 search
    refine_metric: str = "IoU"    # "IoU" | "Trimmed chamfer" | "IoU then chamfer"
    chamfer_keep: float = 0.80    # fraction of outline points kept (rest = unreliable boundary)
    top_candidates: int = 3       # distinct coarse poses that get refined
    work_scale: float = 0.5       # coarse search runs on live mask * this factor (speed)


def _rot_scale_matrix(s, rot_deg):
    r = math.radians(rot_deg)
    return s * np.array([[math.cos(r), -math.sin(r)], [math.sin(r), math.cos(r)]])


def register_shape(ref_mask: np.ndarray, live_mask: np.ndarray, sp: ShapeParams, progress=None) -> RegResult:
    H, W = live_mask.shape
    ys, xs = np.nonzero(ref_mask)
    if len(xs) < 100 or cv2.countNonZero(live_mask) < 100:
        raise ValueError("Reference or live mask is (nearly) empty - fix segmentation first.")
    c0 = np.array([xs.mean(), ys.mean()])

    def M_of(rot, s, t):  # centroid of ref maps to t (live coords)
        R = _rot_scale_matrix(s, rot)
        return np.hstack([R, (np.asarray(t) - R @ c0)[:, None]])

    # ---- coarse: IoU map via matchTemplate for every (angle, scale)
    w = min(sp.work_scale, 320.0 / max(H, W))   # keep the coarse search cheap for big live images
    lw = cv2.resize(live_mask, None, fx=w, fy=w, interpolation=cv2.INTER_AREA)
    lf = (lw > 127).astype(np.float32)
    A_l = float(lf.sum())
    g = 0.25
    ref_small = cv2.resize(ref_mask, None, fx=g, fy=g, interpolation=cv2.INTER_AREA)
    # crop to the stone's bounding box: otherwise the empty canvas margins make every rotated
    # template too large to fit inside the live image at larger scales
    yy, xx = np.nonzero(ref_small > 20)
    x0, y0 = max(0, xx.min() - 2), max(0, yy.min() - 2)
    ref_small = ref_small[y0:yy.max() + 3, x0:xx.max() + 3]
    c0g = c0 * g - np.array([x0, y0])
    rh, rw = ref_small.shape
    corners = np.array([[0, 0], [rw, 0], [rw, rh], [0, rh]], float)
    scales = np.arange(sp.scale_min, sp.scale_max + 1e-9, max(0.002, sp.scale_step))
    angles = np.arange(0, 360, max(1.0, sp.angle_step))
    cands = []
    total = len(scales) * len(angles)
    done = 0
    for s in scales:
        for a in angles:
            R = _rot_scale_matrix(s * w / g, a)
            cp = corners @ R.T
            mn = cp.min(0)
            tw, th = int(math.ceil(cp[:, 0].max() - mn[0])) + 1, int(math.ceil(cp[:, 1].max() - mn[1])) + 1
            done += 1
            if tw >= lf.shape[1] or th >= lf.shape[0] or tw < 4 or th < 4:
                continue
            Mt = np.hstack([R, (-mn)[:, None]])
            tpl = (cv2.warpAffine(ref_small, Mt, (tw, th), flags=cv2.INTER_LINEAR) > 127).astype(np.float32)
            inter = cv2.matchTemplate(lf, tpl, cv2.TM_CCORR)
            iou_map = inter / np.maximum(A_l + tpl.sum() - inter, 1.0)
            _, mv, _, ml = cv2.minMaxLoc(iou_map)
            # where does the ref centroid land (work coords)?
            cen_w = (R @ c0g) - mn + np.array(ml, float)
            cands.append((float(mv), float(a), float(s), cen_w / w))
        if progress:
            progress(0.5 * done / total)
    if not cands:
        raise ValueError("No coarse candidates fit inside the live image. Check the scale range.")
    cands.sort(key=lambda c: -c[0])

    # distinct poses (different angle or scale or place) for refinement + uniqueness measure
    distinct = []
    for c in cands:
        if all(min(abs((c[1] - d[1] + 180) % 360 - 180), 999) > 15 or np.linalg.norm(c[3] - d[3]) > 25 for d in distinct):
            distinct.append(c)
        if len(distinct) >= max(2, sp.top_candidates):
            break
    coarse_iou = [d[0] for d in distinct]

    # ---- refine
    live_edge = cv2.morphologyEx(live_mask, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))
    dt = cv2.distanceTransform(255 - live_edge, cv2.DIST_L2, 3)
    cs, _ = cv2.findContours(ref_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    cont = max(cs, key=cv2.contourArea).reshape(-1, 2).astype(np.float32)
    cont = cont[np.linspace(0, len(cont) - 1, min(500, len(cont))).astype(int)]

    def score_iou(p):
        return mask_iou(ref_mask, M_of(p[0], p[1], p[2:4]), live_mask)

    def score_chamfer(p):
        pts = apply_M(M_of(p[0], p[1], p[2:4]), cont)
        ix = np.clip(np.round(pts[:, 0]).astype(int), 0, W - 1)
        iy = np.clip(np.round(pts[:, 1]).astype(int), 0, H - 1)
        d = np.sort(dt[iy, ix])
        k = max(5, int(len(d) * sp.chamfer_keep))
        return -float(d[:k].mean())

    def pattern(p0, score, steps0):
        p = np.array(p0, float)
        steps = np.array(steps0, float)
        s_ = score(p)
        for _ in range(80):
            improved = False
            for i in range(4):
                for sgn in (1, -1):
                    q = p.copy()
                    q[i] += sgn * steps[i]
                    sq = score(q)
                    if sq > s_ + 1e-7:
                        p, s_, improved = q, sq, True
            if not improved:
                steps *= 0.5
                if steps[2] < 0.03:
                    break
        return p, s_

    steps0 = [2.0, 0.01, 3.0, 3.0]
    refined = []
    for i, c in enumerate(distinct):
        p0 = [c[1], c[2], c[3][0], c[3][1]]
        if sp.refine_metric == "Trimmed chamfer":
            p, _ = pattern(p0, score_chamfer, steps0)
        elif sp.refine_metric == "IoU then chamfer":
            p, _ = pattern(p0, score_iou, steps0)
            p, _ = pattern(p, score_chamfer, [0.5, 0.003, 1.0, 1.0])
        else:
            p, _ = pattern(p0, score_iou, steps0)
        refined.append((score_iou(p), p))
        if progress:
            progress(0.5 + 0.5 * (i + 1) / len(distinct))
    refined.sort(key=lambda r: -r[0])
    iou, p = refined[0]
    M = M_of(p[0], p[1], p[2:4])
    # Uniqueness: best coarse IoU minus the best coarse IoU of a genuinely DIFFERENT pose
    # (different rotation, scale or position than the refined winner). Small = ambiguous.
    def distinct_from_best(c):
        da = abs((c[1] - p[0] + 180) % 360 - 180)
        return da > 15 or abs(c[2] / p[1] - 1) > 0.15 or np.linalg.norm(c[3] - p[2:4]) > 40
    rivals = [c for c in cands if distinct_from_best(c)]
    runner = rivals[0][0] if rivals else 0.0
    res = RegResult("Shape (mask IoU)", M, score=iou)
    res.info.update(
        coarse_top_iou=round(cands[0][0], 3),
        runner_up_iou=round(runner, 3),
        uniqueness=round(cands[0][0] - runner, 3),
        runner_up_rot_deg=round(rivals[0][1], 1) if rivals else None,
        candidates_refined=len(refined),
    )
    return res


# --------------------------------------------------------------------------
# Method 2: SIFT texture matching (kept for comparison; weak at this resolution)
# --------------------------------------------------------------------------
@dataclass
class SiftParams:
    contrast_threshold: float = 0.01
    ratio: float = 0.80
    ransac_px: float = 4.0
    clahe_clip: float = 3.0
    use_ref_mask: bool = True       # only detect inside the (dilated) reference silhouette
    mask_dilate_px: int = 60        # dilation of that silhouette, in canvas px
    hints: tuple = (0.2,)           # canvas->live scales to try (reference is resized to each, best wins)
    max_side: int = 1280            # live image is shrunk to this for matching (speed / memory)
    early_inliers: int = 60         # stop trying further scale hints once this many inliers are found


def _convex_area(pts: np.ndarray) -> float:
    return float(cv2.contourArea(cv2.convexHull(pts.astype(np.float32)))) if len(pts) >= 3 else 0.0


def register_sift(ref_bgr_canvas: np.ndarray, ref_mask: np.ndarray | None, live_bgr: np.ndarray,
                  sp: SiftParams) -> RegResult:
    if not hasattr(cv2, "SIFT_create"):
        raise RuntimeError("This OpenCV build has no SIFT (needs opencv-python >= 4.4).")
    H, W = live_bgr.shape[:2]
    fl = min(1.0, sp.max_side / max(H, W))
    live_s = cv2.resize(live_bgr, None, fx=fl, fy=fl, interpolation=cv2.INTER_AREA) if fl < 1 else live_bgr
    clahe = cv2.createCLAHE(sp.clahe_clip, (4, 4))
    det = cv2.SIFT_create(contrastThreshold=sp.contrast_threshold)
    k2, d2 = det.detectAndCompute(clahe.apply(cv2.cvtColor(live_s, cv2.COLOR_BGR2GRAY)), None)
    if d2 is None or len(k2) < 4:
        raise ValueError(f"Too few SIFT keypoints in the live image ({0 if d2 is None else len(k2)}).")
    best, notes = None, []
    for hint in sp.hints:
        f = float(hint) * fl
        if max(ref_bgr_canvas.shape[:2]) * f > 5000 or max(ref_bgr_canvas.shape[:2]) * f < 40:
            notes.append(f"hint {hint:.3f}: skipped (size)")
            continue
        r = cv2.resize(ref_bgr_canvas, None, fx=f, fy=f, interpolation=cv2.INTER_AREA if f < 1 else cv2.INTER_CUBIC)
        mk = None
        if sp.use_ref_mask and ref_mask is not None:
            mk = cv2.resize(ref_mask, (r.shape[1], r.shape[0]), interpolation=cv2.INTER_NEAREST)
            k = odd(max(3, int(2 * sp.mask_dilate_px * f)))
            mk = cv2.dilate(mk, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
        k1, d1 = det.detectAndCompute(clahe.apply(cv2.cvtColor(r, cv2.COLOR_BGR2GRAY)), mk)
        if d1 is None or len(k1) < 4:
            notes.append(f"hint {hint:.3f}: {0 if d1 is None else len(k1)} ref keypoints")
            continue
        pairs = cv2.BFMatcher(cv2.NORM_L2).knnMatch(d1, d2, k=2)
        good = [m for pr in pairs if len(pr) == 2 for m, n in [pr] if m.distance < sp.ratio * n.distance]
        if len(good) < 4:
            notes.append(f"hint {hint:.3f}: {len(good)} matches")
            continue
        S = np.float32([k1[m.queryIdx].pt for m in good])
        D = np.float32([k2[m.trainIdx].pt for m in good])
        Ms, inl = cv2.estimateAffinePartial2D(S, D, method=cv2.RANSAC, ransacReprojThreshold=sp.ransac_px * fl,
                                              maxIters=5000, confidence=0.995)
        if Ms is None or inl is None or inl.sum() < 4:
            notes.append(f"hint {hint:.3f}: {len(good)} matches, RANSAC failed")
            continue
        inl = inl.ravel().astype(bool)
        notes.append(f"hint {hint:.3f}: {int(inl.sum())}/{len(good)} inliers")
        if best is None or inl.sum() > best["n"]:
            best = dict(n=int(inl.sum()), Ms=Ms, f=f, S=S, D=D, inl=inl, r=r, k1=k1, good=good,
                        nk1=len(k1), mk=mk, hint=hint)
        if best["n"] >= sp.early_inliers:
            break
    if best is None:
        raise ValueError("SIFT found no consistent match. Tried: " + "; ".join(notes) +
                         ". Try a wider scale range, lower the contrast threshold, or use the Shape method.")
    M = (np.diag([1 / fl, 1 / fl, 1.0]) @ to3(best["Ms"]) @ np.diag([best["f"], best["f"], 1.0]))[:2]
    inl, S, D = best["inl"], best["S"], best["D"]
    res_px = np.linalg.norm(cv2.transform(S[inl][None], best["Ms"])[0] - D[inl], axis=1) / fl   # in live px
    # coverage = how much of the area where reference features exist is spanned by the inliers
    kp_area = _convex_area(np.float32([k.pt for k in best["k1"]]))
    coverage = min(1.0, _convex_area(S[inl]) / max(kp_area, 1.0))
    n = best["n"]
    med = float(np.median(res_px))
    grade = "STRONG" if (n >= 40 and coverage >= 0.15 and med < 3) else "OK" if (n >= 15 and coverage >= 0.08) else "WEAK"
    out = RegResult("SIFT (texture)", M, score=float(n))
    out.info.update(keypoints_ref=best["nk1"], keypoints_live=len(k2), ratio_matches=len(best["good"]),
                    inliers=n, inlier_coverage=round(coverage, 2), inlier_resid_median_px=round(med, 2),
                    inlier_resid_p90_px=round(float(np.percentile(res_px, 90)), 2), grade=grade,
                    scale_hint_used=round(float(best["hint"]), 3), tried="; ".join(notes))
    out.debug.update(ref_small=best["r"], live_small=live_s, kp1=best["k1"], kp2=k2, good=best["good"], inliers=inl)
    return out


# --------------------------------------------------------------------------
# Method 3: manual landmarks (ground truth)
# --------------------------------------------------------------------------
def register_landmarks(canvas_pts, live_pts) -> RegResult:
    if len(canvas_pts) < 2 or len(canvas_pts) != len(live_pts):
        raise ValueError("Need at least 2 matching landmark pairs.")
    M = umeyama(canvas_pts, live_pts)
    res_px = np.linalg.norm(apply_M(M, canvas_pts) - np.asarray(live_pts, float), axis=1)
    r = RegResult("Manual landmarks", M, score=float(len(canvas_pts)))
    r.info.update(landmarks=len(canvas_pts), landmark_rms_px=round(float(np.sqrt((res_px ** 2).mean())), 2),
                  landmark_max_px=round(float(res_px.max()), 2))
    return r


# --------------------------------------------------------------------------
# Quality / comparison metrics
# --------------------------------------------------------------------------
def quality_metrics(res: RegResult, ref_mask: np.ndarray, live_mask: np.ndarray, plan: PlanTransform) -> dict:
    live_px_per_mm = res.scale * plan.px_per_mm
    _, d = boundary_residuals(ref_mask, res.M, live_mask)
    d_ok = d[d < 90]
    out = dict(
        rotation_deg=round(res.rot_deg, 2),
        canvas_to_live_scale=round(res.scale, 4),
        live_px_per_mm=round(live_px_per_mm, 2),
        iou=round(mask_iou(ref_mask, res.M, live_mask), 3),
        outline_median_px=round(float(np.median(d)), 2) if len(d) else None,
        outline_p90_px=round(float(np.percentile(d, 90)), 2) if len(d) else None,
        outline_median_mm=round(float(np.median(d)) / live_px_per_mm, 3) if len(d) else None,
        outline_p90_mm=round(float(np.percentile(d, 90)) / live_px_per_mm, 3) if len(d) else None,
        outline_frac_within_3px=round(float((d <= 3).mean()), 2) if len(d) else None,
    )
    out.update(res.info)
    return out


def pulse_disagreement_mm(M_a: np.ndarray, M_b: np.ndarray, pulses: list[Pulse], plan: PlanTransform,
                          mm_scale_from: np.ndarray | None = None):
    """Per-pulse distance (mm) between where two transforms place each pulse on the live image."""
    ref_M = M_b if mm_scale_from is None else mm_scale_from
    px_per_mm = M_scale(ref_M) * plan.px_per_mm
    cpts = plan.to_canvas(pulses)
    d = np.linalg.norm(apply_M(M_a, cpts) - apply_M(M_b, cpts), axis=1) / px_per_mm
    return d
