"""Treatment run (design 6.5): move the fiber to each planned pulse, touch, wait for the operator.

The dashboard is not connected to the laser. For each pulse the CNC puts the fiber on the
target and touches the stone; the operator fires with the external foot pedal and presses
Next. Previous goes back to any pulse (done ones included); Skip, Go to #, camera view.

Safety gate before every move: CNC position known, registration reliable, per-stone
camera setup done, sensor fresh (when touching), drift not blocking, first-crater check done
when required. Every visit and outcome goes to pulse_log.csv; the run state is saved after
every change, so a session can be resumed.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import numpy as np

from laser_dashboard.application.camera_setup import SetupError, capture, goto_xy
from laser_dashboard.application.probe import approach, probe
from laser_dashboard.application.records import PulseLog, write_json_atomic
from laser_dashboard.application.registration_flow import crater_error_mm, pulse_live_pixels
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


class TreatController:
    def __init__(self, hw, settings, session_path: Path, plan, result: RegistrationResult, cs: CameraSetting,
                 reference_image=None, resume_state: Optional[dict] = None):
        self.hw, self.settings, self.plan, self.result, self.cs = hw, settings, plan, result, cs
        self.session_path = Path(session_path)
        self.reference_image = reference_image  # registration capture (drift reference)
        self.run = PulseRun.from_dict(resume_state, plan.pulse_ids) if resume_state else PulseRun.create(plan.pulse_ids)
        self.log = PulseLog(self.session_path / "pulse_log.csv")
        self.live_px = pulse_live_pixels(plan, result)
        self.touched: dict[int, tuple[float, float, float]] = {}  # pulse -> fiber x, y, z_final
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
        self.last_visit: Optional[Visit] = None
        if resume_state:
            extra = resume_state.get("extra", {})
            self.touched = {int(k): tuple(v) for k, v in extra.get("touched", {}).items()}
            self.crater_error = extra.get("crater_error")
            self.drift_xy = tuple(extra.get("drift_xy", (0.0, 0.0)))

    # ------------------------------------------------------------------ state persistence
    def save_state(self) -> None:
        data = self.run.to_dict()
        data["stone_id"] = self.plan.stone_id
        data["extra"] = {"touched": {str(k): list(v) for k, v in self.touched.items()},
                         "crater_error": self.crater_error, "drift_xy": list(self.drift_xy)}
        write_json_atomic(self.session_path / "run_state.json", data)

    @staticmethod
    def load_state(session_folder: Path) -> Optional[dict]:
        p = Path(session_folder) / "run_state.json"
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def close(self) -> None:
        self.save_state()
        self.log.close()

    # ------------------------------------------------------------------ gate
    def gate(self, need_touch: bool) -> tuple[bool, str]:
        m = self.hw.motion
        ok, why = m.ready_for_motion()
        if not ok:
            return False, why
        if not self.result.reliable or not self.result.fiber_targets:
            return False, "Registration is not reliable: register again"
        if not self.result.fiber_offset_version:
            return False, "Fiber offset not measured on this machine (Calibration > Fiber offset), then register again"
        problem = getattr(self.hw, "offset_problem", lambda: None)()
        if problem:
            return False, problem
        saved = getattr(self.hw, "offset_version", self.result.fiber_offset_version)
        if self.result.fiber_offset_version != saved:
            return False, (f"The fiber offset changed since this registration ({self.result.fiber_offset_version} -> "
                           f"{saved}): do the camera setup and registration again")
        if need_touch and (not self.hw.sensor.connected or not self.hw.sensor.fresh()):
            return False, "Load cell not connected or stale: touch is not possible"
        if self.drift_blocked:
            return False, f"Stone moved {self.last_drift_mm:.3f} mm since registration: re-register"
        if self.crater_blocked:
            return False, f"First crater is {self.crater_error:.3f} mm from its target: re-register / check the offset"
        if self.crater_check_needed and self.crater_error is None and self.run.counts()["done"] >= 1:
            return False, "Check the first crater before continuing (Look at crater)"
        return True, ""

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
        top = max([self.cs.z_surface] + [v[2] for v in self.touched.values()])
        return top + self.settings.motion.clearance_mm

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
        """Travel to (x, y) at the safe height, then lower to z_start watching the load.

        The predicted surface can be wrong (curved stone, few touches so far), so the fiber is never lowered
        blind: a surface higher than predicted is felt on the way down and the fiber stops just above it.
        Returns the load with the fiber clear of the stone (None without a load cell: auto touch off only).
        """
        m, sensor = self.hw.motion, self.hw.sensor
        z_travel = self.travel_z()
        r = m.travel_to(x, y, z_travel, z_travel)
        if not r.ok:
            self.state[pulse_id] = PulseState.FAULT
            raise TreatBlocked(f"Move failed: {r.reason}")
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
        free_g = self._move_over(pulse_id, x, y, z_start, token, progress)
        res: Optional[ProbeResult] = None
        if auto:
            self.state[pulse_id] = PulseState.TOUCHING
            res = probe(m, self.hw.sensor, self.settings.touch, token, progress, free_load_g=free_g)
            if not res.touched:
                self.state[pulse_id] = PulseState.FAULT
                visit = Visit(pulse_id, (x, y), par, z_pred, res, PulseState.FAULT, res.message)
                self._log_visit(visit, "touch_failed")
                self.last_visit = visit
                raise TreatBlocked(f"Touch failed at pulse {pulse_id}: {res.message}")
            z_final = res.z_final if res.z_final is not None else res.z_touch
            # parallax re-check with the measured surface
            if self.result.capture_height_mm is not None and not self.result.method.startswith("disc-edge"):
                h_meas = self.result.capture_pose.z - z_final
                h_pred = self.result.capture_pose.z - z_pred
                _, extra = frames.parallax_corrected(self.cs, self.result.capture_pose.xy(), h_pred, h_meas, self.live_px[pulse_id])
                if extra >= self.settings.camera_setup.parallax_threshold_mm:
                    progress(f"Surface {z_final - z_pred:+.3f} mm from prediction: correcting {extra:.3f} mm and touching again")
                    self.touched[pulse_id] = (x, y, z_final)
                    (x, y), par, z_pred = self.fiber_target(pulse_id)
                    free_g = self._move_over(pulse_id, x, y, z_final + self.settings.touch.start_above_mm, token, progress)
                    res = probe(m, self.hw.sensor, self.settings.touch, token, progress, free_load_g=free_g)
                    if not res.touched:
                        self.state[pulse_id] = PulseState.FAULT
                        raise TreatBlocked(f"Touch failed at pulse {pulse_id}: {res.message}")
                    z_final = res.z_final if res.z_final is not None else res.z_touch
            self.touched[pulse_id] = (x, y, z_final)
            msg = f"Pulse {pulse_id}: fiber touching. Fire with the foot pedal, then press Next"
        else:
            msg = f"Pulse {pulse_id}: at {self.settings.touch.start_above_mm:.2f} mm above the predicted surface (auto touch off)"
        self.state[pulse_id] = PulseState.READY
        visit = Visit(pulse_id, (x, y), par, z_pred, res, PulseState.READY, msg)
        self.last_visit = visit
        self._log_visit(visit, "ready")
        self.save_state()
        return visit

    def view_pulse(self, pulse_id: int, token: CancelToken, progress: Progress):
        """Camera over the pulse (fiber lifted), for checking a target or a crater."""
        ok, why = self.hw.motion.ready_for_motion()
        if not ok:
            raise TreatBlocked(why)
        m = self.hw.motion
        cx, cy = self.camera_target(pulse_id)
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

    def record_crater(self, pulse_id: int, view_height: float, clicked_px: tuple[float, float]) -> float:
        err = crater_error_mm(self.cs, view_height, clicked_px)
        self.crater_error = err
        self.crater_blocked = err > self.settings.treat.first_crater_block_mm
        self.log.append(stone_id=self.plan.stone_id, pulse_id=pulse_id, event="crater_check",
                        note=f"crater {err:.3f} mm from target", drift_mm=None)
        self.save_state()
        return err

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

    def settings_changed(self, a: Optional[int], b: Optional[int]) -> bool:
        if a is None or b is None:
            return False
        return self.plan.pulse(a).laser_settings() != self.plan.pulse(b).laser_settings()
