"""Shared data contracts (design sections 3, 7 and phase 0.5).

Everything here is a small frozen dataclass or an enum. No Qt, no I/O. Services publish
these as immutable snapshots; the application layer posts Command objects to services.
Mapping and tuple fields are treated as read-only by convention.

Changes to this file go through the design document first.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, ClassVar, Mapping, Optional

# ----------------------------------------------------------------------------- geometry


@dataclass(frozen=True)
class Pose:
    """A machine position in GRBL machine coordinates (mm)."""

    x: float
    y: float
    z: float

    def __post_init__(self) -> None:
        for name in ("x", "y", "z"):
            if not math.isfinite(getattr(self, name)):
                raise ValueError(f"Pose.{name} must be finite, got {getattr(self, name)!r}")

    def as_tuple(self) -> tuple[float, float, float]:
        return (self.x, self.y, self.z)

    def xy(self) -> tuple[float, float]:
        return (self.x, self.y)


# ----------------------------------------------------------------------------- CNC status


class MachineState(str, Enum):
    DISCONNECTED = "Disconnected"
    IDLE = "Idle"
    RUN = "Run"
    JOG = "Jog"
    HOLD = "Hold"
    ALARM = "Alarm"
    HOME = "Home"
    DOOR = "Door"
    CHECK = "Check"
    SLEEP = "Sleep"


class PositionConfidence(str, Enum):
    """Whether the reported position can be trusted (design section 7.1)."""

    KNOWN = "known"
    UNCERTAIN = "uncertain"
    LOST = "lost"


@dataclass(frozen=True)
class StatusSnapshot:
    """One GRBL status report, published by MotionService."""

    t_monotonic: float
    state: MachineState
    machine_pos: Optional[Pose] = None
    work_pos: Optional[Pose] = None
    planner_buffer: Optional[int] = None
    confidence: PositionConfidence = PositionConfidence.LOST

    @classmethod
    def disconnected(cls, t_monotonic: float = 0.0) -> "StatusSnapshot":
        return cls(t_monotonic=t_monotonic, state=MachineState.DISCONNECTED)


# ----------------------------------------------------------------------------- sensor


@dataclass(frozen=True)
class SensorSample:
    """One load-cell line: seq, host receive time and raw count, plus calibrated grams."""

    seq: int
    t_monotonic: float
    raw: int
    grams: Optional[float] = None

    def __post_init__(self) -> None:
        if self.seq < 0:
            raise ValueError("SensorSample.seq must be >= 0")
        if self.grams is not None and not math.isfinite(self.grams):
            raise ValueError("SensorSample.grams must be finite")


class ProbeReason(str, Enum):
    TOUCHED = "touched"
    ABORTED_RISE = "aborted-rise"
    STALE_SENSOR = "stale-sensor"
    TRAVEL_LIMIT = "travel-limit"
    CONTACT_LOST = "contact-lost"  # touched, but contact was lost after the back-off
    NOT_READY = "not-ready"  # preflight failed, nothing moved
    CANCELLED = "cancelled"
    FAULT = "fault"


@dataclass(frozen=True)
class ProbeResult:
    """Result object returned by ProbeRoutine. Callers must check it.

    `z_touch` is the machine Z where the load drop was seen; `z_final` the Z after the
    back-off (fiber touching but not bent). Both are None unless touched.
    """

    touched: bool
    reason: ProbeReason
    z_touch: Optional[float] = None
    z_final: Optional[float] = None
    baseline_g: Optional[float] = None
    touch_load_g: Optional[float] = None
    backoff_load_g: Optional[float] = None
    force_trace: tuple[SensorSample, ...] = ()
    message: str = ""

    def __post_init__(self) -> None:
        if self.touched != (self.reason is ProbeReason.TOUCHED):
            raise ValueError("ProbeResult.touched must be true exactly when reason is TOUCHED")
        if self.touched and self.z_touch is None:
            raise ValueError("A touched ProbeResult needs z_touch")


# ----------------------------------------------------------------------------- camera


@dataclass(frozen=True)
class Frame:
    """One camera frame. `image` is an opaque array (numpy BGR); excluded from equality."""

    frame_id: int
    t_monotonic: float
    width: int
    height: int
    image: Any = field(default=None, compare=False, repr=False)

    def __post_init__(self) -> None:
        if self.frame_id < 0:
            raise ValueError("Frame.frame_id must be >= 0")
        if self.width <= 0 or self.height <= 0:
            raise ValueError("Frame size must be positive")


@dataclass(frozen=True)
class StationaryFrame:
    """A frame captured while the stage was Idle, settled and the image still (design 7.4)."""

    frame: Frame
    pose_before: Pose
    pose_after: Pose
    height_mm: Optional[float] = None  # h = Z_camera - Z_surface, when the surface is known

    @property
    def pose(self) -> Pose:
        return self.pose_after


@dataclass(frozen=True)
class CameraSetting:
    """Everything that depends on the camera's focus and height, measured per stone (design 6.2.2).

    `g` is the 2x2 matrix that maps an image-pixel offset times the scale to a machine move:
    machine_mm = g @ (u - c) / s(h). `s_ref` is px/mm at `h_ref`; `dsdh` the slope of s(h).
    `offset` is the fiber offset o: T_fiber = T_cam + o.
    `lean` is how far (mm) the point under the crosshair moves on the stone per mm of height: the camera does not
    look exactly along Z. `slope_from` is "pictures" when dsdh and lean were measured by comparing heights.
    """

    g: tuple[tuple[float, float], tuple[float, float]]
    s_ref: float
    h_ref: float
    dsdh: float
    offset: tuple[float, float]
    z_surface: float
    width: int = 640
    height: int = 480
    camera_name: str = ""
    created: str = ""
    offset_marks: int = 0
    offset_spread_mm: Optional[float] = None
    geometry_rms_px: Optional[float] = None
    sharpness: Optional[float] = None
    version: str = ""
    lean: tuple[float, float] = (0.0, 0.0)
    slope_from: str = ""

    def __post_init__(self) -> None:
        if not (self.s_ref > 0 and math.isfinite(self.s_ref)):
            raise ValueError("CameraSetting.s_ref must be a positive number")
        if len(self.g) != 2 or any(len(r) != 2 for r in self.g):
            raise ValueError("CameraSetting.g must be 2x2")

    def scale(self, h: float) -> float:
        """px/mm at height h. A camera at distance W sees s_ref * W / (W + dh), with W = -s_ref / dsdh."""
        return self.s_ref / max(1.0 - self.dsdh * (h - self.h_ref) / self.s_ref, 0.05)


# ----------------------------------------------------------------------------- plan


@dataclass(frozen=True)
class PulseSpec:
    """One planned pulse. `pulse_id` is the stable key for every join and the firing order.

    Laser settings shown to the operator: `energy_j` (CSV), `laser_type` and `tfl_duration`
    (Excel datasheet, when one matches). `csv_duration`, `crater_mm` and `standoff_mm` are
    plan data from the CSV (meaning of `duration` unconfirmed, `crater_mm` nominal).
    """

    pulse_id: int
    x_mm: float
    y_mm: float
    energy_j: Optional[float] = None
    laser_type: Optional[str] = None
    tfl_duration: Optional[str] = None
    csv_duration: Optional[float] = None
    standoff_mm: Optional[float] = None
    crater_mm: Optional[float] = None
    x_px: Optional[float] = None
    y_px: Optional[float] = None
    crater_volume: Optional[str] = None

    def __post_init__(self) -> None:
        if isinstance(self.pulse_id, bool) or not isinstance(self.pulse_id, int) or self.pulse_id < 0:
            raise ValueError("PulseSpec.pulse_id must be an int >= 0")
        if not (math.isfinite(self.x_mm) and math.isfinite(self.y_mm)):
            raise ValueError("PulseSpec coordinates must be finite")

    def laser_settings(self) -> tuple[Optional[float], Optional[str], Optional[str]]:
        return (self.energy_j, self.laser_type, self.tfl_duration)

    def setting_label(self) -> str:
        """The laser setting in words: "Ho:YAG 0.6 J", "TFL Long 0.8 J", or "0.6 J" without a datasheet."""
        energy = f"{self.energy_j:g} J" if self.energy_j is not None else "energy ?"
        return " ".join(x for x in (self.laser_type, self.tfl_duration, energy) if x)


class PulseState(str, Enum):
    """Per-pulse run state (reported by the go_to_pulse routine)."""

    PENDING = "PENDING"
    MOVING = "MOVING"
    SETTLING = "SETTLING"
    TOUCHING = "TOUCHING"
    READY = "READY"
    DONE = "DONE"
    SKIPPED = "SKIPPED"
    FAULT = "FAULT"


# ----------------------------------------------------------------------------- registration

Matrix2x3 = tuple[tuple[float, float, float], tuple[float, float, float]]


@dataclass(frozen=True)
class RegistrationResult:
    """Registration result plus what the dashboard adds (design section 7.6).

    `matrix` maps overlay-canvas px to live px (Aligner M); for Bego (method `disc-edge`) it
    maps plan mm (x, -y) to live px. Targets are machine mm keyed by pulse_id and are only
    published when `reliable` is true, or when the operator accepted the result anyway (`overridden`).
    """

    reliable: bool
    method: str
    grade: str
    inliers: Optional[int]
    residual_px: Optional[float]
    residual_mm: Optional[float]
    rotation_deg: float
    scale_px_per_mm: float
    matrix: Matrix2x3
    capture_pose: Pose
    stone_id: str = ""
    capture_height_mm: Optional[float] = None
    uncertainty_mm: Optional[float] = None
    metrics: Mapping[str, Any] = field(default_factory=dict)
    scale_check: Mapping[str, Any] = field(default_factory=dict)
    notes: tuple[str, ...] = ()
    calibration_versions: Mapping[str, str] = field(default_factory=dict)
    camera_targets: Mapping[int, tuple[float, float]] = field(default_factory=dict)
    fiber_targets: Mapping[int, tuple[float, float]] = field(default_factory=dict)
    fiber_offset_version: str = ""
    overridden: bool = False  # not reliable, but the operator chose to use it

    def __post_init__(self) -> None:
        if len(self.matrix) != 2 or any(len(row) != 3 for row in self.matrix):
            raise ValueError("RegistrationResult.matrix must be 2x3")
        if not (self.reliable or self.overridden) and (self.camera_targets or self.fiber_targets):
            raise ValueError("Targets must not be published for an unreliable registration")


# ----------------------------------------------------------------------------- app-wide snapshot


@dataclass(frozen=True)
class DeviceHealth:
    connected: bool = False
    detail: str = ""


@dataclass(frozen=True)
class AppSnapshot:
    """Everything the status strip needs. The UI reads this; only services and the application layer write it."""

    status: StatusSnapshot = field(default_factory=StatusSnapshot.disconnected)
    sensor: Optional[SensorSample] = None
    microscope: DeviceHealth = field(default_factory=DeviceHealth)
    recorder: DeviceHealth = field(default_factory=DeviceHealth)
    calibration_valid: bool = False  # machine-level calibration (M1 to M4)
    camera_setup_done: bool = False  # per-stone camera setup for the loaded stone
    registration: Optional[RegistrationResult] = None
    last_message: str = ""


# ----------------------------------------------------------------------------- commands and results

_command_ids = itertools.count(1)


class Tool(str, Enum):
    CAMERA = "camera"
    FIBER = "fiber"


@dataclass(frozen=True)
class Command:
    """Base for typed commands posted to a service. Each carries an id.

    `realtime` commands bypass the service queue and take effect immediately.
    """

    realtime: ClassVar[bool] = False
    id: int = field(default_factory=lambda: next(_command_ids), kw_only=True)


# MotionService commands (design section 7.1)
@dataclass(frozen=True)
class Connect(Command):
    port: str


@dataclass(frozen=True)
class Disconnect(Command):
    pass


@dataclass(frozen=True)
class Home(Command):
    pass


@dataclass(frozen=True)
class Jog(Command):
    dx: float
    dy: float
    dz: float
    feed: float


@dataclass(frozen=True)
class JogCancel(Command):
    realtime: ClassVar[bool] = True


@dataclass(frozen=True)
class MoveMachine(Command):
    x: float
    y: float
    z: float
    feed: float


@dataclass(frozen=True)
class Lift(Command):
    dz: float


@dataclass(frozen=True)
class Unlock(Command):
    pass


@dataclass(frozen=True)
class Hold(Command):
    realtime: ClassVar[bool] = True


@dataclass(frozen=True)
class Resume(Command):
    realtime: ClassVar[bool] = True


@dataclass(frozen=True)
class SoftReset(Command):
    realtime: ClassVar[bool] = True


# Other services
@dataclass(frozen=True)
class Tare(Command):
    pass


@dataclass(frozen=True)
class CaptureStationaryFrame(Command):
    pass


@dataclass(frozen=True)
class CommandDone:
    command_id: int
    ok: bool
    reason: str = ""


@dataclass(frozen=True)
class Fault:
    code: str
    text: str
    t_monotonic: float = 0.0
