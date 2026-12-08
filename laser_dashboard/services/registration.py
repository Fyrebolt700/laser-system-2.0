"""RegistrationService (design 7.6): adapter around the unmodified `stone_aligner`.

The Aligner's own folder (`paths.aligner_dir`) is put on sys.path and its modules
(`aligner`, `registration`, `config`) are imported as they are, so its source stays
byte-for-byte unchanged. The dashboard overrides the Aligner's settings per call:

- SCALE_MODE "Known live px/mm" with the measured s(h) at the capture height,
  SCALE_TOLERANCE_PCT from settings (the scale is measured, so the search is narrow);
- PLAN_AUTOFIT off, PLAN_FALLBACK = the plan transform from the CSV (one canvas mapping
  for the Aligner and the dashboard);
- absolute file names for the reference photo (it lives in a different folder);
- STONE_OVERRIDES are applied by `config.for_stone` with the Aligner's own key (2 -> int 2).
"""

from __future__ import annotations

import importlib
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

import numpy as np

from laser_dashboard.core.plan import aligner_key


class AlignerUnavailable(RuntimeError):
    pass


@dataclass
class AlignOutput:
    M: np.ndarray  # 2x3 canvas px -> live px
    method: str
    grade: str
    reliable: bool
    rot_deg: float
    live_px_per_mm: float
    inliers: Optional[int]
    residual_px: Optional[float]
    info: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


class RegistrationService:
    def __init__(self, aligner_dir: Path):
        self.aligner_dir = Path(aligner_dir)
        self._mods: Optional[tuple[Any, Any, Any]] = None
        self._lock = threading.Lock()
        self._stone_cache: dict[tuple, Any] = {}
        self.error: Optional[str] = None

    def _load(self) -> tuple[Any, Any, Any]:
        with self._lock:
            if self._mods is not None:
                return self._mods
            if not (self.aligner_dir / "aligner.py").is_file():
                self.error = f"stone_aligner not found at {self.aligner_dir} (settings paths.aligner_dir)"
                raise AlignerUnavailable(self.error)
            p = str(self.aligner_dir)
            if p not in sys.path:
                sys.path.insert(0, p)
            try:
                cfg = importlib.import_module("config")
                reg = importlib.import_module("registration")
                al = importlib.import_module("aligner")
            except Exception as exc:  # noqa: BLE001
                self.error = f"stone_aligner could not be imported: {exc}"
                raise AlignerUnavailable(self.error) from exc
            if not hasattr(al, "align") or not hasattr(cfg, "for_stone"):
                self.error = "the module named 'aligner' or 'config' is not stone_aligner's"
                raise AlignerUnavailable(self.error)
            self._mods = (al, reg, cfg)
            return self._mods

    def available(self) -> tuple[bool, str]:
        try:
            self._load()
            return True, f"stone_aligner from {self.aligner_dir}"
        except AlignerUnavailable as exc:
            return False, str(exc)

    def make_cfg(self, plan, live_px_per_mm: float, scale_tolerance_pct: float):
        al, reg, cfg_mod = self._load()
        cfg = cfg_mod.for_stone(aligner_key(plan.stone_id))
        files = plan.files
        cfg.FILE_REFERENCE = str(Path(files["reference"]).resolve()).replace("{", "{{").replace("}", "}}")
        cfg.FILE_OVERLAY = str(Path(files["overlay"]).resolve()).replace("{", "{{").replace("}", "}}")
        cfg.FILE_SILHOUETTE = str(Path(files["silhouette"]).resolve()).replace("{", "{{").replace("}", "}}")
        cfg.FILE_COORDS = str(Path(files["coords"]).resolve()).replace("{", "{{").replace("}", "}}")
        cfg.SEARCH_STONE_SUBFOLDER = False
        cfg.PLAN_AUTOFIT = False
        cfg.PLAN_FALLBACK = plan.transform.as_aligner_fallback()
        cfg.SCALE_MODE = "Known live px/mm"
        cfg.KNOWN_LIVE_PX_PER_MM = float(live_px_per_mm)
        cfg.SCALE_TOLERANCE_PCT = float(scale_tolerance_pct)
        cfg.SAVE_CAPTURED_FRAMES = False
        return cfg

    def stone_data(self, plan, cfg):
        al, reg, _ = self._load()
        key = (plan.stone_id, str(plan.files["overlay"]), plan.transform)
        if key not in self._stone_cache:
            try:
                self._stone_cache[key] = al.load_stone(Path(plan.files["overlay"]).parent, aligner_key(plan.stone_id), cfg)
            except Exception as exc:  # noqa: BLE001 - StoneLoadError is user-presentable
                raise RuntimeError(f"Aligner could not load stone {plan.stone_id}: {exc}") from exc
        return self._stone_cache[key]

    def align(self, plan, live_bgr: np.ndarray, live_px_per_mm: float, scale_tolerance_pct: float,
              progress: Optional[Callable[[float], None]] = None) -> AlignOutput:
        al, reg, _ = self._load()
        cfg = self.make_cfg(plan, live_px_per_mm, scale_tolerance_pct)
        stone = self.stone_data(plan, cfg)
        try:
            res = al.align(stone, live_bgr, cfg, progress)
        except Exception as exc:  # noqa: BLE001 - AlignmentError is user-presentable
            raise RuntimeError(str(exc)) from exc
        info = dict(res.info)
        inl = info.get("inliers")
        resid = info.get("inlier_resid_median_px")
        return AlignOutput(
            M=np.asarray(res.M, float), method=res.method, grade=str(res.grade), reliable=bool(res.reliable),
            rot_deg=float(res.rot_deg), live_px_per_mm=float(res.live_px_per_mm),
            inliers=int(inl) if inl is not None else None,
            residual_px=float(resid) if resid is not None else None, info=_jsonable(info), notes=list(res.notes))


def _jsonable(d: dict) -> dict:
    out = {}
    for k, v in d.items():
        if isinstance(v, (str, int, float, bool)) or v is None:
            out[k] = v
        elif isinstance(v, (np.floating, np.integer)):
            out[k] = v.item()
        elif isinstance(v, (list, tuple)):
            out[k] = [x.item() if isinstance(x, (np.floating, np.integer)) else x for x in v
                      if isinstance(x, (str, int, float, bool, np.floating, np.integer))]
        elif isinstance(v, dict):
            out[k] = _jsonable(v)
    return out
