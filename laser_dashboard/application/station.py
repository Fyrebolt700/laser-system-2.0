"""Station: the application layer the tabs talk to.

Owns the services (CNC, load cell, microscope, recorder, Aligner adapter), the routine
runner and the workflow state (stone plan, per-stone camera setting, fiber offset,
registration, treatment run). Service signals are connected to bound methods of this
QObject, so AppState is only ever updated on the UI thread. Every blocking call runs as
a routine on the worker thread; the UI gets the outcome through callbacks.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Callable, Optional

import numpy as np
from PySide6.QtCore import QObject, QTimer, Signal

from laser_dashboard.application import camera_setup as setup
from laser_dashboard.application import lift_test as lift
from laser_dashboard.application import registration_flow as rf
from laser_dashboard.application.calibration_store import DEFAULT_OFFSET, CalibrationStore
from laser_dashboard.application.events import EventKind
from laser_dashboard.application.records import SensorCsv, registration_to_dict, write_json_atomic, write_plan_pulses
from laser_dashboard.application.routines import RoutineOutcome, RoutineRunner
from laser_dashboard.application.treat import Block, TreatBlocked, TreatController, plan_key
from laser_dashboard.config.settings import (
    IMPLICIT_CONFIG_NAME, check_overrides, find_config_path, project_root, resolve_dir,
)
from laser_dashboard.core import calibration as calib
from laser_dashboard.core import plan as plan_mod
from laser_dashboard.core.models import (
    CameraSetting, DeviceHealth, Hold, Home, Jog, JogCancel, MachineState, Pose, PositionConfidence, RegistrationResult, Resume,
    SoftReset, StationaryFrame, Tare, Unlock,
)
from laser_dashboard.core.run import Outcome, PulseRun
from laser_dashboard.services.camera import CameraService, RecorderService, list_camera_devices
from laser_dashboard.services.motion import MotionService, list_ports
from laser_dashboard.services.registration import RegistrationService
from laser_dashboard.services.sensor import SensorService

log = logging.getLogger("laser_dashboard.station")
# Which tool a routine leaves over the work point when it succeeds (Camera mode / Fiber mode buttons).
TOOL_AFTER = {
    "Camera mode": "camera", "Fiber mode": "fiber",
    "Lift test": "fiber", "Prepare mark": "fiber", "Touch": "fiber",
    "Camera to mark": "camera", "Find surface": "camera", "Focus height": "camera", "Camera geometry": "camera", "Check scale": "camera",
    "Set up stone": "camera", "Next stone": "camera", "Take stone out": "camera", "Stone is back": "camera", "Centre on click": "camera", "Capture": "camera", "Drift check": "camera",
}
TOOL_AFTER_PREFIX = {"Go to pulse": "fiber", "Camera to pulse": "camera"}
MOVING_ROUTINES = {"Home", "Move", "Resync"}  # afterwards it is not known which tool is over the work point
OFFSET_CHANGED_MM = 0.5  # a saved offset this far from the old one invalidates the camera setup and registration
# Stone is back: the fiber stops this far above where the surface was. More after a new fiber offset: then the fiber was
# mounted again and its tip can be a few mm lower (2 mm in session 2026-12-29_1827_5e32a1). Set up stone searches 8 mm.
BACK_ABOVE_MM, BACK_ABOVE_NEW_FIBER_MM = 4.0, 6.5
Done = Optional[Callable[[RoutineOutcome], None]]


@dataclass(frozen=True)
class StoneOut:
    """A stone that was taken out of the tank for a moment (to test pulses on Bego); its run goes on afterwards."""

    stone_id: str
    camera_xy: Optional[tuple[float, float]]  # camera over the point where its surface was found
    z_surface: Optional[float]
    offset_version: str = ""


class Station(QObject):
    message = Signal(str)
    planChanged = Signal()
    setupChanged = Signal()
    registrationChanged = Signal()
    treatChanged = Signal()
    routineChanged = Signal(bool, str)  # busy, name
    progress = Signal(str)
    frameReady = Signal(object)
    sampleReceived = Signal(object)
    statusChanged = Signal(object)
    _jogFailed = Signal(str)  # from the jog sender thread
    toolChanged = Signal(object)  # "camera", "fiber" or None (not known)
    overrideRequested = Signal(object, object)  # Block, function that overrides it and tries again
    tabRequested = Signal(str)  # the next step is on this tab

    def __init__(self, ctx, sim: bool = False, parent: QObject | None = None):
        super().__init__(parent)
        self.ctx = ctx
        self.settings = s = ctx.settings
        base = project_root()
        self.paths = {k: resolve_dir(getattr(s.paths, k), base) for k in
                      ("sessions_dir", "calibration_dir", "log_dir", "reference_dir", "plan_dir", "excel_dir", "aligner_dir")}
        self.store = CalibrationStore(self.paths["calibration_dir"])
        self.motion = MotionService(s, self)
        self.sensor = SensorService(s, self.paths["calibration_dir"], self)
        self.camera = CameraService(s, self)
        self.recorder = RecorderService(s, self)
        self.registration = RegistrationService(self.paths["aligner_dir"] or base / "vendor" / "stone_aligner")
        self.runner = RoutineRunner(on_cancel=self._on_cancel, parent=self)
        self.sim = sim
        self.bench = None
        if sim:
            from laser_dashboard.sim.bench import make_bench

            self.bench = make_bench(speedup=4.0, homing_time_s=1.5)

        # workflow state
        self.entries: list[plan_mod.StoneEntry] = []
        self.excel_index: Optional[plan_mod.ExcelIndex] = None
        self.plan: Optional[plan_mod.StonePlan] = None
        self.prep: dict[str, str] = {}
        self.default_note = self._adopt_default_offset(s.camera_setup.default_offset_version)
        off = self.store.latest_offset()
        self.offset: tuple[float, float] = tuple(off["offset"]) if off else DEFAULT_OFFSET
        self.offset_version: str = off["version"] if off else ""
        self.offset_craters: int = int(off.get("crater_n", 0)) if off else 0  # craters averaged into the offset
        self.offset_undo: list[tuple] = []  # what Correct from crater replaced, newest last
        saved = self.store.lifts()
        self.lifts: dict[str, float] = {k: saved["lift_mm"].get(k, s.touch.backoff_mm) for k in plan_mod.LASER_TYPES}
        self.fiber: str = saved["in_use"] if saved["in_use"] in self.lifts else next(iter(self.lifts))  # laser whose fiber is mounted
        self.lift_test: Optional[lift.LiftTest] = None
        self._use_lift()
        self.offset_marks: list[dict] = []
        self.xy_jogged = False  # the last XY move was a jog: arrived from any side (backlash)
        self.rough_offset: Optional[tuple[float, float]] = None  # typed in (ruler), this session only
        self.pending_shot: Optional[setup.MarkShot] = None
        self.tool: Optional[str] = None  # which tool is over the work point: "camera", "fiber", None = not known
        self.surface: Optional[setup.SurfaceResult] = None
        self.geometry: Optional[setup.GeometryMeasurement] = None
        self.cs: Optional[CameraSetting] = None
        # Which stone the surface / camera setting were measured on ("" = no stone was loaded yet), and why the
        # last camera setting was thrown away (shown when Capture refuses), so the operator is not left guessing.
        self.setup_stone: Optional[str] = None
        self.setup_lost: str = ""
        # The setup that was cleared by loading another stone, kept until something is measured again: going
        # straight back to its stone (a stray double-click in the stone list) gives it back.
        self._parked_setup: Optional[tuple] = None
        self.fired_stone: Optional[str] = None  # the loaded stone, once a pulse on it was fired
        self.stone_out: Optional[StoneOut] = None  # taken out for a moment, see take_stone_out
        self._filters: dict[str, tuple] = {}  # laser setting chosen per stone, for when it is loaded again
        self.swapping = False  # Next stone was pressed: after loading the next one, its camera setup comes
        self.reg_frame: Optional[StationaryFrame] = None
        self.result: Optional[RegistrationResult] = None
        self.pending_result: Optional[RegistrationResult] = None
        self.treat: Optional[TreatController] = None
        self.overrides: set[str] = set()  # blocks the operator chose to continue past (this program run)
        self.laser_filter: Optional[tuple] = None  # PulseSpec.laser_settings() of the pulses to visit; None = all
        self.ink_mode = False
        self.ink_lift_mm = s.treat.ink_lift_mm
        self.crater_view: Optional[StationaryFrame] = None
        self.sensor_csv = SensorCsv(ctx.session.path / "sensor.csv")
        self.sensor.sample_sink = self.sensor_csv

        # signals -> UI thread
        self.motion.statusChanged.connect(self._on_status)
        self.motion.eventRaised.connect(self._on_event)
        self.sensor.sampleReceived.connect(self._on_sample)
        self.sensor.eventRaised.connect(self._on_event)
        self.camera.frameReady.connect(self._on_frame)
        self.camera.eventRaised.connect(self._on_event)
        self.camera.connectionChanged.connect(self._on_camera_conn)
        self.recorder.eventRaised.connect(self._on_event)
        self.recorder.stateChanged.connect(self._on_recorder_state)
        self.runner.started.connect(self._on_routine_started)
        self.runner.progress.connect(self._on_routine_progress)
        self.runner.finished.connect(self._on_routine_finished)
        self._jogFailed.connect(self.say)

        bus = ctx.bus
        bus.register(Hold, lambda c: self.motion.hold())
        bus.register(Resume, lambda c: self.motion.resume())
        bus.register(SoftReset, lambda c: self._soft_reset())
        bus.register(JogCancel, lambda c: self.motion.jog_cancel())
        bus.register(Jog, lambda c: self.jog(c.dx, c.dy, c.dz, c.feed))
        bus.register(Home, lambda c: self.home())
        bus.register(Unlock, lambda c: self.unlock())
        bus.register(Tare, lambda c: self.tare())

        self._health = QTimer(self)
        self._health.timeout.connect(self._refresh_health)
        self._health.start(1000)
        self._refresh_calibration()
        if self.default_note:
            self.say(self.default_note)

    def _adopt_default_offset(self, version: str) -> str:
        """Once: make the offset that proved itself on a stone the default and use it again. Only on the machine
        that measured it (its file is in the calibration folder). Returns what to tell the operator."""
        if self.store.default_offset() is not None:
            return ""
        rec, last = self.store.offset_record(version), self.store.latest_offset()
        if rec is None or not self.store.set_default_offset(version):
            return ""
        if last is not None and last["version"] != version:
            self.store.save_offset(tuple(rec["offset"]), rec.get("marks", []), rec.get("spread_mm"),
                                   note=f"default offset {version} used again (was {last['version']})")
        return f"Default fiber offset: {rec['offset'][0]:.3f}, {rec['offset'][1]:.3f} mm ({version}), now in use"

    # ------------------------------------------------------------------ plumbing
    def _log(self, kind, **data) -> None:
        """Event log entry; late signals after the session closed are dropped, never raised."""
        try:
            self.ctx.session.events.append(kind, **data)
        except ValueError:
            pass

    def say(self, text: str) -> None:
        self.ctx.state.update(last_message=text)
        self.message.emit(text)
        self._log(EventKind.NOTE, text=text)

    def _blocked(self, block: Block, retry: Callable[[], Any]) -> None:
        """Say why something was refused. When it may be overridden, the window asks the operator; on yes it is
        recorded and `retry` runs again (which passes this block, and may stop at another one)."""
        self.say(block.reason)
        if not block.key:
            return

        def override() -> None:
            self.overrides.add(block.key)
            self._log(EventKind.NOTE, event="override", key=block.key, reason=block.reason, effect=block.effect)
            t = self.treat
            if t is not None:
                t.log.append(stone_id=t.plan.stone_id, pulse_id=t.run.current, event="override", note=block.reason)
            self.say(f"Continuing by operator override: {block.reason}")
            self.treatChanged.emit()
            retry()
        self.overrideRequested.emit(block, override)

    def _allowed(self, reason: str, key: str, effect: str, retry: Callable[[], Any]) -> bool:
        """True when the operator already overrode this block; otherwise refuse and ask."""
        if key in self.overrides:
            return True
        self._blocked(Block(reason, key, effect), retry)
        return False

    def run(self, name: str, fn, on_done: Done = None) -> bool:
        if not self.runner.run(name, fn, on_done):
            self.say(f"Busy with '{self.runner.name}'. Wait or press Cancel")
            return False
        return True

    def _on_cancel(self) -> None:
        self.motion.jog_cancel()

    def cancel(self) -> None:
        if self.runner.busy:
            self.runner.cancel()
            self.say(f"Cancelling {self.runner.name}")

    def _on_routine_started(self, name: str) -> None:
        self._log(EventKind.COMMAND, type="routine", name=name)
        self.routineChanged.emit(True, name)
        self.say(f"{name}...")

    def _on_routine_progress(self, name: str, text: str) -> None:
        self.progress.emit(text)
        self.ctx.state.update(last_message=f"{name}: {text}")

    def _on_routine_finished(self, out: RoutineOutcome) -> None:
        self._log(EventKind.COMMAND_DONE, name=out.name, ok=out.ok, error=out.error)
        self.routineChanged.emit(self.runner.busy, self.runner.name)
        if out.cancelled:
            self.say(f"{out.name}: cancelled")
        elif not out.ok:
            self.say(f"{out.name} FAILED: {out.error}")
        tool = TOOL_AFTER.get(out.name) or next((t for p, t in TOOL_AFTER_PREFIX.items() if out.name.startswith(p)), None)
        if tool is not None or out.name in MOVING_ROUTINES:
            self.set_tool(tool if out.ok else None)  # a failed move may have stopped anywhere

    def set_tool(self, tool: Optional[str]) -> None:
        if tool != self.tool:
            self.tool = tool
            self.toolChanged.emit(tool)

    def _on_status(self, snap) -> None:
        conf = self.motion.confidence  # a queued report may carry a confidence that has changed since
        if snap.confidence is not conf and snap.machine_pos is not None:
            snap = replace(snap, confidence=conf)
        self.ctx.state.update(status=snap)
        self.statusChanged.emit(snap)

    def _on_sample(self, sample) -> None:
        self.ctx.state.update(sensor=sample)
        self.sampleReceived.emit(sample)

    def _on_frame(self, frame) -> None:
        self.frameReady.emit(frame)

    def _on_event(self, kind: str, data: dict) -> None:
        self._log(EventKind.FAULT if kind == "fault" else EventKind.NOTE, event=kind, **data)
        if kind in ("fault", "warning"):
            self.say(f"{'FAULT' if kind == 'fault' else 'Warning'}: {data.get('text', '')}")
        elif kind in ("position_kept", "recovered"):
            self.say(data.get("text", "Position kept"))

    def _on_camera_conn(self, up: bool) -> None:
        self.ctx.state.update(microscope=DeviceHealth(up, f"{self.camera.name}" if up else ""))

    def _on_recorder_state(self, up: bool, text: str) -> None:
        self.ctx.state.update(recorder=DeviceHealth(up, text))

    def _refresh_health(self) -> None:
        m = DeviceHealth(self.camera.connected, self.camera.name if self.camera.connected else
                         ("camera lost" if self.camera.grabber else ""))
        ok, txt = self.recorder.health()
        r = DeviceHealth(ok, txt)
        snap = self.ctx.state.snapshot
        if snap.microscope != m or snap.recorder != r:
            self.ctx.state.update(microscope=m, recorder=r)
        if self.treat is not None and self.recorder.recording and self.treat.run.current is not None:
            done = self.treat.run.counts()["done"]
            self.recorder.label = f"stone {self.plan.stone_id}  pulse {self.treat.run.current}  ({done}/{len(self.plan.pulses)} done)"

    def _refresh_calibration(self) -> None:
        valid, _ = self.store.status(self.sensor.scale_source)
        self.ctx.state.update(calibration_valid=valid, camera_setup_done=self.cs is not None)

    def calibration_notes(self) -> list[str]:
        return self.store.status(self.sensor.scale_source)[1]

    # ------------------------------------------------------------------ devices
    def ports(self) -> list[tuple[str, str]]:
        return list_ports()

    def cameras(self) -> list[tuple[int, str]]:
        return list_camera_devices()

    def _connected(self, what: str, ok: bool, msg: str) -> None:
        self.say(f"{what}: {msg}")
        if ok and what == "CNC":
            self.ctx.session.update_manifest(grbl_settings_dump={"settings": self.motion.grbl_settings,
                                                                  "build": self.motion.build_info})

    def _conn_done(self, what: str, done: Done) -> Callable[[RoutineOutcome], None]:
        def cb(o: RoutineOutcome) -> None:
            ok, msg = o.result if (o.ok and o.result) else (False, o.error)
            self._connected(what, ok, msg)
            if done:
                done(o)
        return cb

    def connect_cnc(self, port: str, done: Done = None) -> None:
        def fn(tok, prog):
            prog(f"Opening {port}")
            return self.motion.connect_port(port)
        self.run("Connect CNC", fn, self._conn_done("CNC", done))

    def connect_sensor(self, port: str, done: Done = None) -> None:
        def fn(tok, prog):
            prog(f"Opening {port}")
            return self.sensor.connect_port(port)
        self.run("Connect load cell", fn, self._conn_done("Load cell", done))

    def open_microscope(self, index: int, name: str = "", done: Done = None) -> None:
        self.camera.offline_frame = None
        self.run("Open microscope", lambda t, p: self.camera.open_index(index, name), self._conn_done("Microscope", done))

    def start_recorder(self, index: int) -> None:
        folder = self.ctx.session.path / "recording"
        self.run("Start recorder", lambda t, p: self.recorder.start_index(index, folder), self._conn_done("Recorder", None))

    def stop_recorder(self) -> None:
        self.recorder.stop()
        self.say("Recorder stopped")

    def connect_sim(self, done: Done = None) -> None:
        b = self.bench
        if b is None:
            self.say("Simulator not enabled (start with --sim)")
            return

        def fn(tok, prog):
            prog("Connecting simulated CNC")
            ok, msg = self.motion.connect_transport(b.grbl)
            if not ok:
                raise RuntimeError(msg)
            prog("Connecting simulated load cell")
            ok, msg = self.sensor.connect_transport(b.loadcell)
            if not ok:
                raise RuntimeError(msg)
            prog("Opening simulated microscope")
            ok, msg = self.camera.open_capture(b.camera, "simulated microscope")
            if not ok:
                raise RuntimeError(msg)
            self.recorder.start(b.recorder_camera, self.ctx.session.path / "recording")
            return True
        self.run("Connect simulator", fn, lambda o: (o.ok and self.say("Simulator connected. Home the CNC next"), done and done(o)))

    def disconnect_all(self) -> None:
        self.recorder.stop()
        self.camera.close()
        self.sensor.disconnect()
        self.motion.disconnect()
        self.say("All devices disconnected")

    def home(self, done: Done = None) -> None:
        self.run("Home", lambda t, p: self.motion.home(),
                 lambda o: (self.say("Homed: position known" if o.ok and o.result.ok else
                                     f"Homing failed: {o.result.reason if o.result else o.error}"), done and done(o)))

    def unlock(self) -> None:
        self.run("Unlock", lambda t, p: self.motion.unlock(),
                 lambda o: self.say("Unlocked. Position is NOT trusted until homed" if o.ok and o.result.ok else f"Unlock failed: {o.error or (o.result and o.result.error)}"))

    def resync(self) -> None:
        """Stop, soft reset and check the CNC command stream (keeps the position when it is safe to)."""
        self.run("Resync", lambda t, p: self.motion.resync(),
                 lambda o: self.say(f"Resync: {o.result[1]}" if o.ok and o.result else
                                    f"Resync failed: {o.result[1] if o.result else o.error}"))

    def _soft_reset(self) -> None:
        self.cancel()
        st = self.motion.status.state
        self.motion.soft_reset()
        if st is MachineState.IDLE:
            self.say("Soft reset sent while stopped: the position is kept once GRBL is back (no homing needed)")
        elif st is MachineState.HOLD:
            self.say("Soft reset sent during a hold: press Unlock ($X). If the hold had finished, the position is kept")
        else:
            self.say("Soft reset sent while moving: the position may be lost. Home before moving")

    def jog(self, dx: float, dy: float, dz: float, feed: float, quiet: bool = False) -> bool:
        """Jog without blocking the UI. `quiet`: held-key segments, where an ignored request is normal."""
        if self.runner.busy:
            if not quiet:
                self.say(f"Busy with {self.runner.name}")
            return False
        if not self.motion.connected:
            if not quiet:
                self.say("CNC not connected")
            return False

        def reply(r) -> None:
            if not r.ok:
                self._jogFailed.emit(f"Jog refused: {r.error}")
        ok, why = self.motion.request_jog(dx, dy, dz, feed, reply)
        if not ok and not quiet:
            self.say(f"Jog ignored: {why}")
        if ok and (dx or dy):
            self.xy_jogged = True
        return ok

    def move_to(self, x=None, y=None, z=None, done: Done = None) -> None:
        """Go to a machine position. Z never moves together with XY: up first, or down last, so the fiber
        cannot be dragged diagonally into the stone."""
        if x is not None or y is not None:
            self.xy_jogged = True  # straight there, from any side

        def fn(tok, prog):
            p = self.motion.fresh_pose() or self.motion.pose()
            if p is None:
                return self.motion.move_to(x, y, z)  # gives the proper "not ready" reason
            steps = []
            if z is not None and z > p.z:
                steps.append(dict(z=z, feed=self.settings.motion.z_feed))
            if x is not None or y is not None:
                steps.append(dict(x=x, y=y))
            if z is not None and z <= p.z:
                steps.append(dict(z=z, feed=self.settings.motion.z_feed))
            r = None
            for st in steps:
                tok.check()
                r = self.motion.move_to(**st)
                if not r.ok:
                    return r
            return r or self.motion.move_to()
        self.run("Move", fn,
                 lambda o: (self.say("At target" if o.ok and o.result.ok else f"Move failed: {o.result.reason if o.result else o.error}"),
                            done and done(o)))

    # ------------------------------------------------------------------ fiber <-> camera
    def fiber_mode(self, done: Done = None) -> None:
        """Fiber mode: put the fiber where the camera crosshair is looking (lift, move by the offset, lower again).
        Does nothing when already in fiber mode, so a second press never moves by the offset twice."""
        self._swap(+1, done)

    def camera_mode(self, done: Done = None) -> None:
        """Camera mode: put the camera crosshair where the fiber is (the reverse of fiber mode)."""
        self._swap(-1, done)

    def _swap(self, sign: int, done: Done) -> None:
        mode = "fiber" if sign > 0 else "camera"
        if self.tool == mode:
            self.say(f"Already in {mode} mode: nothing moved")
            return
        o, tag = self.working_offset()
        lift = self.settings.motion.clearance_mm

        def fn(tok, prog):
            p = self.motion.fresh_pose()
            if p is None:
                raise RuntimeError("No position report")
            tx, ty = p.x + sign * o[0], p.y + sign * o[1]
            z_up = p.z + lift
            if p.z <= 0:  # GRBL machine space is negative from the home switch: never lift into the Z limit
                z_up = max(p.z, min(z_up, -0.1))
            prog(f"Lifting to Z {z_up:.2f}")
            r = self.motion.move_to(z=z_up, feed=self.settings.motion.z_feed)
            if not r.ok:
                raise RuntimeError(f"Lift failed: {r.reason}")
            tok.check()
            setup.goto_xy(self.motion, tx, ty)
            tok.check()
            prog("Lowering back to the same height")
            r = self.motion.move_to(z=p.z, feed=self.settings.motion.z_feed)
            if not r.ok:
                raise RuntimeError(f"Lower failed: {r.reason}")
            return (tx, ty)
        what = "Fiber mode" if sign > 0 else "Camera mode"
        where = ("the fiber is where the crosshair was looking" if sign > 0
                 else "the crosshair is looking where the fiber was")
        self.run(what, fn, lambda o2: (o2.ok and self.say(f"{what}: {where} (offset {o[0]:.3f}, {o[1]:.3f} mm, {tag})"),
                                       done and done(o2)))

    def touch_here(self, done: Done = None) -> None:
        """Move-until-touch from the current position (the fiber must be over the stone)."""
        from laser_dashboard.application.probe import probe

        def fin(o):
            if o.ok:
                self.say(o.result.message if o.result.touched else f"No touch: {o.result.message}")
            done and done(o)
        self.run("Touch", lambda tok, p: probe(self.motion, self.sensor, self.settings.touch, tok, p), fin)

    # ---- how far the fiber rises after the touch, per laser
    def _use_lift(self) -> None:
        self.settings = replace(self.settings, touch=replace(self.settings.touch, backoff_mm=self.lifts[self.fiber]))
        if getattr(self, "treat", None) is not None:
            self.treat.settings = self.settings

    def set_fiber(self, laser: str, why: str = "") -> bool:
        """The fiber of this laser is mounted: every touch rises by its saved lift from now on."""
        if laser not in self.lifts:
            return False
        if self.runner.busy:
            self.say(f"Busy with {self.runner.name}")
            self.setupChanged.emit()
            return False
        if laser != self.fiber:
            self.fiber, self.lift_test = laser, None
            self._use_lift()
            self.store.save_lifts(laser, self.lifts)
            self._log(EventKind.NOTE, event="fiber", laser=laser, lift_mm=self.lifts[laser])
            self.say(f"{laser} fiber{why}: it rises {self.lifts[laser]:.2f} mm after each touch")
            self.setupChanged.emit()
            self.treatChanged.emit()
        return True

    def save_lift(self, mm: float) -> bool:
        """The default rise after the touch for the fiber in use, for calibration and treatment."""
        if self.runner.busy:
            self.say(f"Busy with {self.runner.name}")
            return False
        mm = round(min(max(float(mm), 0.0), lift.MAX_LIFT_MM), 3)
        last = self.lift_test.tries[-1] if self.lift_test is not None else None
        self.lifts[self.fiber] = mm
        self._use_lift()
        self.store.save_lifts(self.fiber, self.lifts)
        self._log(EventKind.NOTE, event="fiber_lift", laser=self.fiber, lift_mm=mm)
        text = f"Default for {self.fiber}: the fiber rises {mm:.2f} mm after each touch"
        if last is not None and abs(last.lift_mm - mm) < 1e-6 and not last.touching:
            text += (". In the test it no longer touched the stone there, so after a real touch it comes back down in small "
                     "steps until it does")
        self.say(text)
        self.setupChanged.emit()
        self.treatChanged.emit()
        return True

    def try_lift(self, mm: float, done: Done = None) -> None:
        """Lift test: touch where the fiber is (unless it still stands there from the last try), rise by mm, read the load."""
        touch = self.settings.touch

        def fn(tok, prog):
            test = self.lift_test
            if test is None or not test.stands_here(self.motion.fresh_pose()):
                test = lift.touch_for_test(self.motion, self.sensor, touch, tok, prog)
            lift.try_lift(self.motion, self.sensor, touch, test, mm, tok, prog)
            return test

        def fin(o):
            self.lift_test = o.result if o.ok else None
            if o.ok:
                t = o.result.tries[-1]
                self._log(EventKind.NOTE, event="lift_try", laser=self.fiber, lift_mm=t.lift_mm, load_g=t.load_g, touching=t.touching)
                self.say(f"{t.lift_mm:.2f} mm up from the touch: load {t.load_g:+.2f} g, "
                         + ("still touching" if t.touching else "NOT touching any more"))
            self.setupChanged.emit()
            done and done(o)
        self.run("Lift test", fn, fin)

    def tare(self, done: Done = None) -> None:
        self.run("Tare", lambda t, p: self.sensor.tare(),
                 lambda o: (self.say(o.result[1] if o.ok else o.error), done and done(o)))

    def calibrate_weight(self, grams: float) -> None:
        self.run("Weight calibration", lambda t, p: self.sensor.calibrate_weight(grams),
                 lambda o: (self.say(o.result[1] if o.ok else o.error), self._refresh_calibration()))

    def load_frame_file(self, img: np.ndarray) -> None:
        """Offline registration testing: use a saved image instead of the live microscope."""
        self.camera.offline_frame = img
        self.say("Using a frame from file instead of the microscope (Register testing only)")

    # ------------------------------------------------------------------ stones
    def stone_folders_problem(self) -> Optional[str]:
        """None when the stone folders are usable, else what is wrong (shown on the Stone tab)."""
        ref, plan = self.paths["reference_dir"], self.paths["plan_dir"]
        if plan is None or not plan.is_dir():
            return (f"Plan folder not found ({plan or 'not set'}). Use 'Stone folders...' on the Stone tab "
                    "(or paths.plan_dir in settings.json)")
        if ref is None or not ref.is_dir():
            return (f"Photo folder not found ({ref or 'not set'}). Use 'Stone folders...' on the Stone tab "
                    "(or paths.reference_dir in settings.json)")
        return None

    def discover(self) -> list[plan_mod.StoneEntry]:
        problem = self.stone_folders_problem()
        if problem and (self.paths["plan_dir"] is None or not self.paths["plan_dir"].is_dir()):
            self.entries = []
            self.say(problem)
            return self.entries
        ref = self.paths["reference_dir"] or self.paths["plan_dir"]
        self.entries = plan_mod.discover(ref, self.paths["plan_dir"])
        if problem:
            self.say(problem)
        elif not self.entries:
            self.say(f"No stones (*_pulses.csv) found in {self.paths['plan_dir']}")
        if self.excel_index is None:
            self.excel_index = plan_mod.ExcelIndex(self.paths["excel_dir"])
        return self.entries

    def set_stone_folders(self, reference_dir: Path, plan_dir: Path, excel_dir: Optional[Path] = None) -> Path:
        """Use these folders now and remember them in settings.json in the project folder (other keys kept)."""
        target = find_config_path() or project_root() / IMPLICIT_CONFIG_NAME
        data = json.loads(target.read_text(encoding="utf-8")) if target.is_file() else {}
        paths = data.setdefault("paths", {})
        paths["reference_dir"] = Path(reference_dir).as_posix()
        paths["plan_dir"] = Path(plan_dir).as_posix()
        if excel_dir is not None:
            paths["excel_dir"] = Path(excel_dir).as_posix()
        check_overrides(data)  # refuse to write a file the next start would reject
        tmp = target.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        tmp.replace(target)
        self.paths["reference_dir"] = Path(reference_dir)
        self.paths["plan_dir"] = Path(plan_dir)
        if excel_dir is not None:
            self.paths["excel_dir"] = Path(excel_dir)
            self.excel_index = None
        self._log(EventKind.NOTE, event="stone_folders", settings_file=str(target), **{k: str(v) for k, v in paths.items()})
        self.say(f"Stone folders saved in {target}")
        self.discover()
        return target

    def load_stone(self, stone_id: str) -> plan_mod.StonePlan:
        if self.treat is not None:
            self.treat.close()
            self.treat = None
        if self.paths["plan_dir"] is None:
            raise FileNotFoundError(self.stone_folders_problem())
        plan = plan_mod.load_plan(stone_id, self.paths["reference_dir"] or self.paths["plan_dir"], self.paths["plan_dir"],
                                  self.excel_index,
                                  plan_fit_max_px=self.settings.registration.plan_fit_max_px)
        if self.plan is not None and self.laser_filter is not None:
            self._filters[self.plan.stone_id] = self.laser_filter
        self.plan = plan
        self.fired_stone = None
        if self.stone_out is not None and self.stone_out.stone_id == plan.stone_id:
            self.stone_out = None  # it is back, lying differently: nothing measured since fits it
            self._forget_setup("the stone was taken out and put back. Press Set up stone")
        elif plan.mode != "bego":
            self.stone_out = None  # another stone comes in instead. The run of the first one stays in the session
        self.overrides = {k for k in self.overrides if not k.startswith(("setup_fired:", "next_stone:"))}
        self.laser_filter = self._filters.pop(plan.stone_id, None)  # another stone has other settings
        if self.laser_filter not in {p.laser_settings() for p in plan.pulses}:
            self.laser_filter = None
        kept = self._carry_setup_to(plan.stone_id)
        self.result = self.pending_result = None
        self.reg_frame = None
        self.ctx.state.update(registration=None)
        self._refresh_calibration()
        self.ctx.session.update_manifest(stone={"stone_id": plan.stone_id, "mode": plan.mode, "pulses": len(plan.pulses),
                                                "excel": str(plan.excel_path) if plan.excel_path else None,
                                                "csv": str(plan.files.get("csv")), "prep": dict(self.prep),
                                                "warnings": plan.report.warnings, "errors": plan.report.errors})
        self._log(EventKind.STATE_CHANGE, what="stone_loaded", stone=plan.stone_id, ok=plan.report.ok, setup_kept=kept)
        if self.bench is not None:
            self.bench.load_stone(plan)
        self.planChanged.emit()
        self.setupChanged.emit()
        self.registrationChanged.emit()
        if self.swapping:
            self.swapping = False
            if self.cs is None:
                self.tabRequested.emit("Calibration")
        return plan

    def _carry_setup_to(self, stone_id: str) -> str:
        """Decide what happens to the surface / camera setting when a stone is loaded. Returns what was done.

        The setting is measured on whatever lies in the tank, so it stays valid when the SAME stone is loaded
        again, and when it was measured before any stone was loaded (the operator set up the stone, then loaded
        its plan). Only a different stone makes it wrong. Clearing it silently on every Load made Capture say
        "do the camera setup first" right after a successful setup (bench test 2026-12-15)."""
        if self.cs is None and self.surface is None:
            parked = self._parked_setup
            if parked is not None and parked[0] == stone_id:
                self.setup_stone, self.cs, self.surface, self.geometry = parked
                self._parked_setup, self.setup_lost = None, ""
                if self.cs is not None:
                    self._after_setup(f"Camera setup of stone {stone_id} restored (nothing was measured on the other "
                                      f"stone): {self.cs.version}")
                return "restored"
            return "none"
        if self.setup_stone == stone_id:
            if self.cs is not None:
                self.say(f"Camera setup of stone {stone_id} kept ({self.cs.version})")
            return "kept"
        if self.setup_stone in ("", None):
            self.setup_stone = stone_id
            if self.cs is not None:
                self.cs = self.store.save_camera_setting(stone_id, self.cs)
                self._after_setup(f"Camera setup measured before loading now belongs to stone {stone_id} ({self.cs.version})")
            return "adopted"
        old = self.setup_stone
        self._parked_setup = (old, self.cs, self.surface, self.geometry)
        if self.cs is not None:
            self.setup_lost = (f"the camera setup was for stone {old} and stone {stone_id} was loaded. "
                               "Do Calibration > Stone setup for this stone")
            self.say(f"Camera setup of stone {old} cleared: stone {stone_id} was loaded. Press Set up stone on the "
                     f"Calibration tab (loading stone {old} again before measuring anything gives it back)")
        self.cs = None
        self.surface = self.geometry = None
        self.setup_stone = None
        return "cleared"

    def set_prep(self, **fields: str) -> None:
        self.prep.update(fields)
        if self.plan is not None:
            st = dict(self.ctx.session.manifest.get("stone") or {})
            st["prep"] = dict(self.prep)
            self.ctx.session.update_manifest(stone=st)

    def reuse_camera_setting(self) -> bool:
        if self.plan is None or self._out_blocked(self.reuse_camera_setting) or self._offset_blocked(self.reuse_camera_setting):
            return False
        cs = self.store.latest_camera_setting(self.plan.stone_id)
        if cs is None:
            return False
        self.cs = replace(cs, offset=self.offset)
        self.setup_stone, self.setup_lost = self.plan.stone_id, ""
        self._after_setup("Reused the last camera setting for this stone (check focus and surface!)")
        return True

    # ------------------------------------------------------------------ per-stone camera setup
    def _surface_blocked(self, again: Callable[[], Any]) -> bool:
        """Checks before the fiber goes to the point under the crosshair to find the surface."""
        if self._out_blocked(again) or self._offset_blocked(again):
            return True
        if self.fired_stone is not None and not self._allowed(
                f"Stone {self.fired_stone} is still loaded and was already treated. If another stone is in the tank now, "
                "load that one first (Stone tab): a setup measured now belongs to the loaded stone and is lost when you "
                "load the next one", f"setup_fired:{self.fired_stone}",
                f"The setup of stone {self.fired_stone} is measured again.", again):
            return True
        return not self.offset_version and not self._allowed(
            "Measure the fiber offset first (Calibration > Fiber offset): with the default offset the "
            "fiber would touch a different spot than the crosshair shows, maybe off the stone",
            "setup_offset_unmeasured", f"The default offset ({self.offset[0]:.2f}, {self.offset[1]:.2f} mm) is used. "
            "Watch the fiber: it may come down beside the stone.", again)

    def setup_stone_auto(self, done: Done = None) -> None:
        """One press: find the surface, focus height, camera scale, picture, registration. Accept stays with the operator."""
        if self.plan is None:
            self.say("Load the stone first (Stone tab)")
            return
        if self._plan_blocked(lambda: self.setup_stone_auto(done)) or self._surface_blocked(lambda: self.setup_stone_auto(done)):
            return
        if not self.camera.connected:
            self.say("Open the microscope first (Setup tab)")
            return
        name = self.camera.name
        last, dsdh = self.store.latest_geometry(name), self.store.typical_dsdh(name)

        def fn(tok, prog):
            return setup.setup_stone(self.motion, self.sensor, self.camera, self.settings, self.offset, last, dsdh, tok, prog)

        def fin(o):
            if not o.ok:
                done and done(o)
                return
            r = o.result
            self.surface, self._parked_setup = r.surface, None
            self._log(EventKind.STATE_CHANGE, what="surface", z=r.surface.z_surface)
            self._use_geometry(r.geometry)
            if r.kept:
                self.say("The camera scale of the last setup still holds: not measured again")
            if r.reused:
                self.say(f"The camera scale could not be measured on this stone ({r.reused}). The one of the last setup is "
                         "used. Check the focus; Measure geometry tries again")
            self._captured(r.frame)
            self.tabRequested.emit("Register")
            if self.plan.mode == "bego":
                self.say("Setup done. Now click the disc edge (Register > Bego edge)")
                done and done(o)
                return
            self.register_auto(done)
        self.run("Set up stone", fn, fin)

    # ---- the same stone out of the tank for a moment and back in (its run goes on)
    def _out_blocked(self, retry: Callable[[], Any]) -> bool:
        out = self.stone_out
        return out is not None and self.plan is not None and self.plan.stone_id == out.stone_id and not self._allowed(
            f"Stone {out.stone_id} is marked as taken out. If it is in the tank again, stop here and press 'Stone is back'. "
            "To set up Bego, load Bego first (Stone tab)", f"stone_out:{out.stone_id}",
            f"What is in the tank now is used as stone {out.stone_id}, and its pulses are recorded on that stone.", retry)

    def _forget_setup(self, why: str) -> None:
        """Surface, camera setup and registration no longer fit what is in the tank."""
        self.cs = self.surface = self.geometry = self.setup_stone = self._parked_setup = None
        self.setup_lost = why
        self.result = self.pending_result = self.reg_frame = None
        self.ctx.state.update(registration=None)
        self._refresh_calibration()

    def take_stone_out(self, done: Done = None) -> None:
        """The stone leaves the tank for a moment. Its run is kept; the registration is not, the stone will lie
        differently. Lifts the fiber and brings the camera back over the spot."""
        if self.plan is None:
            self.say("No stone loaded")
            return
        if self.stone_out is not None:
            self.say(f"Stone {self.stone_out.stone_id} is out already. Press 'Stone is back' when it is in the tank again")
            return
        t, sid = self.treat, self.plan.stone_id
        cur = t.run.current if t is not None else None
        if cur is not None and t.state[cur].value == "READY" and cur in t.run.pending(active_only=False) and not self._allowed(
                f"The fiber is on pulse {cur} and it is not marked as fired. If you fired it, stop here and press Next first",
                f"out_ready:{sid}:{cur}:{t.run.records[cur].visits}", f"Pulse {cur} stays on the list and comes first when the stone is back.",
                lambda: self.take_stone_out(done)):
            return
        xy = self.surface.camera_xy if self.surface is not None else (self.reg_frame.pose.xy() if self.reg_frame else None)
        out = StoneOut(sid, xy, self.cs.z_surface if self.cs is not None else
                       (self.surface.z_surface if self.surface is not None else None), self.offset_version)

        def fin(o):
            if o.ok:
                self.finish_treatment()
                self._forget_setup(f"stone {sid} was taken out. Put it back and press 'Stone is back'")
                self.stone_out = out
                self.overrides.discard(f"stone_out:{sid}")
                c = self.saved_counts()
                self._log(EventKind.STATE_CHANGE, what="stone_out", stone=sid, counts=c)
                self.setupChanged.emit()
                self.registrationChanged.emit()
                self.treatChanged.emit()
                self.say(f"Stone {sid} can come out" + (f": {c['done']} pulse(s) done, kept" if c else "")
                         + ". For the Bego plan load Bego on the Stone tab. When the stone is in the tank again, press 'Stone is back'")
            done and done(o)
        self.run("Take stone out", lambda tok, p: setup.lift_for_swap(self.motion, self.settings.treat.swap_lift_mm, xy, tok), fin)

    def put_stone_back(self, done: Done = None) -> None:
        """The stone is in the tank again: load it, camera over its old spot. Then Set up stone, Accept, and the run goes on."""
        out = self.stone_out
        if out is None:
            self.say("No stone was taken out")
            return
        if self.runner.busy:
            self.say(f"Busy with {self.runner.name}")
            return
        self.load_stone(out.stone_id)  # clears stone_out
        self._log(EventKind.STATE_CHANGE, what="stone_back", stone=out.stone_id)
        self.treatChanged.emit()
        self.tabRequested.emit("Calibration")
        text = f"Stone {out.stone_id} loaded. Check that the crosshair is on it (jog if not), then press Set up stone"
        if out.camera_xy is None or out.z_surface is None:
            self.say(text + ". The fiber must be within 5 mm of the stone")
            done and done(RoutineOutcome("Stone is back", True, None))
            return

        def fin(o):
            if o.ok:
                self.xy_jogged = False
                self.say(text)
            done and done(o)
        self.run("Stone is back", lambda tok, p: setup.camera_over_spot(
            self.motion, out.camera_xy, out.z_surface + (BACK_ABOVE_MM if out.offset_version == self.offset_version else BACK_ABOVE_NEW_FIBER_MM),
            self.settings.treat.swap_lift_mm, tok), fin)

    def next_stone(self, done: Done = None) -> None:
        """End this stone: fiber up and out of the way, camera back over the spot, then choose the next stone."""
        t = self.treat
        left = t.run.counts()["pending"] if t is not None else 0
        if left and not self._allowed(
                f"{left} pulse(s) of stone {self.plan.stone_id} are not marked as fired", f"next_stone:{self.plan.stone_id}:{left}",
                "This run is ended. The marks stay in the session record.", lambda: self.next_stone(done)):
            return
        xy = self.surface.camera_xy if self.surface is not None else (self.reg_frame.pose.xy() if self.reg_frame else None)
        z_s = self.cs.z_surface if self.cs is not None else None

        def fin(o):
            if o.ok:
                self.finish_treatment()
                self.swapping = True
                self.say(f"Fiber up at Z {o.result:.1f}. Swap the stone, then load it here"
                         + (f". The last stone was at Z {z_s:.1f}" if z_s is not None else ""))
                self.tabRequested.emit("Stone")
            done and done(o)
        self.run("Next stone" if xy is not None else "Lift for the next stone",
                 lambda tok, p: setup.lift_for_swap(self.motion, self.settings.treat.swap_lift_mm, xy, tok), fin)

    def setup_find_surface(self, done: Done = None) -> None:
        if self._surface_blocked(lambda: self.setup_find_surface(done)):
            return

        def fn(tok, prog):
            return setup.find_surface(self.motion, self.sensor, self.settings.touch, self.offset, tok, prog,
                                      lift_mm=self.settings.motion.clearance_mm)

        def fin(o):
            if o.ok:
                self.surface = o.result
                self.setup_stone = self.plan.stone_id if self.plan else ""
                self._parked_setup = None  # something new was measured: the old stone's setup is gone for good
                self.say(f"Surface found at Z {o.result.z_surface:.3f}. Next: Go to focus height and focus the microscope")
                self._log(EventKind.STATE_CHANGE, what="surface", z=o.result.z_surface)
            self.setupChanged.emit()
            done and done(o)
        self.run("Find surface", fn, fin)

    def setup_focus_height(self, done: Done = None) -> None:
        if self.surface is None:
            self.say("Find the surface first")
            return
        z_s, c = self.surface.z_surface, self.settings.camera_setup.fiber_clearance_mm
        self.run("Focus height", lambda t, p: setup.go_to_focus_height(self.motion, z_s, c),
                 lambda o: (self.say(f"Camera at the focus height (fiber {c:.2f} mm above the surface). Focus the microscope now"
                                     if o.ok else o.error), done and done(o)))

    def setup_geometry(self, done: Done = None) -> None:
        if self._offset_blocked(lambda: self.setup_geometry(done)):
            return
        if self.surface is None:
            self.say("Find the surface first")
            return
        z_s = self.surface.z_surface

        def fn(tok, prog):
            return setup.measure_geometry(self.motion, self.camera, self.settings.camera_setup, z_s, tok, prog)

        def fin(o):
            if o.ok:
                self._use_geometry(o.result)
            self.setupChanged.emit()
            done and done(o)
        self.run("Camera geometry", fn, fin)

    def setup_check_scale(self, done: Done = None) -> None:
        """Keep the camera scale of the last setup when a test move shows that it still holds (no full measurement)."""
        if self._offset_blocked(lambda: self.setup_check_scale(done)):
            return
        if self.surface is None:
            self.say("Find the surface first")
            return
        last = self.store.latest_geometry(self.camera.name)
        if last is None or last.slope_from != "pictures":
            self.say("No earlier camera scale to check: press Measure geometry")
            return
        z_s = self.surface.z_surface

        def fin(o):
            if o.ok:
                self._use_geometry(o.result)
            else:
                self.say(f"{o.error}. Press Measure geometry")
            self.setupChanged.emit()
            done and done(o)
        self.run("Check scale", lambda tok, p: setup.check_scale(self.motion, self.camera, self.settings.camera_setup, last, z_s, tok, p), fin)

    def _use_geometry(self, geo: setup.GeometryMeasurement) -> None:
        self.geometry = geo
        cs = setup.make_camera_setting(geo, self.offset, self.surface.z_surface, self.camera.name, self.store.latest_offset())
        self.cs = self.store.save_camera_setting(self.plan.stone_id if self.plan else "none", cs)
        self.setup_stone, self.setup_lost = (self.plan.stone_id if self.plan else ""), ""
        self._after_setup("Camera setup saved: " + "; ".join(geo.detail))

    def camera_setup_missing(self) -> str:
        """Why there is no camera setting, in words the operator can act on."""
        if self.setup_lost:
            return "No camera setup: " + self.setup_lost
        if self.surface is not None:
            return ("Camera setup not finished: the surface was found, now press Measure geometry "
                    "(Calibration > Stone setup, step 3)")
        return "Do the per-stone camera setup first (Calibration > Stone setup: Find surface, focus, Measure geometry)"

    def _after_setup(self, text: str) -> None:
        self._refresh_calibration()
        self.ctx.session.update_manifest(calibration_versions={"camera": self.cs.version, "fiber_offset": self.offset_version})
        self.say(text)
        self.setupChanged.emit()

    # ------------------------------------------------------------------ fiber offset (marks)
    def working_offset(self) -> tuple[tuple[float, float], str]:
        """Best offset estimate right now and what it is: marks taken this session (not saved yet), else the
        saved one, else a typed-in rough one, else the old system's default."""
        if self.offset_marks:
            st = setup.offset_summary(self.offset_marks)
            return st.offset, f"from {st.n} mark(s), not saved yet"
        if self.offset_version:
            return self.offset, self.offset_version
        if self.rough_offset is not None:
            return self.rough_offset, "ROUGH (typed in), not measured"
        return self.offset, "DEFAULT, not measured"

    def offset_problem(self) -> Optional[str]:
        """Why the camera setup, registration and treatment must wait for the fiber offset, or None.

        They turn camera positions into fiber positions with the SAVED offset. Marks measured this session but
        not saved mean the saved offset is not what the operator just measured (the Fiber -> crosshair button
        already uses the new marks), so the fiber would go somewhere else than it did on the Calibration tab.
        That is what sent the fiber 11 mm off the stone on 2026-12-10."""
        if not self.offset_marks:
            return None
        o = setup.offset_summary(self.offset_marks).offset
        diff = (f"; the saved one ({self.offset[0]:.3f}, {self.offset[1]:.3f}) is "
                f"{float(np.hypot(o[0] - self.offset[0], o[1] - self.offset[1])):.2f} mm away" if self.offset_version else "")
        return (f"A new fiber offset was measured ({o[0]:.3f}, {o[1]:.3f} mm from {len(self.offset_marks)} mark(s)) "
                f"but not saved{diff}. Press Save offset (Calibration > Fiber offset), or Clear marks, first")

    def _offset_blocked(self, retry: Callable[[], Any]) -> bool:
        why = self.offset_problem()
        return bool(why) and not self._allowed(
            why, f"offset_unsaved:{why}", "The saved offset is used, not the marks you just measured.", retry)

    def offset_known(self) -> bool:
        """True when the fiber <-> camera switch can be trusted to land where the crosshair shows (to ~0.05 mm)."""
        return bool(self.offset_marks) or bool(self.offset_version)

    def set_rough_offset(self, x: float, y: float) -> None:
        self.rough_offset = (float(x), float(y))
        self.say(f"Rough offset {x:.2f}, {y:.2f} mm in use until a mark is measured (not saved, not for treatment)")
        self.setupChanged.emit()

    def offset_prepare_mark(self, done: Done = None) -> None:
        """Touch where the fiber is now (the operator put it over a clean spot); the operator then fires."""
        o, _ = self.working_offset()

        def fn(tok, prog):
            return setup.touch_mark(self.motion, self.sensor, self.settings.touch, o, tok, prog)

        def fin(o):
            if o.ok:
                self.pending_shot = o.result
                self.say("Fiber touching the test piece. FIRE ONE SHOT with the foot pedal, then press 'Camera to mark'")
                self.setupChanged.emit()
            done and done(o)
        self.run("Prepare mark", fn, fin)

    def offset_camera_to_mark(self, z_camera: float, done: Done = None) -> None:
        """After the shot: bring the camera to where the offset in use says the crater is."""
        if self.pending_shot is None:
            self.say("Prepare a mark first")
            return
        shot = self.pending_shot

        def fin(o):
            if o.ok:
                self.xy_jogged = False
                self.say("Now put the crosshair exactly on the crater centre (click the crater, or jog), "
                         "then press 'Crosshair is on the crater'")
            done and done(o)
        self.run("Camera to mark", lambda t, p: setup.camera_to_mark(
            self.motion, shot, z_camera, self.settings.motion.clearance_mm), fin)

    def centre_on_pixel(self, u: tuple[float, float], surface_z: Optional[float] = None, done: Done = None) -> bool:
        """Move the camera so that image point u comes under the crosshair.

        Without a camera setup for this stone the axes and scale of the last one are used (or a guess on a new
        machine). They only decide how close one click gets: click again until the crater is centred."""
        cs = self.cs or self.store.latest_geometry()
        if cs is None:
            cs = setup.default_geometry_setting(self.offset, surface_z if surface_z is not None else 0.0)
            self.say("The camera was never measured on this machine: the click uses a guessed scale. If the crater "
                     "moves away from the crosshair instead of to it, use the jog pad")
        z_s = surface_z if surface_z is not None else cs.z_surface
        from laser_dashboard.core import frames

        def fn(tok, prog):
            p = self.motion.fresh_pose()
            if p is None:
                raise RuntimeError("No position report")
            # at this height: the crosshair is to be on it now, not at the focus height
            t = np.array([p.x, p.y]) + frames.a_matrix(cs, p.z - z_s) @ (np.asarray(u, float) - frames.reference_pixel(cs.width, cs.height))
            setup.goto_xy(self.motion, float(t[0]), float(t[1]))
            return t

        def fin(o) -> None:
            if o.ok:
                self.xy_jogged = False
            done and done(o)
        self.run("Centre on click", fn, fin)
        return True

    def _approach_again(self) -> None:
        """The crosshair was jogged onto the crater, from any side. Arrive there like the treatment does, and let
        the operator look again: the slack of the screws can move the picture a little."""
        def fin(o) -> None:
            if o.ok:
                self.xy_jogged = False
                self.say("The camera came back to this spot the way the treatment moves. If the crater is no longer "
                         "under the crosshair, CLICK it (do not jog). Then press 'Crosshair is on the crater' again")
        self.run("Approach the mark again", lambda tok, p: setup.approach_again(self.motion), fin)

    def offset_record_crosshair(self) -> Optional[dict]:
        """The crosshair is on the crater: record one mark (o = fiber pose at the shot - camera pose now)."""
        if self.pending_shot is None:
            self.say("Prepare a mark and fire first")
            return None
        if self.runner.busy or self.motion.in_motion():
            self.say("Wait until the stage has stopped")
            return None
        p = self.motion.pose()
        if p is None or self.motion.confidence is not PositionConfidence.KNOWN:
            self.say("Position not known: cannot record the mark")
            return None
        if self.xy_jogged:
            self._approach_again()
            return None
        mark = setup.crosshair_mark(self.pending_shot, p)
        self.offset_marks.append(mark)
        self.pending_shot = None
        self.setupChanged.emit()
        st = setup.offset_summary(self.offset_marks)
        self.say(f"Mark {len(self.offset_marks)}: o = {mark['offset'][0]:.3f}, {mark['offset'][1]:.3f} mm "
                 f"(the offset in use was {mark['predicted_error_mm']:.3f} mm off). "
                 f"Mean {st.offset[0]:.3f}, {st.offset[1]:.3f}, spread {st.spread_mm:.3f} mm")
        if self.offset_version:
            far = float(np.hypot(st.offset[0] - self.offset[0], st.offset[1] - self.offset[1]))
            if far > OFFSET_CHANGED_MM * 5:
                self.say(f"WARNING: the marks are {far:.2f} mm from the SAVED offset ({self.offset_version}). "
                         "Save the new offset: until then Find surface, registration and treatment are blocked")
        return mark

    def offset_save(self) -> Optional[str]:
        if not self.offset_marks:
            self.say("No marks measured")
            return None
        st = setup.offset_summary(self.offset_marks)
        if st.n >= 2 and st.spread_mm > self.settings.camera_setup.offset_accept_mm:
            if not self._allowed(
                    f"Marks disagree by {st.spread_mm:.3f} mm (limit {self.settings.camera_setup.offset_accept_mm:.3f}). "
                    "Not saved: check the focus, the clicks and the fiber mount", f"offset_spread:{st.spread_mm:.4f}:{st.n}",
                    "The average of the marks is saved. Every pulse can be off by about that much.", self.offset_save):
                return None
        default, keep = self.store.default_offset(), self.settings.camera_setup.offset_keep_mm
        if default is not None:
            d = default["offset"]
            off = float(np.hypot(st.offset[0] - d[0], st.offset[1] - d[1]))
            if off <= keep and not self._allowed(
                    f"The marks agree with the default offset ({d[0]:.3f}, {d[1]:.3f}) to {off:.3f} mm. Marks vary by about this "
                    "much themselves, so the default is kept unless the fiber was changed or bumped. To keep it: stop here, "
                    "then Clear marks", f"offset_default:{st.offset[0]:.4f}:{st.offset[1]:.4f}",
                    f"The marks replace the default offset, and every pulse moves by {off:.3f} mm.", self.offset_save):
                return None
        old = self.cs.offset if self.cs is not None else self.offset
        moved = float(np.hypot(st.offset[0] - old[0], st.offset[1] - old[1]))
        marks, self.offset_marks = self.offset_marks, []
        note = "camera geometry measured" if self.cs else "provisional geometry (scale guessed)"
        if moved <= OFFSET_CHANGED_MM:
            # the camera setup and the registration stay right: only the fiber targets move
            self._shift_offset(st.offset, 0, note, marks, st.spread_mm)
            v = self.offset_version
        else:
            v = self.store.save_offset(st.offset, marks, st.spread_mm, note=note)
            self.offset, self.offset_version = st.offset, v
        self.offset_craters, self.offset_undo = 0, []
        if default is not None or st.n >= 3:
            self.store.set_default_offset(v)
        stale = []
        if moved > OFFSET_CHANGED_MM:
            # The surface was touched, and the registration turned into fiber targets, with the old offset:
            # the fiber was somewhere else than the crosshair showed. Both must be done again.
            if self.surface is not None or self.cs is not None:
                stale.append("the stone camera setup (Find surface touched the wrong spot)")
            if self.result is not None or self.pending_result is not None:
                stale.append("the registration")
            if self.cs is not None:
                self.setup_lost = (f"the fiber offset was saved with a change of {moved:.2f} mm, which made the old "
                                   "camera setup wrong. Do Calibration > Stone setup again")
            self.surface = self.cs = self.geometry = None
            self.setup_stone = None
            self._parked_setup = None  # made with the old offset: never give it back
            self.result = self.pending_result = None
            self.ctx.state.update(registration=None)
            self.registrationChanged.emit()
            self.treatChanged.emit()
        self.treatChanged.emit()
        self._refresh_calibration()
        self.ctx.session.update_manifest(fiber_offset={"offset": list(st.offset), "version": v, "spread_mm": st.spread_mm})
        self.say(f"Fiber offset saved: {st.offset[0]:.3f}, {st.offset[1]:.3f} mm ({v}), "
                 + (f"spread {st.spread_mm:.3f} mm" if st.n >= 2 else "from ONE mark, so nothing checks it: use Correct "
                    "from crater after the first pulse"))
        if stale:
            self.say(f"The offset changed by {moved:.2f} mm: do " + " and ".join(stale) + " again")
        self.setupChanged.emit()
        return v

    def use_default_offset(self) -> bool:
        """Back to the default offset. Camera setup and registration stay, the fiber targets move along."""
        if self.runner.busy:
            self.say(f"Busy with {self.runner.name}")
            return False
        rec = self.store.default_offset()
        if rec is None:
            self.say("No default offset yet: measure 3 marks and save, or press Set as default")
            return False
        self.offset_marks, self.pending_shot = [], None
        new = tuple(float(v) for v in rec["offset"])
        moved = float(np.hypot(new[0] - self.offset[0], new[1] - self.offset[1]))
        if moved < 1e-6 and self.offset_version:
            self.say(f"The default offset {new[0]:.3f}, {new[1]:.3f} mm is in use already")
            self.setupChanged.emit()
            return True
        if moved > OFFSET_CHANGED_MM and not self._allowed(
                f"The default offset is {moved:.2f} mm from the one in use. Was the fiber mounted again since it was measured?",
                f"use_default:{self.offset_version}", f"Every pulse moves by {moved:.2f} mm.", self.use_default_offset):
            return False
        self._shift_offset(new, int(rec.get("crater_n", 0)), f"default offset {rec['version']} used again",
                           rec.get("marks", []), rec.get("spread_mm"))
        self.offset_undo = []
        self.say(f"Default offset {new[0]:.3f}, {new[1]:.3f} mm in use: the fiber aim moved {moved:.3f} mm")
        self.treatChanged.emit()
        return True

    def set_default_offset(self) -> bool:
        """The offset in use worked well on a stone: keep it as the default."""
        if self.offset_marks:
            self.say("Save the marks first (or clear them)")
            return False
        if not self.offset_version or not self.store.set_default_offset(self.offset_version):
            self.say("No measured offset to set as default")
            return False
        self.say(f"Default offset is now {self.offset[0]:.3f}, {self.offset[1]:.3f} mm ({self.offset_version})")
        self.setupChanged.emit()
        return True

    # ------------------------------------------------------------------ registration
    def _plan_blocked(self, retry: Callable[[], Any]) -> bool:
        p = self.plan
        if p is None or p.report.ok:
            return False
        errors = "; ".join(p.report.errors)
        if not p.pulses or len(set(p.pulse_ids)) != len(p.pulses) or not np.isfinite(p.fit_rms_px):
            self._blocked(Block(f"The plan of this stone cannot be used, fix the files: {errors}"), retry)
            return True
        return not self._allowed(f"The plan of this stone has errors (Stone tab): {errors}", f"plan:{p.stone_id}:{errors}",
                                 "The positions in the CSV are used as they are.", retry)

    def capture_for_registration(self, done: Done = None) -> None:
        def again() -> None:
            self.capture_for_registration(done)
        if self._plan_blocked(again) or self._offset_blocked(again):
            return
        if self.cs is None:
            self.say(self.camera_setup_missing())
            return
        cs = self.cs

        def fn(tok, prog):
            p = self.motion.pose()
            h = (p.z - cs.z_surface) if p else None
            sf, why = self.camera.capture_stationary(self.motion, h)
            if sf is None:
                raise RuntimeError(why)
            return sf

        def fin(o):
            if o.ok:
                self._captured(o.result)
            else:
                self.registrationChanged.emit()
            done and done(o)
        self.run("Capture", fn, fin)

    def _captured(self, sf: StationaryFrame) -> None:
        self.reg_frame, cs = sf, self.cs
        self.ctx.session.path.joinpath("frames").mkdir(exist_ok=True)
        self.camera.save_snapshot(self.ctx.session.path / "frames", f"registration_{int(time.time())}.png", sf.frame.image)
        h = sf.height_mm
        self.say(f"Captured at h = {h:.3f} mm ({cs.scale(h):.2f} px/mm)" if h is not None else "Captured")
        if h is not None and abs(h - cs.h_ref) > 0.5:
            self.say(f"Warning: capture height {h:.2f} mm is far from the setup height {cs.h_ref:.2f} mm")
        self.registrationChanged.emit()

    def _publish_pending(self, res: RegistrationResult) -> None:
        self.pending_result = res
        self.registrationChanged.emit()
        state = "RELIABLE" if res.reliable else "NOT reliable"
        self.say(f"Registration {res.method} {res.grade}: {state}. " + "; ".join(res.notes[-2:]))

    def register_auto(self, done: Done = None) -> None:
        if self.plan is None or self.cs is None or self.reg_frame is None:
            self.say("Load a stone, do the camera setup and capture a frame first")
            return
        plan, cs, sf = self.plan, self.cs, self.reg_frame
        h = sf.height_mm if sf.height_mm is not None else cs.h_ref

        def fn(tok, prog):
            prog("Running stone_aligner")
            out = self.registration.align(plan, sf.frame.image, cs.scale(h), self.settings.registration.scale_tolerance_pct)
            return rf.stone_result(plan, cs, sf.pose, h, out.M, method=out.method, grade=out.grade,
                                   aligner_reliable=out.reliable, inliers=out.inliers, residual_px=out.residual_px,
                                   settings=self.settings, notes=out.notes, metrics=out.info, offset_version=self.offset_version)

        def fin(o):
            if o.ok:
                self._publish_pending(o.result)
            done and done(o)
        self.run("Register", fn, fin)

    def register_landmarks(self, canvas_pts, live_pts) -> Optional[RegistrationResult]:
        if self.plan is None or self.cs is None or self.reg_frame is None:
            return None
        try:
            M, rms = rf.landmark_matrix(canvas_pts, live_pts)
        except rf.RegistrationError as exc:
            self.say(str(exc))
            return None
        sf = self.reg_frame
        h = sf.height_mm if sf.height_mm is not None else self.cs.h_ref
        res = rf.stone_result(self.plan, self.cs, sf.pose, h, M, method="landmarks", grade="MANUAL", aligner_reliable=True,
                              inliers=len(canvas_pts), residual_px=rms, settings=self.settings,
                              notes=[f"{len(canvas_pts)} landmark pairs, rms {rms:.2f} px"], offset_version=self.offset_version)
        self._publish_pending(res)
        return res

    def register_bego(self, edge_px, theta_deg: float) -> Optional[RegistrationResult]:
        if self.plan is None or self.cs is None or self.reg_frame is None:
            self.say("Load Bego, do the camera setup and capture a frame first")
            return None
        if len(edge_px) < 3:
            self.say("Click at least 3 (better 6 or more) points on the disc edge")
            return None
        sf = self.reg_frame
        h = sf.height_mm if sf.height_mm is not None else self.cs.h_ref
        res = rf.bego_result(self.plan, self.cs, sf.pose, h, edge_px, theta_deg, self.settings.bego, self.offset_version)
        self._publish_pending(res)
        return res

    def verify(self, planned_px, clicked_px, done: Optional[Callable[[], None]] = None) -> Optional[RegistrationResult]:
        base = self.pending_result or self.result
        if base is None or self.plan is None or self.cs is None:
            return None
        lim = self.settings.registration.shape_correction_max_mm
        try:
            try:
                res = rf.corrected(base, self.plan, self.cs, planned_px, clicked_px, lim)
            except rf.CorrectionTooLarge as exc:
                if not self._allowed(str(exc), f"correction:{exc}", "The whole plan is moved by this much.",
                                     lambda: self.verify(planned_px, clicked_px, done)):
                    return None
                res = rf.corrected(base, self.plan, self.cs, planned_px, clicked_px, float("inf"))
        except rf.RegistrationError as exc:
            self.say(str(exc))
            return None
        self._publish_pending(res)
        if done:
            done()
        return res

    def accept_registration(self) -> bool:
        res = self.pending_result
        if res is None:
            self.say("No new registration to accept: capture a frame and register first")
            return False
        if not res.reliable:
            if self.cs is None:
                self.say(self.camera_setup_missing())
                return False
            if not self._allowed("This registration is not reliable: " + ("; ".join(res.notes[-3:]) or res.grade),
                                 f"registration:{hash(res.matrix)}", "The targets come from this fit even if it is wrong: the "
                                 "fiber may miss the pulses or the stone. Check that the drawing lies on the stone first.",
                                 self.accept_registration):
                return False
        if self._offset_blocked(self.accept_registration):
            return False
        if res.fiber_offset_version != self.offset_version or (self.cs is not None and self.cs.offset != self.offset):
            if not self._allowed("The fiber offset changed after this registration was computed: register again",
                                 f"offset_changed:{res.fiber_offset_version}:{self.offset_version}",
                                 "The targets made with the old offset are used.", self.accept_registration):
                return False
        if not res.reliable:
            try:
                res = rf.with_operator_override(res, self.plan, self.cs)
            except rf.RegistrationError as exc:
                self.say(str(exc))
                return False
        self.result = res
        self.pending_result = None
        self.ctx.state.update(registration=res)
        self._write_registration()
        if self.stone_out is not None and self.stone_out.stone_id == self.plan.stone_id:
            self.stone_out = None
        if self.treat is not None:
            self.treat.registration_replaced(res, self.cs, self.reg_frame.frame.image if self.reg_frame else None)
            self.overrides.discard("crater_unchecked")
            self.last_drift = None
        self.say(f"Registration accepted ({res.method}). Targets published for {len(res.fiber_targets)} pulses")
        self.registrationChanged.emit()
        self.treatChanged.emit()
        c = self.saved_counts()
        if self.treat is not None or (c and c["pending"] and self.start_treatment()):
            self.tabRequested.emit("Treat")  # this stone was being treated: go on where it stopped
        return True

    def _write_registration(self) -> None:
        res, d = self.result, registration_to_dict(self.result)
        write_json_atomic(self.ctx.session.path / "registration.json", d)
        write_plan_pulses(self.ctx.session.path / "plan_pulses.csv", self.plan, rf.pulse_live_pixels(self.plan, res), res)
        self.ctx.session.update_manifest(registration={k: d[k] for k in ("method", "grade", "reliable", "overridden", "residual_mm",
                                                                         "rotation_deg", "scale_px_per_mm", "capture_pose")})

    def clear_registration(self) -> None:
        self.result = self.pending_result = None
        self.ctx.state.update(registration=None)
        self.registrationChanged.emit()

    def live_pixels(self, res: Optional[RegistrationResult] = None) -> dict[int, tuple[float, float]]:
        res = res or self.pending_result or self.result
        if res is None or self.plan is None:
            return {}
        return rf.pulse_live_pixels(self.plan, res)

    def project_targets(self, pose: Pose, targets: dict[int, tuple[float, float]]) -> dict[int, tuple[float, float]]:
        """Where machine camera targets appear in the current live image (for the Treat overlay)."""
        if self.cs is None or not targets:
            return {}
        from laser_dashboard.core import frames
        h = pose.z - self.cs.z_surface
        ids = list(targets)
        px = frames.project(self.cs, pose.xy(), h, np.array([targets[i] for i in ids]))
        return {i: (float(u[0]), float(u[1])) for i, u in zip(ids, px)}

    # ------------------------------------------------------------------ treatment
    def saved_run(self) -> Optional[dict]:
        """The run of the loaded stone earlier in this session, when any pulse in it was done or skipped."""
        if self.plan is None:
            return None
        state = TreatController.load_state(self.ctx.session.path, self.plan.stone_id)
        if state is None or state.get("plan") != plan_key(self.plan):
            return None  # made with other planned spots
        return state if any(r.get("outcome") != "pending" for r in state.get("records", {}).values()) else None

    def saved_counts(self) -> Optional[dict]:
        state = self.saved_run()
        return PulseRun.from_dict(state, self.plan.pulse_ids).counts() if state else None

    def done_pulses(self) -> set[int]:
        """Pulses of the loaded stone that were fired in this session, also while no treatment is running."""
        if self.plan is None:
            return set()
        state = None if self.treat is not None else self.saved_run()
        run = self.treat.run if self.treat is not None else PulseRun.from_dict(state or {}, self.plan.pulse_ids)
        return {i for i, r in run.records.items() if r.outcome is Outcome.DONE}

    def start_over(self) -> bool:
        """Forget which pulses of this stone are done, and start from the first one. pulse_log.csv keeps every shot."""
        if self.plan is None:
            self.say("No stone loaded")
            return False
        if self.runner.busy:
            self.say(f"Busy with {self.runner.name}")
            return False
        if self.treat is not None:
            self.treat.save_state()
        c, sid = self.saved_counts(), self.plan.stone_id
        if c is None:
            return self.start_treatment()
        key = f"start_over:{sid}:{c['done']}:{c['skipped']}"
        if not self._allowed(f"{c['done']} pulse(s) of stone {sid} are recorded as done and {c['skipped']} as skipped", key,
                             "All pulses are pending again and will be visited again. The pulse log keeps what was done.",
                             self.start_over):
            return False
        self.overrides.discard(key)
        self.finish_treatment()
        path = TreatController.stone_state_path(self.ctx.session.path, sid)
        n = 1
        while (old := path.with_name(f"{path.stem}.before_start_over_{n}.json")).exists():
            n += 1
        if path.exists():
            path.replace(old)
        (self.ctx.session.path / "run_state.json").unlink(missing_ok=True)  # it holds the same run, or another stone's own file does
        self._log(EventKind.NOTE, event="start_over", stone=sid, **c)
        self.treatChanged.emit()
        return self.start_treatment() if self.result is not None and self.cs is not None else True

    def start_treatment(self, resume_folder: Optional[Path] = None) -> bool:
        """Start, or go on with the run of this stone from earlier in this session (or from another session's folder)."""
        def again() -> None:
            self.start_treatment(resume_folder)
        if self._plan_blocked(again) or self._offset_blocked(again):
            return False
        if self.plan is None or self.result is None or self.cs is None:
            self.say("Load a stone, do the camera setup and accept a registration first")
            return False
        if self.treat is not None:
            self.treat.save_state()
        if resume_folder is not None:
            state = TreatController.load_state(resume_folder, self.plan.stone_id)
            if state is None:
                self.say("No run state for this stone in that session folder")
                return False
            if state.get("plan", plan_key(self.plan)) != plan_key(self.plan) and not self._allowed(
                    "The planned spots of this stone were changed since that session", f"plan_changed:{state['plan']}",
                    "The pulses are matched by their number, so a pulse can count as done at a spot that was not fired.", again):
                return False
        else:
            state = self.saved_run()
        if self.treat is not None:
            self.treat.close()
        self.treat = TreatController(self, self.settings, self.ctx.session.path, self.plan, self.result, self.cs,
                                     self.reg_frame.frame.image if self.reg_frame else None, state)
        # a new run asks again about what is measured during the run
        self.overrides = {k for k in self.overrides if not k.startswith(("crater", "drift", "no_sensor"))}
        self.last_drift = None
        self.treat.overrides = self.overrides
        self._apply_ink()
        self.treat.run.active = self._filter_ids()
        if state is not None:
            c = self.treat.run.counts()
            ink = sum(r.ink and r.outcome is Outcome.DONE for r in self.treat.run.records.values())
            self.say(f"Going on with stone {self.plan.stone_id}: {c['done']} done"
                     + (f" ({ink} of them in ink mode)" if ink else "") + f", {c['skipped']} skipped, {c['pending']} pending. "
                     + ("Go or Next moves to the next one" if c["pending"] else "Nothing is left: Start over begins again"))
            cur = self.treat.run.current
            if cur is None or not self.treat.run.is_active(cur):
                self.treat.run.start()
        else:
            self.treat.run.start()
        self.treat.save_state()
        self.treatChanged.emit()
        return True

    # ---- which pulses to visit (the setting the laser is on now), ink mode
    def laser_settings(self) -> list[tuple[tuple, str, int, int]]:
        """The laser settings in the plan: (key, label, pulses, still pending), in a readable order."""
        if self.plan is None:
            return []
        groups: dict[tuple, list] = {}
        for p in self.plan.pulses:
            groups.setdefault(p.laser_settings(), []).append(p)
        pending = set(self.treat.run.pending(active_only=False)) if self.treat else {p.pulse_id for p in self.plan.pulses}
        out = [(k, ps[0].setting_label(), len(ps), sum(p.pulse_id in pending for p in ps)) for k, ps in groups.items()]
        return sorted(out, key=lambda g: g[1])

    def laser_filter_label(self) -> str:
        return next((label for k, label, _, _ in self.laser_settings() if k == self.laser_filter), "")

    def _filter_ids(self) -> Optional[frozenset[int]]:
        if self.laser_filter is None or self.plan is None:
            return None
        return frozenset(p.pulse_id for p in self.plan.pulses if p.laser_settings() == self.laser_filter)

    def set_laser_filter(self, key: Optional[tuple]) -> bool:
        """Visit only the pulses with this laser setting (None = all). Nothing moves until Go or Next."""
        if self.runner.busy:  # the fiber is on its way to a pulse: the current pulse must not change under it
            self.say(f"Busy with {self.runner.name}: change the laser setting when it has finished")
            self.treatChanged.emit()
            return False
        self.laser_filter = key
        what = self.laser_filter_label() or "all laser settings"
        self._log(EventKind.NOTE, event="laser_filter", setting=what)
        t = self.treat
        if t is None:
            self.say(f"Will visit only {what} pulses" if key is not None else "Will visit all pulses")
        else:
            cur = t.run.set_active(self._filter_ids())
            t.save_state()
            self.say(f"No pulses left for {what}" if cur is None else
                     f"Visiting {what}: {len(t.run.pending())} pulse(s) left. Go or Next moves to pulse {cur}"
                     if t.state[cur].value != "READY" else f"Visiting {what}: {len(t.run.pending())} pulse(s) left")
        self.treatChanged.emit()
        return True

    def set_ink(self, on: bool, lift_mm: float) -> None:
        """Ink mode: lift the fiber this far above the stone between pulses, so its tip can be inked."""
        self.ink_mode, self.ink_lift_mm = bool(on), float(lift_mm)
        self._apply_ink()
        self._log(EventKind.NOTE, event="ink_mode", on=self.ink_mode, lift_mm=self.ink_lift_mm)
        self.say(f"Ink mode on: the fiber lifts {lift_mm:g} mm between pulses" if on else "Ink mode off")

    def _apply_ink(self) -> None:
        if self.treat is not None:
            self.treat.ink_lift_mm = self.ink_lift_mm if self.ink_mode else None

    def _treat_move(self, name: str, fn, done: Done = None) -> None:
        def fin(o):
            self.treatChanged.emit()
            if o.ok and hasattr(o.result, "message") and o.result.message:
                self.say(o.result.message)
            done and done(o)
        self.run(name, fn, fin)

    def go_current(self, done: Done = None) -> None:
        t = self.treat
        if t is None or t.run.current is None:
            self.say("No current pulse")
            return
        if self.runner.busy:
            self.say(f"Busy with '{self.runner.name}'. Wait or press Cancel")
            return
        pid = t.run.current
        laser = self.plan.pulse(pid).laser_type
        if laser in self.lifts and laser != self.fiber:
            self.set_fiber(laser, f" (pulse {pid} is a {laser} pulse)")
        if t.sensor_ready():
            self.overrides.discard("no_sensor")  # it works again: ask again if it is lost again
        b = t.block(self.settings.treat.auto_touch)
        if b is not None:
            self._blocked(b, lambda: self.go_current(done))
            return
        if t.drift_due():
            self.say("Drift check due before the next pulse")

            def without_check() -> None:
                t.done_since_drift = 0
                self.go_current(done)

            def checked(o) -> None:
                if o.ok:
                    self.go_current(done)  # asks when the stone moved too far
                elif not o.cancelled:
                    self._blocked(Block(f"The drift check did not work: {o.error}", "drift_check_failed",
                                        "Treatment goes on without this check. The next one is due after "
                                        f"{self.settings.registration.drift_every_n} more pulses."), without_check)
            self.drift_check(checked)
            return
        self._treat_move(f"Go to pulse {pid}", lambda tok, p: t.go_to_pulse(pid, tok, p), done)

    def next_pulse(self, fired_again: bool = False, note: str = "") -> None:
        t = self.treat
        if t is None:
            return
        prev = t.run.current
        if prev is not None and t.not_reached(prev):
            # e.g. after Start, a new laser setting or a refused move: nothing was fired there, so go there first
            self.say(f"The fiber has not been to pulse {prev} yet: going there (not marked as fired)")
            self.go_current()
            return
        nxt = t.mark_done_and_next(fired_again, note)
        self.fired_stone = t.plan.stone_id
        self.treatChanged.emit()
        if nxt is None:
            self._say_finished()
            return
        if t.settings_changed(prev, nxt):
            p = self.plan.pulse(nxt)
            self.say(f"LASER SETTINGS CHANGE at pulse {nxt}: {p.energy_j} J, {p.laser_type or ''} {p.tfl_duration or ''}")
        self.go_current()

    def _say_finished(self) -> None:
        left = self.treat.run.pending(active_only=False)
        if left and self.laser_filter is not None:
            self.say(f"All {self.laser_filter_label()} pulses done or skipped. {len(left)} pulse(s) left with other "
                     "settings: change the laser, then choose its setting under 'Laser is set to'")
        else:
            self.say("All pulses done or skipped. Review the session")

    def previous_pulse(self) -> None:
        t = self.treat
        if t is None or t.run.previous() is None:
            self.say("Already at the first pulse")
            return
        self.treatChanged.emit()
        self.go_current()

    def skip_pulse(self, note: str = "") -> None:
        t = self.treat
        if t is None:
            return
        nxt = t.skip_and_next(note)
        self.treatChanged.emit()
        if nxt is not None:
            self.go_current()
        else:
            self._say_finished()

    def goto_pulse(self, pid: int) -> None:
        t = self.treat
        if t is None:
            return
        if pid in t.run.records and not t.run.is_active(pid) and not self._allowed(
                f"Pulse {pid} needs {self.plan.pulse(pid).setting_label()}, but the laser is set to {self.laser_filter_label()}",
                f"other_setting:{pid}:{self.laser_filter}", "The fiber goes there anyway. Next then goes back to the "
                f"{self.laser_filter_label()} pulses.", lambda: self.goto_pulse(pid)):
            return
        try:
            t.run.goto(pid)
        except KeyError:
            self.say(f"No pulse {pid}")
            return
        self.treatChanged.emit()
        self.go_current()

    def view_crater(self, done: Done = None) -> Optional[int]:
        """Camera to the crater to measure (see TreatController.crater_pulse). Returns its pulse, None = refused."""
        t = self.treat
        if t is None:
            return None
        pid = t.crater_pulse()
        if pid is None:
            self.say("No crater to look at: go to a pulse and fire it first. (After a jog sideways, a new registration "
                     "or Resume, only a pulse fired from now on can be used.)")
            return None

        def fin(o):
            if o.ok:
                self.crater_view = o.result
            done and done(o)
        self._treat_move(f"Camera to the crater of pulse {pid}", lambda tok, p: t.view_crater(pid, tok, p), fin)
        return pid

    def view_pulse(self, pid: Optional[int] = None, done: Done = None) -> None:
        t = self.treat
        if t is None:
            return
        pid = pid if pid is not None else t.run.current
        if pid is None:
            return

        def fin(o):
            if o.ok:
                self.crater_view = o.result
            done and done(o)
        self._treat_move(f"Camera to pulse {pid}", lambda tok, p: t.view_pulse(pid, tok, p), fin)

    def crater_click(self, pid: int, u: tuple[float, float], correct: bool = False) -> Optional[float]:
        """The operator clicked the crater of pulse `pid` in `crater_view`: measure it, and with `correct` move the
        fiber offset (and every remaining target) by what it shows. Returns the error before the correction."""
        t = self.treat
        if t is None or self.crater_view is None:
            return None
        try:
            err, measured = t.record_crater(pid, self.crater_view, u)
        except TreatBlocked as exc:
            self.say(str(exc))
            return None
        lim = self.settings.treat
        if correct:
            self._correct_from_crater(pid, err, measured)
            return err
        level = "BLOCKED" if err > lim.first_crater_block_mm else ("WARNING" if err > lim.first_crater_warn_mm else "OK")
        self.say(f"Crater {err:.3f} mm from its target: {level}")
        self.treatChanged.emit()
        return err

    def _correct_from_crater(self, pid: int, err: float, measured: tuple[float, float]) -> None:
        t, lim = self.treat, self.settings.treat
        if err <= lim.crater_ok_mm:
            self.say(f"Crater of pulse {pid} is {err:.3f} mm from its target: good, nothing to correct")
            self.treatChanged.emit()
            return
        if self.offset_marks:
            self.say("There are fiber offset marks that are not saved: save or clear them first (Calibration > Fiber offset)")
            self.treatChanged.emit()
            return
        if err > lim.crater_ask_mm and not self._allowed(
                f"The crater of pulse {pid} is {err:.3f} mm from its target. That is a lot: was the click on the right "
                "crater, and did the fiber or the stone move?", f"crater_correct:{pid}:{err:.4f}",
                f"The fiber aim changes by {err:.3f} mm for all pulses, on the next stones too. Undo correction takes it back.",
                lambda: self._correct_from_crater(pid, err, measured)):
            self.treatChanged.emit()
            return
        new, n = calib.blend_offset(self.offset, measured, self.offset_craters, lim.crater_average_mm)
        old = (self.offset, self.offset_craters, t, t.crater_error, t.crater_blocked)
        moved = self._shift_offset(new, n, f"corrected from the crater of pulse {pid}", [{
            "method": "crater", "stone": self.plan.stone_id, "pulse": pid, "fiber_pose": list(t.fired_at(pid)),
            "offset": list(measured), "error_mm": err}])
        self.offset_undo.append(old)
        t.crater_error, t.crater_blocked, t.crater_corrected = None, False, (pid, moved)
        t.save_state()
        self.say(f"Fiber aim corrected by {moved:.3f} mm, the planned spots stay where they are (crater of pulse {pid} was {err:.3f} mm off"
                 + (f"; averaged over {n} craters" if n > 1 else "") + "). Next goes on")
        self.treatChanged.emit()

    def undo_correction(self) -> bool:
        """Take the last Correct from crater back."""
        if self.runner.busy:
            self.say(f"Busy with {self.runner.name}")
            return False
        if not self.offset_undo:
            self.say("There is no correction to undo")
            return False
        offset, n, treat, err, blocked = self.offset_undo.pop()
        moved = self._shift_offset(offset, n, "crater correction undone", [{"method": "undo", "offset": list(offset)}])
        if self.treat is not None and self.treat is treat:  # the measurement belongs to that run only
            self.treat.crater_error, self.treat.crater_blocked, self.treat.crater_corrected = err, blocked, None
            self.treat.save_state()
        self.say(f"Correction undone: the fiber aim went back {moved:.3f} mm")
        self.treatChanged.emit()
        return True

    def _shift_offset(self, new: tuple[float, float], n: int, note: str, marks: list[dict],
                      spread_mm: Optional[float] = None) -> float:
        """Use another fiber offset from now on, keeping the camera setup and the registration: they say where the
        CAMERA must go, which does not depend on the offset. Only the fiber targets move, all by the same vector.
        (A change above OFFSET_CHANGED_MM clears them instead: then Find surface touched the wrong spot.) Returns how far it moved."""
        d = (new[0] - self.offset[0], new[1] - self.offset[1])
        moved = float(np.hypot(*d))
        old_version = self.offset_version
        v = self.store.save_offset(new, marks, spread_mm, note=f"{note} (was {old_version or 'not measured'})", crater_n=n)
        self.offset, self.offset_version, self.offset_craters = tuple(new), v, n

        def cs_with(cs):
            return None if cs is None else replace(cs, offset=self.offset)

        def shifted(res):
            return None if res is None else replace(
                res, fiber_targets={i: (x + d[0], y + d[1]) for i, (x, y) in res.fiber_targets.items()}, fiber_offset_version=v)
        self.cs = cs_with(self.cs)
        if self._parked_setup is not None:
            stone, cs, surface, geometry = self._parked_setup
            self._parked_setup = (stone, cs_with(cs), surface, geometry)
        self.result, self.pending_result = shifted(self.result), shifted(self.pending_result)
        t = self.treat
        if t is not None:
            t.cs, t.result = cs_with(t.cs), self.result or shifted(t.result)
            t.log.append(stone_id=t.plan.stone_id, pulse_id=marks[-1].get("pulse", "") if marks else "", event="offset_changed",
                         note=f"{note}: {d[0]:+.4f},{d[1]:+.4f} mm, now {new[0]:.4f},{new[1]:.4f} ({v})")
        if self.result is not None and self.plan is not None:
            self._write_registration()
        self.ctx.state.update(registration=self.result)
        self.ctx.session.update_manifest(fiber_offset={"offset": list(new), "version": v, "spread_mm": None, "note": note})
        self._refresh_calibration()
        self.setupChanged.emit()
        self.registrationChanged.emit()
        return moved

    def drift_check(self, done: Done = None) -> None:
        t = self.treat
        if t is None:
            return

        def fin(o):
            if o.ok:
                d = o.result
                self.last_drift = d
                rs = self.settings.registration
                lvl = "BLOCKED: re-register" if d.shift_mm > rs.drift_block_mm else ("warning" if d.shift_mm > rs.drift_warn_mm else "ok")
                self.say(f"Drift {d.shift_mm:.3f} mm ({lvl})")
            self.treatChanged.emit()
            done and done(o)
        self.run("Drift check", lambda tok, p: t.check_drift(tok, p), fin)

    def apply_drift(self) -> None:
        t, d = self.treat, getattr(self, "last_drift", None)
        if t is None or d is None:
            self.say("Run a drift check first")
            return
        if d.shift_mm > self.settings.registration.drift_block_mm:
            if not self._allowed(f"Drift {d.shift_mm:.3f} mm is too large to correct: re-register", f"apply_drift:{d.shift_mm:.4f}",
                                 "All targets are shifted by the measured drift.", self.apply_drift):
                return
        t.apply_drift(d)
        self.last_drift = None
        self.say(f"Targets shifted by {d.machine_dx:+.4f}, {d.machine_dy:+.4f} mm (stone drift)")
        self.treatChanged.emit()

    def finish_treatment(self) -> None:
        if self.treat is not None:
            self.treat.close()
            c = self.treat.run.counts()
            self._log(EventKind.STATE_CHANGE, what="treatment_closed", **c)
            self.say(f"Treatment closed: {c['done']} done, {c['skipped']} skipped, {c['pending']} pending")
            self.treat = None
            self.treatChanged.emit()

    # ------------------------------------------------------------------ simulator hooks
    def sim_fire(self) -> None:
        if self.bench is not None:
            xy = self.bench.world.fire()
            self._log(EventKind.NOTE, event="sim_pedal", x=xy[0], y=xy[1])
            self.say(f"(simulator) pedal pressed: crater at {xy[0]:.3f}, {xy[1]:.3f}")

    def sim_focus(self) -> None:
        if self.bench is not None:
            self.bench.world.focus_here()
            self.say("(simulator) microscope focused at this height")

    # ------------------------------------------------------------------ shutdown
    def shutdown(self) -> None:
        """Crash-safe order: cancel the routine, hold motion, close the run, stop devices."""
        try:
            if self.runner.busy:
                self.runner.cancel()
                self.motion.hold()
                self.runner.wait(3.0)
        finally:
            try:
                if self.treat is not None:
                    self.treat.close()
            finally:
                self.recorder.stop()
                self.camera.close()
                self.sensor.disconnect()
                self.motion.disconnect()
                self.sensor_csv.close()
