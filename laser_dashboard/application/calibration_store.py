"""Versioned calibration records under `calibration/` (design 6.2). Never overwritten: each save is a new file.

- fiber_offset/<stamp>.json   machine-level fiber offset o (M4, old mark -> crosshair method)
- camera/<stone>_<stamp>.json per-stone camera setting (focus height, geometry, scale, surface)
- loadcell_scale.json         written by SensorService (weight calibration, M2)
- touch.json                  back-off tuning notes (M3), optional
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from laser_dashboard.core.models import CameraSetting

DEFAULT_OFFSET = (-20.4, 2.0)  # old system's value; only a starting point, never used to treat


def _stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, default=str)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def camera_setting_to_dict(cs: CameraSetting) -> dict:
    d = asdict(cs)
    d["g"] = [list(r) for r in cs.g]
    d["offset"] = list(cs.offset)
    return d


def camera_setting_from_dict(d: dict) -> CameraSetting:
    d = dict(d)
    d["g"] = tuple(tuple(float(v) for v in r) for r in d["g"])
    d["offset"] = tuple(float(v) for v in d["offset"])
    return CameraSetting(**d)


class CalibrationStore:
    def __init__(self, root: Path):
        self.root = Path(root)

    # ------------------------------------------------------------------ fiber offset (M4)
    def save_offset(self, offset: tuple[float, float], marks: list[dict], spread_mm: Optional[float], note: str = "",
                    crater_n: int = 0) -> str:
        """`crater_n`: craters averaged into this offset since it was last taken in full (Correct from crater)."""
        folder = self.root / "fiber_offset"
        stamp = version = f"offset_{_stamp()}"
        k = 1
        while (folder / f"{version}.json").exists():  # twice in one second: never overwrite, and still sort last
            k += 1
            version = f"{stamp}_{k:02d}"
        _write_json(folder / f"{version}.json", {
            "version": version, "offset": list(offset), "spread_mm": spread_mm, "marks": marks, "crater_n": crater_n,
            "created": datetime.now().isoformat(timespec="seconds"), "note": note})
        return version

    def latest_offset(self) -> Optional[dict[str, Any]]:
        folder = self.root / "fiber_offset"
        files = sorted(folder.glob("offset_*.json")) if folder.is_dir() else []
        for f in reversed(files):
            try:
                return json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
        return None

    # ------------------------------------------------------------------ per-stone camera setting
    def save_camera_setting(self, stone_id: str, cs: CameraSetting) -> CameraSetting:
        version = f"camera_{stone_id}_{_stamp()}"
        from dataclasses import replace

        cs = replace(cs, version=version, created=cs.created or datetime.now().isoformat(timespec="seconds"))
        _write_json(self.root / "camera" / f"{version}.json", camera_setting_to_dict(cs))
        return cs

    def latest_camera_setting(self, stone_id: str) -> Optional[CameraSetting]:
        folder = self.root / "camera"
        files = sorted(folder.glob(f"camera_{stone_id}_*.json")) if folder.is_dir() else []
        for f in reversed(files):
            try:
                return camera_setting_from_dict(json.loads(f.read_text(encoding="utf-8")))
            except (OSError, ValueError, TypeError, KeyError):
                continue
        return None

    def latest_geometry(self) -> Optional[CameraSetting]:
        """The last measured camera setting of any stone: its axes and scale are good enough to centre on a click."""
        folder = self.root / "camera"
        for f in sorted(folder.glob("camera_*.json"), key=lambda p: p.stat().st_mtime, reverse=True) if folder.is_dir() else []:
            try:
                return camera_setting_from_dict(json.loads(f.read_text(encoding="utf-8")))
            except (OSError, ValueError, TypeError, KeyError):
                continue
        return None

    # ------------------------------------------------------------------ touch tuning (M3)
    def save_touch_note(self, data: dict) -> None:
        _write_json(self.root / "touch" / f"touch_{_stamp()}.json", data)

    def status(self, scale_source: str) -> tuple[bool, list[str]]:
        """(machine calibration valid, notes). Valid needs a measured fiber offset."""
        notes = []
        off = self.latest_offset()
        if off is None:
            notes.append("Fiber offset not measured on this machine (Calibration > Fiber offset)")
        else:
            notes.append(f"Fiber offset {off['offset'][0]:.3f}, {off['offset'][1]:.3f} mm ({off['version']})")
        if scale_source.startswith("default"):
            notes.append("Load-cell scale is the manual's default: calibrate with a known weight")
        return off is not None, notes
