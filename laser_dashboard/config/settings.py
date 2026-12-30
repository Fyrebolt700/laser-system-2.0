"""Settings: frozen dataclasses loaded from JSON.

`defaults.json` (shipped inside the package) is the single source of default values. An
optional user file is deep-merged over it. Unknown keys, missing keys and wrong types are
errors, so a typo in settings.json fails at start-up instead of being ignored.
Every session stores a snapshot of the effective settings in its manifest.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, is_dataclass
from pathlib import Path
from typing import Any, Optional, Union, get_type_hints

DEFAULTS_PATH = Path(__file__).with_name("defaults.json")
CONFIG_ENV_VAR = "LASER_DASHBOARD_CONFIG"
IMPLICIT_CONFIG_NAME = "settings.json"


class SettingsError(ValueError):
    pass


@dataclass(frozen=True)
class PathsSettings:
    sessions_dir: str
    calibration_dir: str
    log_dir: str
    reference_dir: str  # stone reference photos: <reference_dir>/<id>.jpg
    plan_dir: str  # overlays, silhouettes, coords, CSV, G-code, summary.csv, bego files
    excel_dir: str  # treatment datasheets (may be empty or missing)
    aligner_dir: str  # folder that holds stone_aligner's aligner.py, registration.py, config.py


@dataclass(frozen=True)
class SessionSettings:
    operator: str


@dataclass(frozen=True)
class AccuracySettings:
    tolerance_mm: float  # hard limit
    goal_mm: float  # design goal


@dataclass(frozen=True)
class MotionSettings:
    port: str
    baud: int
    status_hz: float
    travel_feed: float  # mm/min, XY travel
    approach_feed: float  # mm/min, final approach to a target
    z_feed: float  # mm/min, Z moves other than probing
    clearance_mm: float  # lift above the known surface for XY travel
    approach_mm: float  # every target is approached from -X, -Y by this much (backlash)
    homing_timeout_s: float
    command_timeout_s: float
    move_timeout_s: float
    settle_s: float


@dataclass(frozen=True)
class SensorSettings:
    port: str
    baud: int
    tare_min_samples: int
    tare_max_spread_g: float
    stale_after_s: float
    min_rate_hz: float
    default_scale_g_per_count: float  # used until a weight calibration is saved


@dataclass(frozen=True)
class TouchSettings:
    drop_threshold_g: float
    abort_rise_g: float
    step_mm: float
    feed: float
    max_travel_mm: float
    surface_travel_mm: float  # Find surface / Set up stone search this far down (the fiber tip may sit higher after a fiber change)
    start_above_mm: float  # the descent slows to the touch feed this far above the predicted surface
    baseline_samples: int
    baseline_max_spread_g: float
    settle_s: float  # wait before the baseline (fiber in water) and after each step
    backoff_mm: float  # rise after the touch (still touching, not bent) until a lift is saved for the laser (Calibration > Fiber lift)
    contact_min_g: float  # the load must stay this far below baseline for the fiber to count as touching
    sample_timeout_s: float
    fast_approach: bool  # descend continuously (jog) watching every sample; false: fine steps only
    fast_max_feed: float  # mm/min cap of the continuous descent (also limited to one step_mm per sample)
    fast_lift_mm: float  # lift step when the fiber is found touching before a probe starts


@dataclass(frozen=True)
class MicroscopeSettings:
    camera_name: str
    camera_index: int
    width: int
    height: int


@dataclass(frozen=True)
class RecorderSettings:
    camera_name: str
    camera_index: int
    width: int
    height: int
    segment_seconds: int


@dataclass(frozen=True)
class CameraSetupSettings:
    fiber_clearance_mm: float  # focus and register with the fiber this far above the surface
    geometry_step_mm: float
    geometry_dz_mm: float
    height_span_mm: float  # pictures up to this far above the focus height show how the scale changes with Z
    min_peak: float
    max_rms_px: float
    scale_keep_pct: float  # a new stone keeps the last camera scale when a test move agrees this well
    offset_accept_mm: float
    offset_keep_mm: float  # new marks this close to the default offset do not replace it without asking
    default_offset_version: str  # made the default once, on the machine whose calibration folder has it
    image_still_threshold: float  # picture movement between frames (core.calibration.motion_difference): ripples
    still_timeout_s: float
    parallax_threshold_mm: float


@dataclass(frozen=True)
class RegistrationSettings:
    scale_tolerance_pct: float  # Aligner SCALE_TOLERANCE_PCT
    scale_check_pct: float  # registration scale vs measured s(h). The mm scale of a stone photo can be 3-4 % off (stone 12)
    plan_fit_max_px: float
    verify_max_mm: float
    shape_correction_max_mm: float
    drift_warn_mm: float
    drift_block_mm: float
    drift_every_n: int
    drift_min_peak: float


@dataclass(frozen=True)
class TreatSettings:
    auto_touch: bool
    first_crater_check_stones: bool
    first_crater_warn_mm: float
    first_crater_block_mm: float  # above this the dashboard asks before it continues
    crater_ok_mm: float  # Correct from crater: closer than this is on target, nothing is changed
    crater_average_mm: float  # up to this the correction is averaged with the earlier ones, above it is taken in full
    crater_ask_mm: float  # above this the dashboard asks first (wrong click? fiber moved?)
    ink_lift_mm: float  # ink mode: lift this far above the stone between pulses (start value on the Treat tab)
    swap_lift_mm: float  # Next stone: lift this far, room for the hands


@dataclass(frozen=True)
class BegoSettings:
    radius_mm: float
    radius_tolerance_mm: float
    fit_max_rms_mm: float


@dataclass(frozen=True)
class Settings:
    paths: PathsSettings
    session: SessionSettings
    accuracy: AccuracySettings
    motion: MotionSettings
    sensor: SensorSettings
    touch: TouchSettings
    microscope: MicroscopeSettings
    recorder: RecorderSettings
    camera_setup: CameraSetupSettings
    registration: RegistrationSettings
    treat: TreatSettings
    bego: BegoSettings

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _deep_merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def _build(cls: type, data: Any, where: str) -> Any:
    if not isinstance(data, dict):
        raise SettingsError(f"{where}: expected an object, got {type(data).__name__}")
    hints = get_type_hints(cls)
    unknown = sorted(set(data) - set(hints))
    if unknown:
        raise SettingsError(f"{where}: unknown key(s) {unknown}")
    missing = sorted(set(hints) - set(data))
    if missing:
        raise SettingsError(f"{where}: missing key(s) {missing}")
    kwargs: dict[str, Any] = {}
    for name, tp in hints.items():
        value, path = data[name], f"{where}.{name}" if where else name
        if is_dataclass(tp):
            kwargs[name] = _build(tp, value, path)
        elif tp is bool:
            kwargs[name] = _expect(value, bool, path, bool)
        elif tp is int:
            kwargs[name] = _expect(value, int, path, int)
        elif tp is float:
            kwargs[name] = float(_expect(value, (int, float), path, float))
        elif tp is str:
            kwargs[name] = _expect(value, str, path, str)
        else:  # pragma: no cover - guards future edits
            raise SettingsError(f"{path}: unsupported settings type {tp}")
    return cls(**kwargs)


def _expect(value: Any, types: Any, path: str, label: Any) -> Any:
    # bool is a subclass of int; never accept it where a number is expected
    if isinstance(value, bool) and types is not bool:
        raise SettingsError(f"{path}: expected {label.__name__}, got bool")
    if not isinstance(value, types):
        raise SettingsError(f"{path}: expected {label.__name__}, got {type(value).__name__}")
    return value


def _read_json(path: Path) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except OSError as exc:
        raise SettingsError(f"Cannot read settings file {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise SettingsError(f"Invalid JSON in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise SettingsError(f"{path}: top level must be an object")
    return data


def find_config_path(explicit: Optional[Union[str, Path]] = None) -> Optional[Path]:
    """Explicit path, then $LASER_DASHBOARD_CONFIG, then ./settings.json, then settings.json in the
    project folder (next to README.md), else None."""
    if explicit:
        return Path(explicit)
    env = os.environ.get(CONFIG_ENV_VAR)
    if env:
        return Path(env)
    for implicit in (Path.cwd() / IMPLICIT_CONFIG_NAME, project_root() / IMPLICIT_CONFIG_NAME):
        if implicit.is_file():
            return implicit
    return None


def check_overrides(data: dict) -> Settings:
    """Settings that a user file with this content would give; raises SettingsError if it is invalid."""
    return _build(Settings, _deep_merge(_read_json(DEFAULTS_PATH), data), "")


def load_settings(path: Optional[Union[str, Path]] = None) -> Settings:
    """Load defaults, then merge the user file at `path` (if any) over them."""
    data = _read_json(DEFAULTS_PATH)
    if path is not None:
        data = _deep_merge(data, _read_json(Path(path)))
    return _build(Settings, data, "")


def project_root() -> Path:
    """The folder that holds the `laser_dashboard` package (laser_system_2.0)."""
    return Path(__file__).resolve().parents[2]


def resolve_dir(value: str, base: Optional[Path] = None) -> Optional[Path]:
    """Expand ~ and make a configured directory absolute; None when the setting is empty (not used).

    Relative paths are relative to `base` (the main program passes the project folder, so
    the dashboard finds its folders wherever it is started from), else the working directory.
    """
    if not str(value).strip():
        return None
    p = Path(value).expanduser()
    if not p.is_absolute() and base is not None:
        p = Path(base) / p
    return p.resolve()
