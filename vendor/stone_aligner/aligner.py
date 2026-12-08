"""aligner.py - the complete stone-loading + automatic-alignment workflow, with no GUI code.

This is a thin orchestration layer: all image processing is done by registration.py (unchanged
from the Workbench). It reproduces the Workbench's workflow:

    load_stone()  : find files -> read -> resize reference to canvas -> parse pulses -> fit plan
    align()       : live mask + reference mask -> scale hints -> SIFT (then Shape if needed)

Typical use (also what a larger dashboard would call):

    stone  = aligner.load_stone(dataset_folder, 27)
    result = aligner.align(stone, live_bgr)
    for p in result.pulses:  print(p.id, p.x_px, p.y_px)
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

import config as _config
import registration as R


class StoneLoadError(Exception):
    """Files missing/unreadable or the plan could not be fitted. The message is user-presentable."""


class AlignmentError(Exception):
    """No registration method produced a result. The message is user-presentable."""


# ---------------------------------------------------------------------------------------------
# Data containers
# ---------------------------------------------------------------------------------------------
@dataclass
class StoneData:
    stone_id: int
    folder: Path
    ref_bgr: np.ndarray            # original reference photo
    ref_canvas: np.ndarray         # reference resized to the overlay canvas
    overlay: np.ndarray            # RGBA overlay on the canvas grid
    sil_mask: np.ndarray           # 255 = stone, canvas grid (hand-drawn region)
    pulses: list[R.Pulse]
    plan: R.PlanTransform          # plan mm -> canvas px
    plan_fit: dict = field(default_factory=dict)     # {"n_inliers":..,"rms_px":..} or {"source": "fallback"}
    warnings: list[str] = field(default_factory=list)

    @property
    def canvas_size(self):
        return self.overlay.shape[1], self.overlay.shape[0]


@dataclass
class PulseResult:
    id: int
    x_mm: float                    # plan coordinates (engraver frame, +Y up)
    y_mm: float
    x_px: float                    # position on the LIVE image (pixels)
    y_px: float
    radius_px: float               # crater radius on the live image (pixels)
    crater_mm: float
    energy_j: float
    duration_us: float


@dataclass
class AlignmentResult:
    stone_id: int
    method: str                    # "SIFT (texture)" or "Shape (mask IoU)"
    M: np.ndarray                  # 2x3, overlay canvas px -> live px
    rot_deg: float                 # + = clockwise on screen
    live_px_per_mm: float
    grade: str                     # SIFT: STRONG/OK/WEAK ; Shape: "SHAPE"
    reliable: bool                 # False => do not trust / fire on this alignment
    pulses: list[PulseResult]
    plan: R.PlanTransform
    notes: list[str] = field(default_factory=list)
    info: dict = field(default_factory=dict)
    raw: R.RegResult | None = None

    def summary(self) -> str:
        i = self.info
        if self.method.startswith("SIFT"):
            core = f"SIFT · {self.grade} · {i.get('inliers')} inliers · residual {i.get('inlier_resid_median_px')} px"
        else:
            core = f"Shape · IoU {i.get('iou')}"
        return f"{core} · rotation {self.rot_deg:.1f}° · {self.live_px_per_mm:.1f} px/mm"

    def to_dict(self) -> dict:
        """JSON-friendly form, e.g. to hand the transformed pulses to the laser/positioning code."""
        return dict(
            stone=self.stone_id, method=self.method, grade=self.grade, reliable=self.reliable,
            rotation_deg=self.rot_deg, live_px_per_mm=self.live_px_per_mm,
            M_canvas_to_live=self.M.tolist(), notes=self.notes,
            pulses=[dict(id=p.id, x_mm=p.x_mm, y_mm=p.y_mm, x_px=p.x_px, y_px=p.y_px, radius_px=p.radius_px,
                         crater_mm=p.crater_mm, energy_j=p.energy_j, duration_us=p.duration_us)
                    for p in self.pulses])


# ---------------------------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------------------------
def find_stone_files(dataset_folder, n: int, cfg=None) -> dict[str, Path]:
    """Locate the four files of stone n (directly in the folder, or in <folder>/<n>/)."""
    cfg = cfg or _config.for_stone(n)
    root = Path(dataset_folder)
    candidates = [root]
    if cfg.SEARCH_STONE_SUBFOLDER:
        candidates.append(root / str(n))
    names = dict(ref=cfg.FILE_REFERENCE, ov=cfg.FILE_OVERLAY, sil=cfg.FILE_SILHOUETTE, co=cfg.FILE_COORDS)
    best_missing = None
    for base in candidates:
        paths = {k: base / v.format(n=n) for k, v in names.items()}
        missing = [p.name for p in paths.values() if not p.exists()]
        if not missing:
            return paths
        if best_missing is None or len(missing) < len(best_missing[1]):
            best_missing = (base, missing)
    base, missing = best_missing
    if len(missing) == len(names):
        raise StoneLoadError(f"No files for stone {n} found in:\n{root}")
    raise StoneLoadError(f"Stone {n}: missing in {base}:\n" + "\n".join(missing))


def _fit_plan(overlay, pulses, cfg):
    if cfg.PLAN_AUTOFIT:
        fit = R.fit_plan_from_overlay(overlay, pulses, cfg.PLAN_AUTOFIT_TIME_LIMIT_S)
        if fit is not None:
            plan, n, rms = fit
            return plan, dict(n_inliers=n, n_pulses=len(pulses), rms_px=round(rms, 2))
    if cfg.PLAN_FALLBACK:
        return R.PlanTransform(**cfg.PLAN_FALLBACK), dict(source="fallback (config.PLAN_FALLBACK)")
    raise StoneLoadError("Could not fit the plan transform: the overlay circles could not be matched to the "
                         "pulses in the coordinates file.\nCheck the overlay/coords files, or set "
                         "config.PLAN_FALLBACK.")


def load_stone(dataset_folder, n: int, cfg=None) -> StoneData:
    cfg = cfg or _config.for_stone(n)
    paths = find_stone_files(dataset_folder, n, cfg)
    ref = cv2.imread(str(paths["ref"]), cv2.IMREAD_COLOR)
    ov = cv2.imread(str(paths["ov"]), cv2.IMREAD_UNCHANGED)
    sil = cv2.imread(str(paths["sil"]), cv2.IMREAD_UNCHANGED)
    if ref is None or ov is None or sil is None:
        raise StoneLoadError(f"Stone {n}: one of the images could not be read.")
    if ov.ndim == 3 and ov.shape[2] == 3:
        ov = np.dstack([ov, np.full(ov.shape[:2], 255, np.uint8)])
    if ov.shape[:2] != sil.shape[:2]:
        raise StoneLoadError(f"Overlay {ov.shape[1]}×{ov.shape[0]} and silhouette {sil.shape[1]}×{sil.shape[0]} "
                             "differ - they must share one canvas.")
    warnings = []
    asp_ref, asp_cv = ref.shape[1] / ref.shape[0], ov.shape[1] / ov.shape[0]
    if abs(asp_ref / asp_cv - 1) > 0.01:
        warnings.append(f"Aspect ratio of the reference photo ({asp_ref:.3f}) differs from the canvas "
                        f"({asp_cv:.3f}); it may have been cropped.")
    pulses = R.parse_coords(paths["co"])
    if not pulses:
        raise StoneLoadError(f"No pulses could be parsed from {paths['co'].name}.")
    plan, plan_fit = _fit_plan(ov, pulses, cfg)
    return StoneData(
        stone_id=n, folder=paths["ref"].parent, ref_bgr=ref,
        ref_canvas=cv2.resize(ref, (ov.shape[1], ov.shape[0]), interpolation=cv2.INTER_CUBIC),
        overlay=ov, sil_mask=R.silhouette_to_mask(sil), pulses=pulses, plan=plan, plan_fit=plan_fit,
        warnings=warnings)


# ---------------------------------------------------------------------------------------------
# Masks, scale prior, parameter objects (all driven by config)
# ---------------------------------------------------------------------------------------------
def live_seg_params(cfg) -> R.SegParams:
    return R.SegParams(mode=cfg.LIVE_SEG_MODE, a_min=cfg.LIVE_A_MIN, l_max=cfg.LIVE_L_MAX, b_min=cfg.LIVE_B_MIN,
                       invert=cfg.LIVE_INVERT, blur_sigma=cfg.LIVE_BLUR, open_k=cfg.LIVE_OPEN,
                       close_k=cfg.LIVE_CLOSE, grow_px=cfg.LIVE_GROW)


def ref_seg_params(cfg) -> R.SegParams:
    return R.SegParams(mode=cfg.REF_SEG_MODE, a_min=cfg.REF_A_MIN, l_max=cfg.REF_L_MAX, b_min=cfg.REF_B_MIN,
                       invert=cfg.REF_INVERT, blur_sigma=cfg.REF_BLUR, open_k=cfg.REF_OPEN,
                       close_k=cfg.REF_CLOSE, grow_px=cfg.REF_GROW)


def build_live_mask(live_bgr, cfg) -> np.ndarray:
    return R.segment_face(live_bgr, live_seg_params(cfg))


def build_ref_mask(stone: StoneData, cfg) -> np.ndarray:
    if cfg.REF_SOURCE.startswith("Hand"):
        m = stone.sil_mask.copy()
        g = cfg.REF_GROW
        if g:
            k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * abs(g) + 1,) * 2)
            m = cv2.dilate(m, k) if g > 0 else cv2.erode(m, k)
        return m
    # colour-segment the photo at its own resolution (so kernel sizes mean what they say), then resize
    m = R.segment_face(stone.ref_bgr, ref_seg_params(cfg))
    return cv2.resize(m, (stone.sil_mask.shape[1], stone.sil_mask.shape[0]), interpolation=cv2.INTER_NEAREST)


def scale_range(cfg, plan_px_per_mm):
    """(lo, hi, prior) of the canvas->live scale. prior is None in free-range mode."""
    mode = cfg.SCALE_MODE
    if mode.startswith("Free"):
        return cfg.SCALE_MIN, cfg.SCALE_MAX, None
    pxmm = cfg.KNOWN_LIVE_PX_PER_MM if mode.startswith("Known") else cfg.K_CONSTANT / cfg.CAMERA_DISTANCE_MM
    s = pxmm / plan_px_per_mm
    tol = cfg.SCALE_TOLERANCE_PCT / 100.0
    return s * (1 - tol), s * (1 + tol), s


def method_params(cfg, plan_px_per_mm):
    lo, hi, prior = scale_range(cfg, plan_px_per_mm)
    if prior is not None:
        hints = (prior,)
    else:
        n = max(1, int(math.ceil(math.log(max(hi / lo, 1.0001)) / math.log(cfg.SIFT_HINT_RATIO))) + 1)
        mid = math.sqrt(lo * hi)
        hints = tuple(sorted(np.geomspace(lo, hi, n), key=lambda h: abs(math.log(h / mid))))
    step = cfg.SCALE_STEP if prior is None else max(0.002, (hi - lo) / 12)
    shape = R.ShapeParams(lo, hi, step, cfg.SHAPE_ANGLE_STEP, cfg.SHAPE_REFINE_METRIC, cfg.SHAPE_CHAMFER_KEEP,
                          cfg.SHAPE_TOP_CANDIDATES, cfg.SHAPE_WORK_SCALE)
    sift = R.SiftParams(contrast_threshold=cfg.SIFT_CONTRAST_THRESHOLD, ratio=cfg.SIFT_RATIO,
                        ransac_px=cfg.SIFT_RANSAC_PX, clahe_clip=cfg.SIFT_CLAHE_CLIP,
                        use_ref_mask=cfg.SIFT_USE_REF_MASK, mask_dilate_px=cfg.SIFT_MASK_DILATE_PX, hints=hints,
                        max_side=cfg.SIFT_MAX_SIDE, early_inliers=cfg.SIFT_EARLY_INLIERS)
    return shape, sift, prior


# ---------------------------------------------------------------------------------------------
# Alignment
# ---------------------------------------------------------------------------------------------
def transform_pulses(stone: StoneData, M: np.ndarray) -> list[PulseResult]:
    pts = R.apply_M(M, stone.plan.to_canvas(stone.pulses))
    px_per_mm = R.M_scale(M) * stone.plan.px_per_mm
    return [PulseResult(p.id, p.x_mm, p.y_mm, float(x), float(y), p.crater_mm / 2 * px_per_mm, p.crater_mm,
                        p.energy_j, p.duration_us)
            for p, (x, y) in zip(stone.pulses, pts)]


def _package(stone, res: R.RegResult, reliable, notes) -> AlignmentResult:
    info = {k: v for k, v in res.info.items() if k != "quality"}
    q = res.info.get("quality", {})
    if q:
        info.setdefault("iou", q.get("iou"))
    grade = res.info.get("grade", "SHAPE")
    return AlignmentResult(
        stone_id=stone.stone_id, method=res.method, M=res.M, rot_deg=res.rot_deg,
        live_px_per_mm=res.scale * stone.plan.px_per_mm, grade=grade, reliable=reliable,
        pulses=transform_pulses(stone, res.M), plan=stone.plan, notes=notes, info=info, raw=res)


def align(stone: StoneData, live_bgr: np.ndarray, cfg=None, progress=None) -> AlignmentResult:
    """Run the configured registration workflow (default: Auto = SIFT, then Shape if SIFT is WEAK)."""
    cfg = cfg or _config.for_stone(stone.stone_id)
    progress = progress or (lambda f: None)
    live_mask = build_live_mask(live_bgr, cfg)
    ref_mask = build_ref_mask(stone, cfg)
    shape_p, sift_p, prior = method_params(cfg, stone.plan.px_per_mm)

    def run(name):
        if name.startswith("Shape"):
            res = R.register_shape(ref_mask, live_mask, shape_p, progress)
        else:
            res = R.register_sift(stone.ref_canvas, ref_mask, live_bgr, sift_p)
        res.info["quality"] = R.quality_metrics(res, ref_mask, live_mask, stone.plan)
        return res

    method = cfg.METHOD
    names = ["SIFT (texture)", "Shape (mask IoU)"] if method.startswith("Auto") else [method]
    results, errors = [], []
    for name in names:
        try:
            res = run(name)
            results.append((name, res))
            if method.startswith("Auto") and name.startswith("SIFT") and res.info.get("grade") in cfg.AUTO_ACCEPT_SIFT_GRADES:
                break          # SIFT is trustworthy here, no Shape fallback needed
        except Exception as e:  # noqa: BLE001 - reported below
            errors.append(f"{name}: {e}")
    if not results:
        raise AlignmentError("Alignment failed.\n\n" + "\n\n".join(errors))

    notes = list(errors)
    chosen = results[-1][1]
    if method.startswith("Auto"):
        sift = next((r for n, r in results if n.startswith("SIFT") and r.info.get("grade") in cfg.AUTO_ACCEPT_SIFT_GRADES), None)
        chosen = sift or next((r for n, r in results if n.startswith("Shape")), results[-1][1])
        if sift is None:
            notes.append("SIFT was not reliable for this stone; used Shape" if chosen.method.startswith("Shape")
                         else "SIFT was weak and the Shape fallback failed")
    reliable = True
    if chosen.method.startswith("SIFT"):
        reliable = chosen.info.get("grade") in cfg.AUTO_ACCEPT_SIFT_GRADES
        if not reliable:
            notes.append("Too few / poorly spread SIFT matches - do not trust this alignment.")
    else:
        reliable = chosen.info.get("uniqueness", 1.0) > cfg.SHAPE_UNIQUENESS_MIN
        if not reliable:
            notes.append("Shape pose is ambiguous (another pose fits almost as well).")
        notes.append("Shape method matches the outline only - check against the stone.")
    return _package(stone, chosen, reliable, notes)
