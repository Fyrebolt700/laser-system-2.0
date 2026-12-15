"""Plan loading and validation (design section 6.3).

Sources, all keyed by `pulse_id` (never row order):
- `<id>_pulses.csv`  authoritative: positions, energy, plan data; header gives fiducial A and mm/px
- `<id>_coords.txt`  rounded copy read by the Stone Aligner; cross-checked
- `<id>_pulses.gcode` generator G-code; cross-checked, never executed
- Excel datasheet    optional; laser type and TFL duration; matched by its Raw Data sheet
- `summary.csv`      composition, mode and pulse counts

Pure Python plus numpy (openpyxl only when Excel files are indexed). No Qt.
"""

from __future__ import annotations

import csv
import io
import math
import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Iterable, Optional

import numpy as np

from laser_dashboard.core.models import PulseSpec

BEGO_ID = "bego"
CSV_SUFFIX = "_pulses.csv"
_HEADER_RE = re.compile(r"O=A\(px\s*([-\d.]+)\s*,\s*([-\d.]+)\)")
_MMPX_RE = re.compile(r"mm_per_px\s*=\s*([-\d.eE]+)")
_COORDS_RE = re.compile(
    r"Pulse\s+(\d+):\s*\(\s*([-\d.]+)\s*,\s*([-\d.]+)\s*\)\s*mm\s+([\d.]+)\s*J,\s*([\d.]+)\s*us,\s*crater\s*([\d.]+)\s*mm")
_GCODE_PULSE_RE = re.compile(r";\s*pulse\s+(\d+):")
_GCODE_MOVE_RE = re.compile(r"^G0\s+X([-\d.]+)\s+Y([-\d.]+)", re.IGNORECASE)

LASER_TYPES = ("Ho:YAG", "TFL")
TFL_DURATIONS = ("Short", "Intermediate", "Long")


# The overlay and silhouette PNGs of a few stones (24C2, 28A, Stone 5) came out of the plan tool 1 px apart in
# width. The Aligner refuses any difference; up to this many px the silhouette is resized onto the overlay's
# canvas (registration.py), which moves its outline by under a pixel. More than that is a real mismatch.
SILHOUETTE_TOLERANCE_PX = 2


def png_size(path: Path) -> Optional[tuple[int, int]]:
    """(width, height) from a PNG header, or None if it is not a readable PNG."""
    try:
        with open(path, "rb") as f:
            head = f.read(24)
    except OSError:
        return None
    if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        return None
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")


def canvas_mismatch(overlay: Path, silhouette: Path) -> Optional[tuple[tuple[int, int], tuple[int, int]]]:
    """(overlay size, silhouette size) when both are PNGs of different sizes, else None."""
    a, b = png_size(overlay), png_size(silhouette)
    if a is None or b is None or a == b:
        return None
    return a, b


def silhouette_stone_mask(gray: np.ndarray) -> np.ndarray:
    """Stone mask (bool) from a silhouette image (2-D, 0..255): the background is the value along the border.

    The Aligner takes the smaller of the two regions as the stone, which is wrong for the 12 stones that fill more
    than half of their photo (24C2: 70 %): it then registers the shape of the background."""
    dark = gray < 128
    border = np.concatenate([dark[0], dark[-1], dark[:, 0], dark[:, -1]])
    return ~dark if border.mean() > 0.5 else dark


class PlanError(ValueError):
    """A plan file cannot be read. The message is user-presentable."""


# ----------------------------------------------------------------------------- ids


def natural_key(stone_id: str) -> tuple:
    """2, 3, ..., 10, 13A, 13B, ... then names with text first."""
    parts = re.split(r"(\d+)", stone_id)
    key: list[Any] = []
    for p in parts:
        if p.isdigit():
            key.append((0, int(p), ""))
        elif p:
            key.append((1, 0, p.lower()))
    return (stone_id[:1].isdigit() is False, tuple(key))


