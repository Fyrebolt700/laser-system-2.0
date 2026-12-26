"""Turns an AppSnapshot into the status-strip indicators (green, amber or red with a reason).

Pure functions, no Qt, so the rules are testable. A red indicator means every action that
depends on it is disabled (enforced by the safety gate in phase 7).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from laser_dashboard.core.models import AppSnapshot, MachineState, PositionConfidence


class Level(str, Enum):
    OK = "ok"
    WARN = "warn"
    BAD = "bad"


@dataclass(frozen=True)
class Indicator:
    key: str
    label: str
    value: str
    level: Level
    reason: str


_CNC_LEVEL = {
    MachineState.IDLE: Level.OK,
    MachineState.RUN: Level.OK,
    MachineState.HOME: Level.OK,
    MachineState.JOG: Level.OK,
    MachineState.HOLD: Level.WARN,
    MachineState.CHECK: Level.WARN,
    MachineState.SLEEP: Level.WARN,
    MachineState.ALARM: Level.BAD,
    MachineState.DOOR: Level.BAD,
    MachineState.DISCONNECTED: Level.BAD,
}


def build_indicators(snapshot: AppSnapshot, now: float, stale_after_s: float) -> list[Indicator]:
    """`now` is time.monotonic(); `stale_after_s` is the sensor freshness limit."""
    out: list[Indicator] = []

    st = snapshot.status
    out.append(Indicator("cnc", "CNC", st.state.value, _CNC_LEVEL[st.state], f"GRBL state: {st.state.value}"))

    pos = st.machine_pos
    if pos is None:
        out.append(Indicator("xyz", "X Y Z", "-  -  -", Level.BAD, "No position reported by GRBL"))
    else:
        out.append(
            Indicator("xyz", "X Y Z", f"{pos.x:.3f}  {pos.y:.3f}  {pos.z:.3f}", Level.OK, "Machine position from GRBL status")
        )

    conf = st.confidence
    conf_level = {PositionConfidence.KNOWN: Level.OK, PositionConfidence.UNCERTAIN: Level.WARN}.get(conf, Level.BAD)
    conf_reason = {
        PositionConfidence.KNOWN: "Homed and reported by the controller",
        PositionConfidence.UNCERTAIN: "Position may be wrong (alarm, reset, timeout or reconnect). Home or check it",
        PositionConfidence.LOST: "Position unknown. Connect and home the CNC",
    }[conf]
    out.append(Indicator("position", "Position", conf.value, conf_level, conf_reason))

    s = snapshot.sensor
    if s is None or s.grams is None:
        out.append(Indicator("sensor", "Sensor", "no data", Level.BAD, "No load-cell reading yet"))
    else:
        age = max(0.0, now - s.t_monotonic)
        if age > stale_after_s:
            out.append(Indicator("sensor", "Sensor", f"{s.grams:.2f} g", Level.BAD, f"Stale: last sample {age:.1f} s ago"))
        else:
            out.append(Indicator("sensor", "Sensor", f"{s.grams:.2f} g", Level.OK, f"Fresh: last sample {age:.1f} s ago"))

    m = snapshot.microscope
    out.append(
        Indicator("microscope", "Microscope", "streaming" if m.connected else "off", Level.OK if m.connected else Level.BAD,
                  m.detail or ("Microscope camera streaming" if m.connected else "Microscope camera not connected"))
    )

    r = snapshot.recorder
    out.append(
        Indicator("recorder", "Recorder", "recording" if r.connected else "off", Level.OK if r.connected else Level.WARN,
                  r.detail or ("Secondary camera recording" if r.connected else "Not recording. Backup record only, does not block treatment"))
    )

    if not snapshot.calibration_valid:
        out.append(Indicator("calibration", "Calibration", "invalid", Level.BAD,
                             "Machine-level calibration (M1 to M4) missing or expired"))
    elif not snapshot.camera_setup_done:
        out.append(Indicator("calibration", "Calibration", "stone setup", Level.WARN,
                             "Machine calibration valid; per-stone camera setup not done for this stone"))
    else:
        out.append(Indicator("calibration", "Calibration", "valid", Level.OK,
                             "Machine calibration valid and per-stone camera setup done"))

    reg = snapshot.registration
    if reg is None:
        out.append(Indicator("registration", "Registration", "none", Level.BAD, "Plan not registered to the stone"))
    elif not reg.reliable:
        out.append(Indicator("registration", "Registration", "unreliable", Level.BAD, f"Method {reg.method}, grade {reg.grade}: not reliable"
                             + (", used by operator override" if reg.overridden else "")))
    else:
        res = f"residual {reg.residual_mm:.3f} mm" if reg.residual_mm is not None else "no residual (verify)"
        out.append(Indicator("registration", "Registration", f"{reg.method} {reg.grade}", Level.OK, f"Reliable, {res}"))
    return out
