"""Session files (design section 9): plan_pulses.csv, registration.json, pulse_log.csv,
sensor.csv, run_state.json. All live in the session folder and are appended or replaced
atomically, so a crash never leaves a half-written record behind.
"""

from __future__ import annotations

import csv
import json
import os
import threading
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Optional

from laser_dashboard.core.models import RegistrationResult, SensorSample

PULSE_LOG_COLUMNS = [
    "wall_time", "stone_id", "pulse_id", "event", "outcome", "visit", "fired_again",
    "target_x", "target_y", "machine_x", "machine_y", "machine_z", "z_touch", "z_final",
    "baseline_g", "touch_load_g", "backoff_load_g", "parallax_mm", "drift_mm",
    "energy_j", "laser_type", "tfl_duration", "recorder_frame", "registration_method", "note",
]


def write_json_atomic(path: Path, data: Any) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, default=str)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def registration_to_dict(r: RegistrationResult) -> dict:
    d = asdict(r)
    d["capture_pose"] = list(r.capture_pose.as_tuple())
    d["camera_targets"] = {str(k): list(v) for k, v in r.camera_targets.items()}
    d["fiber_targets"] = {str(k): list(v) for k, v in r.fiber_targets.items()}
    d["matrix"] = [list(row) for row in r.matrix]
    d["saved_at"] = datetime.now().isoformat(timespec="seconds")
    return d


def write_plan_pulses(path: Path, plan, live_px: dict, result: Optional[RegistrationResult]) -> None:
    cols = ["pulse_id", "x_mm", "y_mm", "energy_j", "laser_type", "tfl_duration", "csv_duration", "standoff_mm",
            "crater_mm", "canvas_x_px", "canvas_y_px", "live_x_px", "live_y_px", "camera_x", "camera_y", "fiber_x", "fiber_y"]
    canvas = plan.transform.to_canvas([(p.x_mm, p.y_mm) for p in plan.pulses]) if plan.mode != "bego" else None
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for i, p in enumerate(plan.pulses):
            cam = result.camera_targets.get(p.pulse_id) if result else None
            fib = result.fiber_targets.get(p.pulse_id) if result else None
            lv = live_px.get(p.pulse_id)
            w.writerow([p.pulse_id, p.x_mm, p.y_mm, p.energy_j, p.laser_type or "", p.tfl_duration or "", p.csv_duration,
                        p.standoff_mm, p.crater_mm,
                        f"{canvas[i][0]:.2f}" if canvas is not None else "", f"{canvas[i][1]:.2f}" if canvas is not None else "",
                        f"{lv[0]:.2f}" if lv else "", f"{lv[1]:.2f}" if lv else "",
                        f"{cam[0]:.4f}" if cam else "", f"{cam[1]:.4f}" if cam else "",
                        f"{fib[0]:.4f}" if fib else "", f"{fib[1]:.4f}" if fib else ""])
    os.replace(tmp, path)


class PulseLog:
    """Append-only pulse_log.csv, flushed per row."""

    def __init__(self, path: Path):
        self.path = path
        new = not path.exists()
        self._fh = open(path, "a", newline="", encoding="utf-8")
        self._w = csv.DictWriter(self._fh, fieldnames=PULSE_LOG_COLUMNS, extrasaction="ignore")
        if new:
            self._w.writeheader()
            self._fh.flush()
        self._lock = threading.Lock()

    def append(self, **row: Any) -> None:
        row.setdefault("wall_time", datetime.now().astimezone().isoformat(timespec="milliseconds"))
        out = {k: ("" if row.get(k) is None else (f"{row[k]:.4f}" if isinstance(row.get(k), float) else row[k]))
               for k in PULSE_LOG_COLUMNS}
        with self._lock:
            self._w.writerow(out)
            self._fh.flush()

    def close(self) -> None:
        with self._lock:
            if not self._fh.closed:
                self._fh.close()


def read_pulse_log(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


class SensorCsv:
    """sensor.csv: every load-cell sample of the session (seq, host time, raw, grams). Buffered, flushed each second."""

    def __init__(self, path: Path):
        self._fh = open(path, "a", newline="", encoding="utf-8")
        if path.stat().st_size == 0:
            self._fh.write("seq,t_monotonic,raw,grams\n")
        self._lock = threading.Lock()
        self._n = 0

    def __call__(self, s: SensorSample) -> None:
        with self._lock:
            if self._fh.closed:
                return
            self._fh.write(f"{s.seq},{s.t_monotonic:.4f},{s.raw},{'' if s.grams is None else f'{s.grams:.4f}'}\n")
            self._n += 1
            if self._n % 80 == 0:
                self._fh.flush()

    def close(self) -> None:
        with self._lock:
            if not self._fh.closed:
                self._fh.close()


def export_rows(rows: Iterable[dict], path: Path) -> None:
    rows = list(rows)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        if not rows:
            return
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