def aligner_key(stone_id: str) -> Any:
    """Key for the Aligner's STONE_OVERRIDES, which are keyed by int today (`{2: ...}`)."""
    return int(stone_id) if stone_id.isdigit() else stone_id


# ----------------------------------------------------------------------------- CSV


@dataclass(frozen=True)
class CsvHeader:
    ax: float  # fiducial A on the canvas (px)
    ay: float
    mm_per_px: float
    text: str


@dataclass(frozen=True)
class CsvPlan:
    header: CsvHeader
    pulses: tuple[PulseSpec, ...]
    raw_header_line: str
    raw_rows: tuple[tuple[str, ...], ...]  # including the column-name row, for Excel matching


def _clean_line(line: str) -> str:
    s = line.strip()
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"' and s[1:2] == "#":
        s = s[1:-1]
    return s


def _float(value: str, what: str, where: str) -> Optional[float]:
    value = (value or "").strip()
    if value == "":
        return None
    try:
        v = float(value)
    except ValueError as exc:
        raise PlanError(f"{where}: {what} is not a number: {value!r}") from exc
    if not math.isfinite(v):
        raise PlanError(f"{where}: {what} is not finite")
    return v


def parse_csv_text(text: str, where: str = "CSV") -> CsvPlan:
    text = text.lstrip("﻿")
    lines = text.splitlines()
    header_line = ""
    body: list[str] = []
    for line in lines:
        cleaned = _clean_line(line)
        if not header_line and cleaned.startswith("#"):
            header_line = cleaned
            continue
        if cleaned:
            body.append(line)
    if not header_line:
        raise PlanError(f"{where}: no '# frame: ...' header line")
    m_a, m_s = _HEADER_RE.search(header_line), _MMPX_RE.search(header_line)
    if not m_a or not m_s:
        raise PlanError(f"{where}: header line does not give fiducial A and mm_per_px: {header_line!r}")
    header = CsvHeader(float(m_a[1]), float(m_a[2]), float(m_s[1]), header_line)
    if header.mm_per_px <= 0:
        raise PlanError(f"{where}: mm_per_px must be positive")

    rows = list(csv.reader(io.StringIO("\n".join(body))))
    if not rows:
        raise PlanError(f"{where}: no column names")
    cols = [c.strip() for c in rows[0]]
    need = ["pulse_id", "x_mm", "y_mm", "energy"]
    missing = [c for c in need if c not in cols]
    if missing:
        raise PlanError(f"{where}: missing column(s) {missing}")
    idx = {c: i for i, c in enumerate(cols)}

    def get(row: list[str], name: str) -> str:
        i = idx.get(name)
        return row[i] if i is not None and i < len(row) else ""

    pulses: list[PulseSpec] = []
    for n, row in enumerate(rows[1:], start=2):
        if not any(c.strip() for c in row):
            continue
        rw = f"{where} row {n}"
        pid_text = get(row, "pulse_id").strip()
        if not pid_text.isdigit():
            raise PlanError(f"{rw}: pulse_id must be a whole number, got {pid_text!r}")
        x, y = _float(get(row, "x_mm"), "x_mm", rw), _float(get(row, "y_mm"), "y_mm", rw)
        if x is None or y is None:
            raise PlanError(f"{rw}: missing coordinates")
        pulses.append(PulseSpec(
            pulse_id=int(pid_text), x_mm=x, y_mm=y,
            energy_j=_float(get(row, "energy"), "energy", rw),
            csv_duration=_float(get(row, "duration"), "duration", rw),
            standoff_mm=_float(get(row, "standoff"), "standoff", rw),
            crater_mm=_float(get(row, "crater_mm"), "crater_mm", rw),
            x_px=_float(get(row, "x_px"), "x_px", rw),
            y_px=_float(get(row, "y_px"), "y_px", rw),
        ))
    raw_rows = tuple(tuple(c.strip() for c in r) for r in rows if any(c.strip() for c in r))
    return CsvPlan(header, tuple(pulses), header_line, raw_rows)


