"""Treatment run (design 6.5): move the fiber to each planned pulse, touch, wait for the operator.

Per pulse: lift to the travel height, travel (one queued GRBL sequence), then one continuous descent that
watches every load sample and stops at the touch, and a small rise that leaves the fiber touching but not bent.

The dashboard is not connected to the laser. For each pulse the CNC puts the fiber on the
target and touches the stone; the operator fires with the external foot pedal and presses
Next. Previous goes back to any pulse (done ones included); Skip, Go to #, camera view.

Safety gate before every move: CNC position known, registration reliable, per-stone
camera setup done, sensor fresh (when touching), drift not blocking, first-crater check done
when required. All of these except the CNC position can be overridden by the operator: `block` says
what stops the next move, Station asks, and the key goes into `overrides`. Every visit and outcome goes to
pulse_log.csv; the run state is saved after every change, so a session can be resumed.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import numpy as np

from laser_dashboard.application.camera_setup import SetupError, capture, goto_xy
from laser_dashboard.application.probe import approach, probe
from laser_dashboard.application.records import PulseLog, write_json_atomic
from laser_dashboard.application.registration_flow import pulse_live_pixels
from laser_dashboard.application.routines import CancelToken
from laser_dashboard.core import calibration as calib
from laser_dashboard.core import frames
from laser_dashboard.core.models import CameraSetting, ProbeResult, PulseState, RegistrationResult
from laser_dashboard.core.run import Outcome, PulseRun

Progress = Callable[[str], None]


class TreatBlocked(RuntimeError):
    pass


@dataclass
class Visit:
    pulse_id: int
    target: tuple[float, float]
    parallax_mm: float
    z_pred: float
    probe: Optional[ProbeResult]
    state: PulseState
    message: str = ""


@dataclass(frozen=True)
class Block:
    """Something that stops the operator. With a key the operator may override it; without one it is final."""

    reason: str
    key: str = ""  # contains the measured value, so a new measurement asks again
    effect: str = ""  # what happens when it is overridden


def plan_key(plan) -> str:
    """Identifies the planned spots: a record of done pulses only fits the plan it was made with."""
    return hashlib.sha1(repr([(p.pulse_id, round(p.x_mm, 4), round(p.y_mm, 4)) for p in plan.pulses]).encode()).hexdigest()[:16]


class TreatController:
    overrides: set[str] = frozenset()  # keys of the blocks the operator chose to continue past (shared with Station)
    ink_lift_mm: Optional[float] = None  # ink mode: lift this far above the stone between pulses; None = off
    relief_mm = 0.0  # how far the stone rose above its surface point in touches of an earlier registration
    crater_base = 0  # pulses done before the current registration (their craters do not check it)

    def __init__(self, hw, settings, session_path: Path, plan, result: RegistrationResult, cs: CameraSetting,
                 reference_image=None, resume_state: Optional[dict] = None):
        self.hw, self.settings, self.plan, self.result, self.cs = hw, settings, plan, result, cs
        self.session_path = Path(session_path)
        self.reference_image = reference_image  # registration capture (drift reference)
        self.run = PulseRun.from_dict(resume_state, plan.pulse_ids) if resume_state else PulseRun.create(plan.pulse_ids)
        self.log = PulseLog(self.session_path / "pulse_log.csv")
        self.live_px = pulse_live_pixels(plan, result)
        self.touched: dict[int, tuple[float, float, float]] = {}  # pulse -> fiber x, y, Z where the touch was felt
        self.state: dict[int, PulseState] = {i: PulseState.PENDING for i in plan.pulse_ids}
        for i, r in self.run.records.items():
            if r.outcome is Outcome.DONE:
                self.state[i] = PulseState.DONE
            elif r.outcome is Outcome.SKIPPED:
                self.state[i] = PulseState.SKIPPED
        self.drift_xy = (0.0, 0.0)
        self.last_drift_mm: Optional[float] = None
        self.drift_blocked = False
        self.done_since_drift = 0
        self.crater_check_needed = plan.mode == "bego" or settings.treat.first_crater_check_stones
        self.crater_error: Optional[float] = None
        self.crater_blocked = False
        self.crater_corrected: Optional[tuple[int, float]] = None  # (pulse, mm) of the last Correct from crater
        self.crater_measured: set[int] = set()  # pulses whose crater was already looked at
        self.fired: dict[int, tuple[float, float]] = {}  # pulse -> fiber XY when it was fired (this registration)
        self.last_visit: Optional[Visit] = None
        if resume_state:
            extra = resume_state.get("extra", {})
            self.relief_mm = float(extra.get("relief_mm", 0.0))
            if extra.get("registration") == self._registration_key():
                self.touched = {int(k): tuple(v) for k, v in extra.get("touched", {}).items()}
                self.crater_error = extra.get("crater_error")
                self.drift_xy = tuple(extra.get("drift_xy", (0.0, 0.0)))
            else:  # the stone lies differently now: only which pulses are done still counts
                self.crater_base = self.run.counts()["done"]

    # ------------------------------------------------------------------ state persistence
    def _registration_key(self) -> list:
        """Changes when the stone was registered again (positions of the old one no longer hold then)."""
        r = self.result
        return [float(v) for line in r.matrix for v in line] + [float(v) for v in r.capture_pose.as_tuple()] + [self.cs.z_surface]

    def _relief(self) -> float:
        """How far the stone rises above the point where its surface was found, as far as touches showed it."""
        return max([self.relief_mm] + [v[2] - self.cs.z_surface for v in self.touched.values()])

    def save_state(self) -> None:
        data = self.run.to_dict()
        data["stone_id"] = self.plan.stone_id
        data["plan"] = plan_key(self.plan)
        data["extra"] = {"touched": {str(k): list(v) for k, v in self.touched.items()},
                         "crater_error": self.crater_error, "drift_xy": list(self.drift_xy),
                         "relief_mm": self._relief(), "registration": self._registration_key()}
        write_json_atomic(self.session_path / "run_state.json", data)  # the run that was used last
        write_json_atomic(self.stone_state_path(self.session_path, self.plan.stone_id), data)  # one per stone, kept

    @staticmethod
    def stone_state_path(session_folder: Path, stone_id: str) -> Path:
        return Path(session_folder) / f"run_state_{stone_id}.json"

    @classmethod
    def load_state(cls, session_folder: Path, stone_id: Optional[str] = None) -> Optional[dict]:
        """The saved run of this stone in a session folder (older sessions kept only the last run)."""
        paths = [Path(session_folder) / "run_state.json"]
        if stone_id is not None:
            paths.insert(0, cls.stone_state_path(session_folder, stone_id))
        for p in paths:
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(data, dict) and (stone_id is None or data.get("stone_id") == stone_id):
                return data
        return None

    def close(self) -> None:
        self.save_state()
        self.log.close()

    # ------------------------------------------------------------------ gate
    def crater_key(self) -> str:
        return f"crater:{self.crater_error or 0:.4f}"

    def drift_key(self) -> str:
        return f"drift:{self.last_drift_mm or 0:.4f}"

    def gate(self, need_touch: bool) -> tuple[bool, str]:
        b = self.block(need_touch)
        return b is None, b.reason if b else ""

    def sensor_ready(self) -> bool:
        return bool(self.hw.sensor.connected and self.hw.sensor.fresh())

    def block(self, need_touch: bool) -> Optional[Block]:
        """The first thing that stops a move to a pulse and that the operator has not overridden, or None."""
        ok, why = self.hw.motion.ready_for_motion()
        if not ok:
            return Block(why)  # never overridable: without a known position no move can be trusted
        if not self.result.fiber_targets:
            return Block("Registration is not reliable: register again")  # there is nowhere to go
        return next((b for b in self._checks(need_touch) if b.key not in self.overrides), None)

    def _checks(self, need_touch: bool):
        made_with = self.result.fiber_offset_version
        if not made_with:
            yield Block("Fiber offset not measured on this machine (Calibration > Fiber offset), then register again",
                        "treat_offset_unmeasured", "The default offset is used: the fiber can land millimetres from the target.")
        problem = getattr(self.hw, "offset_problem", lambda: None)()
        if problem:
            yield Block(problem, f"offset_unsaved:{problem}", "The saved offset is used, not the marks you just measured.")
        saved = getattr(self.hw, "offset_version", made_with)
        if made_with != saved:
            yield Block(f"The fiber offset changed since this registration ({made_with} -> {saved}): do the camera setup "
                        "and registration again", f"offset_changed:{made_with}:{saved}",
                        "The targets made with the old offset are used.")
        if need_touch and not self.sensor_ready():
            yield Block("Load cell not connected or stale: touch is not possible", "no_sensor",
                        f"The fiber goes over the pulse and stops about {self.settings.motion.clearance_mm:g} mm above the "
                        "stone. It is not lowered: lower it yourself with the jog buttons.")
        if self.drift_blocked:
            yield Block(f"Stone moved {self.last_drift_mm:.3f} mm since registration: re-register", self.drift_key(),
                        "The targets are not corrected, so the fiber will be off by about that much.")
        if self.crater_blocked:
            yield Block(f"First crater is {self.crater_error:.3f} mm from its target: press Correct from crater",
                        self.crater_key(), "The targets are not corrected, so the next pulses will probably be off by "
                        "about the same distance.")
        if self.crater_check_needed and self.crater_error is None and self.crater_corrected is None and self.run.counts()["done"] > self.crater_base:
            yield Block("Check the first crater before continuing (Correct from crater)",
                        "crater_unchecked", "Treatment continues without checking where the first crater landed.")

    def registration_replaced(self, result: RegistrationResult, cs: CameraSetting, reference_image=None) -> None:
        """A new registration: what was measured against the old one no longer counts. Which pulses are done stays."""
        self.relief_mm = self._relief()  # keep travelling high enough
        self.touched.clear()  # machine positions on the stone as it lay before
        self.result, self.cs, self.reference_image = result, cs, reference_image
        self.live_px = pulse_live_pixels(self.plan, result)
        self.last_visit = None
        for i, r in self.run.records.items():
            if r.outcome is Outcome.PENDING:
                self.state[i] = PulseState.PENDING  # the fiber is no longer on it: Next goes there first
        self.drift_blocked, self.drift_xy, self.last_drift_mm = False, (0.0, 0.0), None
        self.crater_blocked, self.crater_error, self.crater_corrected = False, None, None
        self.fired.clear()  # the stone may have moved: craters fired before no longer lie where the fiber was
        self.crater_measured.clear()
        self.crater_base = self.run.counts()["done"]
        self.save_state()

    # ------------------------------------------------------------------ geometry
    def predicted_surface(self, xy: tuple[float, float]) -> float:
        pts = np.array(list(self.touched.values()), float)
        if len(pts) >= 3:
            A = np.column_stack([pts[:, 0], pts[:, 1], np.ones(len(pts))])
            if np.linalg.matrix_rank(A) == 3:
                coef, *_ = np.linalg.lstsq(A, pts[:, 2], rcond=None)
                return float(coef[0] * xy[0] + coef[1] * xy[1] + coef[2])
        if len(pts):
            d = np.hypot(pts[:, 0] - xy[0], pts[:, 1] - xy[1])
            return float(pts[int(np.argmin(d)), 2])
        return self.cs.z_surface

    def travel_z(self) -> float:
        return self.cs.z_surface + self._relief() + self.settings.motion.clearance_mm

    def pulse_travel_z(self) -> float:
        """Travel height between two pulses: higher in ink mode, but never into the Z limit."""
        z = self.travel_z()
        if self.ink_lift_mm is None:
            return z
        z_ink = z - self.settings.motion.clearance_mm + self.ink_lift_mm
        if z < 0:  # GRBL machine space is negative from the home switch
            z_ink = min(z_ink, -0.1)
        return max(z, z_ink)

    def _ink_note(self) -> str:
        if self.ink_lift_mm is None:
            return ""
        got = self.pulse_travel_z() - self.travel_z() + self.settings.motion.clearance_mm
        return f" (ink lift was only {got:.1f} mm: top of the Z axis)" if got < self.ink_lift_mm - 0.05 else ""

    def fiber_target(self, pulse_id: int) -> tuple[tuple[float, float], float, float]:
        """(fiber XY, parallax correction mm, predicted surface Z) for a pulse."""
        base = self.result.fiber_targets[pulse_id]
        z_pred = self.predicted_surface(base)
        par = 0.0
        if self.result.capture_height_mm is not None and not self.result.method.startswith("disc-edge") and pulse_id in self.live_px:
            h_cap = self.result.capture_height_mm
            h_local = self.result.capture_pose.z - z_pred
            cam, par = frames.parallax_corrected(self.cs, self.result.capture_pose.xy(), h_cap, h_local, self.live_px[pulse_id])
            if par >= self.settings.camera_setup.parallax_threshold_mm:
                base = frames.fiber_target_xy(self.cs.offset, cam)
            else:
                par = 0.0
        x, y = base[0] + self.drift_xy[0], base[1] + self.drift_xy[1]
        return (x, y), par, z_pred

    def camera_target(self, pulse_id: int) -> tuple[float, float]:
        (fx, fy), _, _ = self.fiber_target(pulse_id)
        return fx - self.cs.offset[0], fy - self.cs.offset[1]

    # ------------------------------------------------------------------ routines (worker thread)
    def _move_over(self, pulse_id: int, x: float, y: float, z_start: float, token: CancelToken,
                   progress: Progress) -> Optional[float]:
        """Auto touch off: travel to (x, y) at the safe height, then lower to z_start watching the load.

        The predicted surface can be wrong (curved stone, few touches so far), so the fiber is never lowered
        blind: a surface higher than predicted is felt on the way down and the fiber stops just above it.
        Returns the load with the fiber clear of the stone (None without a load cell: auto touch off only).
        """
        m, sensor = self.hw.motion, self.hw.sensor
        self._travel(pulse_id, x, y, self.pulse_travel_z(), self.travel_z())
        token.check()
        if not sensor.connected or not sensor.fresh():  # the gate allows this only with auto touch off
            r = m.move_to(z=z_start, feed=m.s.z_feed)
            if not r.ok:
                self.state[pulse_id] = PulseState.FAULT
                raise TreatBlocked(f"Move failed: {r.reason}")
            return None
        ap = approach(m, sensor, self.settings.touch, z_start, token, progress)
        if not ap.ok:
            self.state[pulse_id] = PulseState.FAULT
            raise TreatBlocked(f"Pulse {pulse_id}: lowering stopped: {ap.message}")
        if ap.message:
            progress(f"Pulse {pulse_id}: {ap.message}")
        return ap.free_load_g

    def _travel(self, pulse_id: int, x: float, y: float, z: float, z_end: Optional[float] = None) -> None:
        """Lift to z, travel. With a lower z_end (ink mode) come back down to it, still clear of the stone."""
        lower = z_end if z_end is not None and z_end < z - 1e-6 else None
        r = self.hw.motion.travel_to(x, y, z, lower)
        if not r.ok:
            self.state[pulse_id] = PulseState.FAULT
            raise TreatBlocked(f"Move failed: {r.reason}")

    def _touch(self, z_start: float, token: CancelToken, progress: Progress) -> ProbeResult:
        """One continuous, watched descent from where the fiber is (clear of the stone) until it touches; it
        stops there, in contact. Faster down to z_start (predicted surface + start_above_mm), then the touch
        feed, and on for up to touch.max_travel_mm below z_start."""
        t, m = self.settings.touch, self.hw.motion
        p = m.fresh_pose() or m.pose()
        z_from = p.z if p is not None else z_start
        return probe(m, self.hw.sensor, t, token, progress,
                     max_travel_mm=max(0.0, z_from - z_start) + t.max_travel_mm, fast_until_z=z_start)

    def go_to_pulse(self, pulse_id: int, token: CancelToken, progress: Progress) -> Visit:
        auto = self.settings.treat.auto_touch
        ok, why = self.gate(need_touch=auto)
        if not ok:
            raise TreatBlocked(why)
        m = self.hw.motion
        (x, y), par, z_pred = self.fiber_target(pulse_id)
        z_start = z_pred + self.settings.touch.start_above_mm
        self.state[pulse_id] = PulseState.MOVING
        progress(f"Pulse {pulse_id}: moving to {x:.3f}, {y:.3f}")
        res: Optional[ProbeResult] = None
        if auto and not self.sensor_ready():  # the gate allows this only when the operator overrode it
            self._travel(pulse_id, x, y, self.pulse_travel_z(), self.travel_z())
            msg = (f"Pulse {pulse_id}: fiber is over the target, NOT touching (no load cell). Lower it with the jog "
                   "buttons, fire, then press Next")
        elif auto:
            self._travel(pulse_id, x, y, self.pulse_travel_z(), self.travel_z())
            token.check()
            self.state[pulse_id] = PulseState.TOUCHING
            res = self._touch(z_start, token, progress)
            if not res.touched:
                self.state[pulse_id] = PulseState.FAULT
                visit = Visit(pulse_id, (x, y), par, z_pred, res, PulseState.FAULT, res.message)
                self._log_visit(visit, "touch_failed")
                self.last_visit = visit
                raise TreatBlocked(f"Touch failed at pulse {pulse_id}: {res.message}")
            z_felt = res.z_touch
            # parallax re-check with the measured surface
            if self.result.capture_height_mm is not None and not self.result.method.startswith("disc-edge"):
                h_meas = self.result.capture_pose.z - z_felt
                h_pred = self.result.capture_pose.z - z_pred
                _, extra = frames.parallax_corrected(self.cs, self.result.capture_pose.xy(), h_pred, h_meas, self.live_px[pulse_id])
                if extra >= self.settings.camera_setup.parallax_threshold_mm:
                    progress(f"Surface {z_felt - z_pred:+.3f} mm from prediction: correcting {extra:.3f} mm and touching again")
                    self.touched[pulse_id] = (x, y, z_felt)
                    (x, y), par, z_pred = self.fiber_target(pulse_id)
                    # a small shift: lift just clear of this spot, not to the travel height
                    z_up = z_felt + self.settings.touch.start_above_mm
                    r = m.move_to(z=z_up, feed=m.s.z_feed)
                    if not r.ok:
                        self.state[pulse_id] = PulseState.FAULT
                        raise TreatBlocked(f"Lift failed: {r.reason}")
                    self._travel(pulse_id, x, y, z_up)
                    res = self._touch(z_up, token, progress)
                    if not res.touched:
                        self.state[pulse_id] = PulseState.FAULT
                        raise TreatBlocked(f"Touch failed at pulse {pulse_id}: {res.message}")
                    z_felt = res.z_touch
            self.touched[pulse_id] = (x, y, z_felt)
            msg = f"Pulse {pulse_id}: fiber touching. Fire with the foot pedal, then press Next"
        else:
            self._move_over(pulse_id, x, y, z_start, token, progress)
            msg = f"Pulse {pulse_id}: at {self.settings.touch.start_above_mm:.2f} mm above the predicted surface (auto touch off)"
        msg += self._ink_note()
        self.state[pulse_id] = PulseState.READY
        visit = Visit(pulse_id, (x, y), par, z_pred, res, PulseState.READY, msg)
        self.last_visit = visit
        self._log_visit(visit, "ready")
        self.save_state()
        return visit

    # ---- the crater against the fiber position it was fired from
    def _stood_at(self, pulse_id: int) -> Optional[tuple[float, float]]:
        """Fiber XY of the last visit to this pulse, or None when that is not where it was fired: the operator
        jogged the fiber sideways after the touch. (Camera mode is a whole offset away: that is no jog.)"""
        v = self.last_visit
        if v is None or v.pulse_id != pulse_id or v.state is not PulseState.READY:
            return None
        p = self.hw.motion.pose()
        if p is not None and 0.01 < np.hypot(p.x - v.target[0], p.y - v.target[1]) < 0.5 * np.hypot(*self.cs.offset):
            return None
        return v.target

    def crater_pulse(self) -> Optional[int]:
        """The pulse whose crater to look at: the last one marked done; the current one when that was looked at
        already or nothing is done yet (the operator has just fired it and not pressed Next)."""
        cur = self.run.current
        done = [i for i in self.run.pulse_ids if i in self.fired and self.run.records[i].outcome is Outcome.DONE]
        before = [i for i in done if cur is None or i <= cur]
        last = before[-1] if before else (done[-1] if done else None)
        if cur is not None and cur not in self.fired and (last is None or last in self.crater_measured) \
                and self._stood_at(cur) is not None:
            return cur
        return last

    def fired_at(self, pulse_id: int) -> Optional[tuple[float, float]]:
        return self.fired.get(pulse_id) or self._stood_at(pulse_id)

    def view_crater(self, pulse_id: int, token: CancelToken, progress: Progress):
        """Camera over the point where the offset in use says this pulse's crater is."""
        at = self.fired_at(pulse_id)
        if at is None:
            raise TreatBlocked(f"Not known where the fiber stood when pulse {pulse_id} was fired")
        return self.view_pulse(pulse_id, token, progress, at)

    def measured_offset(self, pulse_id: int, view, clicked_px: tuple[float, float]) -> tuple[float, float]:
        """The fiber offset this crater shows: fiber position when it was fired - camera position over the crater.

        Both are machine positions of the same spot, so the registration does not matter, and neither do
        corrections made since the shot: measuring the same crater twice gives the same answer."""
        at = self.fired_at(pulse_id)
        if at is None:
            raise TreatBlocked(f"Not known where the fiber stood when pulse {pulse_id} was fired")
        h = view.height_mm if view.height_mm is not None else self.cs.h_ref
        over = frames.camera_target(self.cs, view.pose.xy(), h, clicked_px)
        return at[0] - float(over[0]), at[1] - float(over[1])

    def view_pulse(self, pulse_id: int, token: CancelToken, progress: Progress, fired_at: Optional[tuple[float, float]] = None):
        """Camera over the pulse (fiber lifted), for checking a target or (with `fired_at`) its crater."""
        ok, why = self.hw.motion.ready_for_motion()
        if not ok:
            raise TreatBlocked(why)
        m = self.hw.motion
        cx, cy = self.camera_target(pulse_id) if fired_at is None else (
            fired_at[0] - self.cs.offset[0], fired_at[1] - self.cs.offset[1])
        z_view = self.predicted_surface(self.result.fiber_targets[pulse_id]) + self.cs.h_ref
        r = m.lift_to(self.travel_z())
        if not r.ok:
            raise TreatBlocked(f"Lift failed: {r.reason}")
        progress(f"Camera to pulse {pulse_id}")
        goto_xy(m, cx, cy)
        r = m.move_to(z=z_view, feed=m.s.z_feed)
        if not r.ok:
            raise TreatBlocked(f"Move failed: {r.reason}")
        try:
            return capture(self.hw.camera, m, z_view - self.predicted_surface(self.result.fiber_targets[pulse_id]))
        except SetupError as exc:
            raise TreatBlocked(str(exc)) from exc

    def check_drift(self, token: CancelToken, progress: Progress) -> calib.DriftResult:
        if self.reference_image is None:
            raise TreatBlocked("No registration frame to compare against")
        m = self.hw.motion
        p = self.result.capture_pose
        r = m.lift_to(self.travel_z())
        if not r.ok:
            raise TreatBlocked(f"Lift failed: {r.reason}")
        progress("Drift check: camera back to the registration position")
        goto_xy(m, p.x, p.y)
        r = m.move_to(z=p.z, feed=m.s.z_feed)
        if not r.ok:
            raise TreatBlocked(f"Move failed: {r.reason}")
        try:
            sf = capture(self.hw.camera, m)
        except SetupError as exc:
            raise TreatBlocked(str(exc)) from exc
        A = frames.a_matrix(self.cs, self.result.capture_height_mm or self.cs.h_ref)
        d = calib.measure_drift(self.reference_image, sf.frame.image, A)
        rs = self.settings.registration
        self.done_since_drift = 0
        if d.peak < rs.drift_min_peak:
            self.last_drift_mm = None
            raise TreatBlocked(f"Drift check inconclusive (match peak {d.peak:.2f}): check the view or re-register")
        # judged against the correction already applied (the reference is always the registration frame)
        residual = float(np.hypot(d.machine_dx - self.drift_xy[0], d.machine_dy - self.drift_xy[1]))
        d = calib.DriftResult(d.dx_px, d.dy_px, d.peak, residual, d.machine_dx, d.machine_dy)
        self.last_drift_mm = residual
        self.drift_blocked = residual > rs.drift_block_mm
        self.log.append(stone_id=self.plan.stone_id, pulse_id="", event="drift_check", drift_mm=d.shift_mm,
                        note=f"machine {d.machine_dx:+.4f},{d.machine_dy:+.4f} peak {d.peak:.2f}")
        return d

    def apply_drift(self, d: calib.DriftResult) -> None:
        """Shift every target by the measured stone movement (operator's choice for a small drift)."""
        self.drift_xy = (d.machine_dx, d.machine_dy)  # total movement since registration
        self.drift_blocked = False
        self.log.append(stone_id=self.plan.stone_id, event="drift_applied", note=f"{self.drift_xy[0]:+.4f},{self.drift_xy[1]:+.4f}")
        self.save_state()

    def record_crater(self, pulse_id: int, view, clicked_px: tuple[float, float]) -> tuple[float, tuple[float, float]]:
        """(how far the crater is from where the fiber should have hit, the fiber offset it shows)."""
        o = self.measured_offset(pulse_id, view, clicked_px)
        err = float(np.hypot(o[0] - self.cs.offset[0], o[1] - self.cs.offset[1]))
        self.crater_error, self.crater_corrected = err, None
        self.crater_measured.add(pulse_id)
        self.crater_blocked = err > self.settings.treat.first_crater_block_mm
        self.log.append(stone_id=self.plan.stone_id, pulse_id=pulse_id, event="crater_check",
                        note=f"crater {err:.3f} mm from target", drift_mm=None)
        self.save_state()
        return err, o

    # ------------------------------------------------------------------ bookkeeping (UI thread)
    def _log_visit(self, v: Visit, event: str) -> None:
        p = self.plan.pulse(v.pulse_id)
        pose = self.hw.motion.pose()
        rec = self.run.records[v.pulse_id]
        pr = v.probe
        self.log.append(
            stone_id=self.plan.stone_id, pulse_id=v.pulse_id, event=event, outcome=rec.outcome.value, visit=rec.visits,
            fired_again=rec.fired_again, target_x=v.target[0], target_y=v.target[1],
            machine_x=pose.x if pose else None, machine_y=pose.y if pose else None, machine_z=pose.z if pose else None,
            z_touch=pr.z_touch if pr else None, z_final=pr.z_final if pr else None,
            baseline_g=pr.baseline_g if pr else None, touch_load_g=pr.touch_load_g if pr else None,
            backoff_load_g=pr.backoff_load_g if pr else None, parallax_mm=v.parallax_mm, drift_mm=self.last_drift_mm,
            energy_j=p.energy_j, laser_type=p.laser_type, tfl_duration=p.tfl_duration,
            recorder_frame=getattr(self.hw.recorder, "frame_index", None), registration_method=self.result.method,
            note=v.message)

    def mark_done_and_next(self, fired_again: bool = False, note: str = "") -> Optional[int]:
        cur = self.run.current
        if cur is None:
            return None
        was_done = self.run.records[cur].outcome is Outcome.DONE
        if note:
            self.run.records[cur].note = note
        if not was_done or fired_again:
            at = self._stood_at(cur)
            self.fired.pop(cur, None)
            if at is not None:
                self.fired[cur] = at
            self.run.records[cur].ink = self.ink_lift_mm is not None
        nxt = self.run.complete_and_next(fired_again=fired_again)
        self.state[cur] = PulseState.DONE
        if not was_done or fired_again:
            self.done_since_drift += 1
        p = self.plan.pulse(cur)
        self.log.append(stone_id=self.plan.stone_id, pulse_id=cur, event="done" if not was_done else "done_again",
                        outcome="done", fired_again=self.run.records[cur].fired_again, energy_j=p.energy_j,
                        laser_type=p.laser_type, tfl_duration=p.tfl_duration,
                        recorder_frame=getattr(self.hw.recorder, "frame_index", None), note=note)
        self.save_state()
        return nxt

    def skip_and_next(self, note: str = "") -> Optional[int]:
        cur = self.run.current
        nxt = self.run.skip_and_next()
        if cur is not None:
            if self.run.records[cur].outcome is Outcome.SKIPPED:
                self.state[cur] = PulseState.SKIPPED
            self.log.append(stone_id=self.plan.stone_id, pulse_id=cur, event="skipped", outcome="skipped", note=note)
        self.save_state()
        return nxt

    def drift_due(self) -> bool:
        return self.reference_image is not None and self.done_since_drift >= self.settings.registration.drift_every_n

    def not_reached(self, pulse_id: int) -> bool:
        """The fiber has not been sent to this pending pulse in this run, so it cannot have been fired."""
        return self.state[pulse_id] in (PulseState.PENDING, PulseState.MOVING) and self.run.records[pulse_id].outcome is Outcome.PENDING

    def settings_changed(self, a: Optional[int], b: Optional[int]) -> bool:
        if a is None or b is None:
            return False
        return self.plan.pulse(a).laser_settings() != self.plan.pulse(b).laser_settings()