def parse_csv(path: Path) -> CsvPlan:
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise PlanError(f"Cannot read {path}: {exc}") from exc
    return parse_csv_text(text, Path(path).name)


# ----------------------------------------------------------------------------- coords.txt and G-code


def parse_coords_txt(path: Path) -> dict[int, tuple[float, float]]:
    out: dict[int, tuple[float, float]] = {}
    for line in Path(path).read_text(encoding="utf-8", errors="ignore").splitlines():
        m = _COORDS_RE.search(line)
        if m:
            out[int(m[1])] = (float(m[2]), float(m[3]))
    return out


def parse_gcode(path: Path) -> list[tuple[int, float, float]]:
    """(pulse_id, x, y) in program order, from the `; pulse N:` comment followed by its G0 move."""
    out: list[tuple[int, float, float]] = []
    pending: Optional[int] = None
    for line in Path(path).read_text(encoding="utf-8", errors="ignore").splitlines():
        s = line.strip()
        m = _GCODE_PULSE_RE.match(s)
        if m:
            pending = int(m[1])
            continue
        m = _GCODE_MOVE_RE.match(s)
        if m and pending is not None:
            out.append((pending, float(m[1]), float(m[2])))
            pending = None
    return out


# ----------------------------------------------------------------------------- plan transform


@dataclass(frozen=True)
class PlanTransform:
    """plan mm -> canvas px:  canvas = A + s * R(rot) @ (x, -y)   (same as the Aligner's PlanTransform)."""

    ax: float
    ay: float
    px_per_mm: float
    rot_deg: float

    def matrix(self) -> np.ndarray:
        r = math.radians(self.rot_deg)
        s = self.px_per_mm
        return np.array([[s * math.cos(r), -s * math.sin(r), self.ax], [s * math.sin(r), s * math.cos(r), self.ay]])

    def to_canvas(self, xy_mm: Iterable[tuple[float, float]]) -> np.ndarray:
        pts = np.array([[x, -y] for x, y in xy_mm], float).reshape(-1, 2)
        M = self.matrix()
        return pts @ M[:, :2].T + M[:, 2]

    def as_aligner_fallback(self) -> dict[str, float]:
        return dict(ax=self.ax, ay=self.ay, px_per_mm=self.px_per_mm, rot_deg=self.rot_deg)


def fit_plan_transform(header: CsvHeader, pulses: Iterable[PulseSpec]) -> tuple[PlanTransform, float, float]:
    """Plan transform from the CSV: A and scale from the header, rotation fitted from x_px, y_px.

    Works with one pulse. Returns (transform, rms_px, max_px). With no pixel columns the
    rotation is 0 and the residual NaN.
    """
    s = 1.0 / header.mm_per_px
    vec_mm, vec_px = [], []
    for p in pulses:
        if p.x_px is None or p.y_px is None:
            continue
        v = np.array([p.x_mm, -p.y_mm]) * s
        if np.hypot(*v) < 1e-9:
            continue
        vec_mm.append(v)
        vec_px.append(np.array([p.x_px - header.ax, p.y_px - header.ay]))
    if not vec_mm:
        return PlanTransform(header.ax, header.ay, s, 0.0), float("nan"), float("nan")
    a, b = np.array(vec_mm), np.array(vec_px)
    # best rotation (fixed scale and origin): angle of sum of cross / dot
    cross = float(np.sum(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]))
    dot = float(np.sum(a[:, 0] * b[:, 0] + a[:, 1] * b[:, 1]))
    rot = math.degrees(math.atan2(cross, dot))
    t = PlanTransform(header.ax, header.ay, s, rot)
    pts = [p for p in pulses if p.x_px is not None and p.y_px is not None]
    pred = t.to_canvas([(p.x_mm, p.y_mm) for p in pts])
    err = np.hypot(pred[:, 0] - np.array([p.x_px for p in pts]), pred[:, 1] - np.array([p.y_px for p in pts]))
    return t, float(np.sqrt(np.mean(err ** 2))), float(err.max())


# ----------------------------------------------------------------------------- Excel datasheets


@dataclass(frozen=True)
class ExcelRow:
    pulse_id: int
    energy_j: Optional[float]
    laser_type: Optional[str]
    tfl_duration: Optional[str]
    crater_volume: Optional[str]


@dataclass(frozen=True)
class ExcelSheet:
    path: Path
    raw_header_line: str
    raw_rows: tuple[tuple[str, ...], ...]
    rows: tuple[ExcelRow, ...]


def _cell_text(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def read_excel_datasheet(path: Path) -> ExcelSheet:
    """Read a datasheet made by Overlay-reconfig `process_stone.py` (read-only)."""
    try:
        import openpyxl  # optional dependency, only when Excel is used
    except ImportError as exc:  # pragma: no cover
        raise PlanError("openpyxl is not installed; Excel datasheets cannot be read") from exc
    try:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001 - any unreadable workbook
        raise PlanError(f"Cannot open {Path(path).name}: {exc}") from exc
    try:
        if "Pulses" not in wb.sheetnames or "Raw Data" not in wb.sheetnames:
            raise PlanError(f"{Path(path).name}: needs sheets 'Pulses' and 'Raw Data'")
        raw = [tuple(_cell_text(c) for c in r) for r in wb["Raw Data"].iter_rows(values_only=True)]
        raw = [tuple(c for c in r) for r in raw if any(r)]
        header_line = raw[0][0] if raw and raw[0] and raw[0][0].startswith("#") else ""
        raw_rows = tuple(raw[1:] if header_line else raw)
        pulses_rows = list(wb["Pulses"].iter_rows(values_only=True))
    finally:
        wb.close()
    if not pulses_rows:
        raise PlanError(f"{Path(path).name}: empty Pulses sheet")
    cols = [_cell_text(c) for c in pulses_rows[0]]
    idx = {c: i for i, c in enumerate(cols)}
    for need in ("Pulse #", "Laser Type"):
        if need not in idx:
            raise PlanError(f"{Path(path).name}: Pulses sheet has no '{need}' column")

    def cell(r: tuple, name: str) -> Any:
        i = idx.get(name)
        return r[i] if i is not None and i < len(r) else None

    rows: list[ExcelRow] = []
    for r in pulses_rows[1:]:
        pid = cell(r, "Pulse #")
        if pid is None or _cell_text(pid) == "":
            continue
        try:
            pid_int = int(float(pid))
        except (TypeError, ValueError) as exc:
            raise PlanError(f"{Path(path).name}: bad Pulse # {pid!r}") from exc
        e = cell(r, "Laser Intensity / Energy")
        rows.append(ExcelRow(
            pulse_id=pid_int,
            energy_j=float(e) if e not in (None, "") else None,
            laser_type=_cell_text(cell(r, "Laser Type")) or None,
            tfl_duration=_cell_text(cell(r, "TFL Duration")) or None,
            crater_volume=_cell_text(cell(r, "Crater Volume")) or None,
        ))
    return ExcelSheet(Path(path), header_line, raw_rows, tuple(rows))


def _norm_cell(c: str) -> Any:
    try:
        return round(float(c), 6)
    except ValueError:
        return c.strip()


def _norm_rows(rows: Iterable[Iterable[str]]) -> tuple:
    out = []
    for r in rows:
        cells = [_norm_cell(c) for c in r]
        while cells and cells[-1] == "":
            cells.pop()
        out.append(tuple(cells))
    return tuple(out)


def excel_matches_csv(sheet: ExcelSheet, plan: CsvPlan) -> bool:
    """True when the datasheet's Raw Data reproduces the CSV exactly (header line and rows)."""
    if sheet.raw_header_line and _clean_line(sheet.raw_header_line) != _clean_line(plan.raw_header_line):
        return False
    return _norm_rows(sheet.raw_rows) == _norm_rows(plan.raw_rows)


class ExcelIndex:
    """All datasheets in a folder, read once. Unreadable files are listed in `errors`."""

    def __init__(self, folder: Optional[Path]):
        self.sheets: list[ExcelSheet] = []
        self.errors: dict[str, str] = {}
        if folder is None or not Path(folder).is_dir():
            return
        for f in sorted(Path(folder).glob("*.xlsx")):
            if f.name.startswith("~$"):
                continue
            try:
                self.sheets.append(read_excel_datasheet(f))
            except PlanError as exc:
                self.errors[f.name] = str(exc)

    def match(self, plan: CsvPlan) -> list[ExcelSheet]:
        return [s for s in self.sheets if excel_matches_csv(s, plan)]


# ----------------------------------------------------------------------------- summary.csv


def read_summary(plan_dir: Path) -> dict[str, dict[str, str]]:
    p = Path(plan_dir) / "summary.csv"
    if not p.is_file():
        return {}
    with open(p, encoding="utf-8-sig", newline="") as fh:
        return {row["image"].strip(): {k: (v or "").strip() for k, v in row.items()} for row in csv.DictReader(fh) if row.get("image")}


# ----------------------------------------------------------------------------- discovery


@dataclass(frozen=True)
class StoneEntry:
    stone_id: str
    mode: str  # "stone" or "bego"
    treatable: bool
    reason: str  # why not treatable, or ""
    n_pulses: Optional[int]
    files: dict[str, Path] = field(default_factory=dict)


def stone_files(stone_id: str, reference_dir: Path, plan_dir: Path) -> dict[str, Path]:
    plan_dir, reference_dir = Path(plan_dir), Path(reference_dir)
    return {
        "reference": reference_dir / f"{stone_id}.jpg",
        "overlay": plan_dir / f"{stone_id}_overlay.png",
        "silhouette": plan_dir / f"{stone_id}_silhouette.png",
        "coords": plan_dir / f"{stone_id}_coords.txt",
        "csv": plan_dir / f"{stone_id}{CSV_SUFFIX}",
        "gcode": plan_dir / f"{stone_id}_pulses.gcode",
        "annotated": plan_dir / f"{stone_id}_annotated.png",
    }


def _count_csv_pulses(path: Path) -> Optional[int]:
    try:
        return len(parse_csv(path).pulses)
    except PlanError:
        return None


def discover(reference_dir: Path, plan_dir: Path) -> list[StoneEntry]:
    """Every stone found in the two folders, natural order, with Bego last. Untreatable ones carry a reason."""
    reference_dir, plan_dir = Path(reference_dir), Path(plan_dir)
    ids: set[str] = set()
    if plan_dir.is_dir():
        ids |= {f.name[: -len(CSV_SUFFIX)] for f in plan_dir.glob(f"*{CSV_SUFFIX}")}
    if reference_dir.is_dir():
        ids |= {f.stem for f in reference_dir.glob("*.jpg")}
    out: list[StoneEntry] = []
    for sid in sorted(ids, key=natural_key):
        files = stone_files(sid, reference_dir, plan_dir)
        n = _count_csv_pulses(files["csv"]) if files["csv"].is_file() else None
        if sid.lower() == BEGO_ID:
            ok = files["csv"].is_file() and files["overlay"].is_file() and bool(n)
            out.append(StoneEntry(sid, "bego", ok, "" if ok else "Bego CSV or overlay missing", n, files))
            continue
        need = ["reference", "overlay", "silhouette", "coords", "csv"]
        missing = [k for k in need if not files[k].is_file()]
        if not files["csv"].is_file():
            reason = "no plan files (photo only)"
        elif n is None:
            reason = "CSV cannot be read"
        elif n == 0:
            reason = "plan has no pulses"
        elif missing:
            reason = "missing " + ", ".join(missing)
        else:
            reason = ""
        out.append(StoneEntry(sid, "stone", reason == "", reason, n, files))
    out.sort(key=lambda e: (e.mode == "bego", natural_key(e.stone_id)))
    return out


# ----------------------------------------------------------------------------- loading and validation


@dataclass
class ValidationReport:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


@dataclass
class StonePlan:
    stone_id: str
    mode: str
    csv: CsvPlan
    pulses: tuple[PulseSpec, ...]
    transform: PlanTransform
    fit_rms_px: float
    fit_max_px: float
    files: dict[str, Path]
    excel_path: Optional[Path]
    summary: dict[str, str]
    report: ValidationReport

    @property
    def pulse_ids(self) -> list[int]:
        return [p.pulse_id for p in self.pulses]

    def pulse(self, pulse_id: int) -> PulseSpec:
        for p in self.pulses:
            if p.pulse_id == pulse_id:
                return p
        raise KeyError(pulse_id)


def join_excel(pulses: Iterable[PulseSpec], sheet: ExcelSheet, report: ValidationReport) -> tuple[PulseSpec, ...]:
    rows = {r.pulse_id: r for r in sheet.rows}
    pulses = tuple(pulses)
    ids = {p.pulse_id for p in pulses}
    if set(rows) != ids:
        report.errors.append(f"Excel {sheet.path.name}: Pulse # set differs from the CSV "
                             f"(only in Excel: {sorted(set(rows) - ids)}, only in CSV: {sorted(ids - set(rows))})")
        return pulses
    out = []
    for p in pulses:
        r = rows[p.pulse_id]
        if r.energy_j is None or p.energy_j is None or abs(r.energy_j - p.energy_j) > 1e-6:
            report.errors.append(f"Excel {sheet.path.name}: pulse {p.pulse_id} energy {r.energy_j} differs from CSV {p.energy_j}")
        if r.laser_type not in LASER_TYPES:
            report.errors.append(f"Excel {sheet.path.name}: pulse {p.pulse_id} has laser type {r.laser_type!r}")
        elif r.laser_type == "TFL" and r.tfl_duration not in TFL_DURATIONS:
            report.errors.append(f"Excel {sheet.path.name}: TFL pulse {p.pulse_id} has TFL duration {r.tfl_duration!r}")
        elif r.laser_type == "Ho:YAG" and (r.tfl_duration or "N/A") != "N/A":
            report.errors.append(f"Excel {sheet.path.name}: Ho:YAG pulse {p.pulse_id} has a TFL duration {r.tfl_duration!r}")
        out.append(replace(p, laser_type=r.laser_type,
                           tfl_duration=r.tfl_duration if r.laser_type == "TFL" else None,
                           crater_volume=r.crater_volume))
    return tuple(out)


def load_plan(
    stone_id: str,
    reference_dir: Path,
    plan_dir: Path,
    excel_index: Optional[ExcelIndex] = None,
    *,
    plan_fit_max_px: float = 1.0,
) -> StonePlan:
    """Load and validate one stone (or Bego). Raises PlanError only when the CSV cannot be read."""
    files = stone_files(stone_id, Path(reference_dir), Path(plan_dir))
    mode = "bego" if stone_id.lower() == BEGO_ID else "stone"
    csv_plan = parse_csv(files["csv"])
    report = ValidationReport()
    pulses = csv_plan.pulses

    ids = [p.pulse_id for p in pulses]
    if not pulses:
        report.errors.append("The plan has no pulses; the stone cannot be treated")
    if len(set(ids)) != len(ids):
        dup = sorted({i for i in ids if ids.count(i) > 1})
        report.errors.append(f"Duplicate pulse IDs: {dup}")
    elif ids and sorted(ids) != list(range(1, len(ids) + 1)):
        report.errors.append(f"Pulse IDs are not 1..{len(ids)}: {sorted(ids)[:10]}...")
    if ids and ids != sorted(ids):
        report.warnings.append("CSV rows are not in pulse_id order; firing order follows pulse_id")
        pulses = tuple(sorted(pulses, key=lambda p: p.pulse_id))
    for p in pulses:
        if p.energy_j is None:
            report.errors.append(f"Pulse {p.pulse_id}: no energy")
    if any(p.crater_mm is None for p in pulses):
        report.warnings.append("Some pulses have no crater_mm")

    transform, rms, mx = fit_plan_transform(csv_plan.header, pulses)
    if pulses and math.isnan(rms):
        report.errors.append("CSV has no x_px, y_px columns: plan transform cannot be built")
    elif pulses and mx > plan_fit_max_px:
        report.errors.append(f"CSV plan fit residual {mx:.2f} px exceeds {plan_fit_max_px:.2f} px")

    if mode == "stone":
        for key in ("reference", "overlay", "silhouette", "coords"):
            if not files[key].is_file():
                report.errors.append(f"Missing {key} file: {files[key].name}")
        mm = canvas_mismatch(files["overlay"], files["silhouette"])
        if mm is not None:
            (ow, oh), (sw, sh) = mm
            what = f"Overlay {ow}x{oh} px and silhouette {sw}x{sh} px differ"
            if max(abs(ow - sw), abs(oh - sh)) <= SILHOUETTE_TOLERANCE_PX:
                report.warnings.append(f"{what}: the silhouette is resized onto the overlay canvas for Auto "
                                       "(under 1 px change)")
            else:
                report.errors.append(f"{what}: they must share one canvas. Export the plan files again")
        if files["coords"].is_file():
            co = parse_coords_txt(files["coords"])
            if set(co) != set(ids):
                report.errors.append("coords.txt pulse IDs differ from the CSV")
            else:
                worst = max((max(abs(co[p.pulse_id][0] - p.x_mm), abs(co[p.pulse_id][1] - p.y_mm)) for p in pulses), default=0.0)
                if worst > 0.006:
                    report.errors.append(f"coords.txt differs from the CSV by {worst:.3f} mm")
    elif not files["overlay"].is_file():
        report.errors.append(f"Missing overlay file: {files['overlay'].name}")

    if files["gcode"].is_file():
        g = parse_gcode(files["gcode"])
        by_id = {p.pulse_id: p for p in pulses}
        if [i for i, _, _ in g] != sorted(by_id):
            report.warnings.append("G-code does not visit the pulses in ID order (ignored; pulse_id is the firing order)")
        bad = [i for i, x, y in g if i in by_id and max(abs(x - by_id[i].x_mm), abs(y - by_id[i].y_mm)) > 0.002]
        if bad:
            report.warnings.append(f"G-code coordinates differ from the CSV for pulses {bad[:8]}")

    summary = read_summary(plan_dir).get(stone_id, {})
    if summary.get("n_pulses", "").isdigit() and int(summary["n_pulses"]) != len(pulses):
        report.warnings.append(f"summary.csv lists {summary['n_pulses']} pulses, the CSV has {len(pulses)}")

    excel_path = None
    if excel_index is not None:
        matches = excel_index.match(csv_plan)
        if len(matches) > 1:
            report.errors.append("More than one Excel datasheet matches this CSV: " + ", ".join(m.path.name for m in matches))
        elif matches:
            excel_path = matches[0].path
            pulses = join_excel(pulses, matches[0], report)
    if excel_path is None:
        report.warnings.append("No Excel datasheet: laser type and TFL duration are not assigned")

    return StonePlan(stone_id, mode, csv_plan, tuple(pulses), transform, rms, mx, files, excel_path, summary, report)
