"""MotionService (design section 7.1): the only code that talks to the CNC.

Owns a GrblDriver. Publishes StatusSnapshots as a Qt signal (for the UI) and offers a
thread-safe blocking API for routines. Knows machine coordinates only: tools, offsets and
plans belong to core and the application layer.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional

from PySide6.QtCore import QObject, Signal

from laser_dashboard.core.models import MachineState, Pose, PositionConfidence, StatusSnapshot
from laser_dashboard.drivers.grbl import RT_HOLD, RT_JOG_CANCEL, RT_RESET, RT_RESUME, GrblDriver, Reply
from laser_dashboard.drivers.transport import SerialTransport, Transport, list_serial_ports


def list_ports() -> list[tuple[str, str]]:
    return list_serial_ports()


@dataclass
class MoveResult:
    ok: bool
    reason: str = ""
    pose: Optional[Pose] = None


MAX_QUEUED_JOGS = 2  # jog moves GRBL may hold at once (the running one plus one waiting); more are ignored


class JogSender:
    """Sends jogs on its own thread, so the UI never waits for the controller, and limits how many pile up.

    Pressing jog faster than the machine moves used to queue every press in GRBL (and block the UI thread
    while each was sent). Now a request is ignored when one is still being sent or when GRBL already holds
    MAX_QUEUED_JOGS jog moves. After a jog cancel the next jog waits until the cancel has finished, so a new
    line never reaches the controller while it is still stopping the old jog.
    """

    def __init__(self, service: "MotionService"):
        self.m = service
        self._cond = threading.Condition()
        self._next: Optional[tuple[float, float, float, float, Optional[Callable[[Reply], None]]]] = None
        self._busy = False
        self._sent: list[float] = []  # send times of recent jogs (not yet visible in a status report)
        self._cancel_at = -1e9
        self._stop = False
        self._thread = threading.Thread(target=self._loop, name="jog-sender", daemon=True)
        self._thread.start()

    def queued(self) -> int:
        """Jog moves GRBL holds now: from the planner report, plus jogs sent after that report."""
        st = self.m.status
        used = 0
        if st.planner_buffer is not None and self.m.planner_free_max is not None:
            used = max(0, self.m.planner_free_max - st.planner_buffer)
        elif st.state is MachineState.JOG:
            used = 1
        return used + sum(1 for t in self._sent if t > st.t_monotonic)

    def request(self, dx: float, dy: float, dz: float, feed: float,
                on_done: Optional[Callable[[Reply], None]] = None) -> tuple[bool, str]:
        with self._cond:
            if self._busy or self._next is not None:
                return False, "previous jog still being sent"
            if self.queued() >= MAX_QUEUED_JOGS:
                return False, "still moving (jog moves are queued): wait for it to stop"
            self._next = (dx, dy, dz, feed, on_done)
            self._cond.notify_all()
        return True, ""

    def cancelled(self) -> None:
        with self._cond:
            self._next = None
            self._sent.clear()
            self._cancel_at = time.monotonic()

    def close(self) -> None:
        with self._cond:
            self._stop = True
            self._cond.notify_all()

    def _loop(self) -> None:
        while True:
            with self._cond:
                while self._next is None and not self._stop:
                    self._cond.wait()
                if self._stop:
                    return
                dx, dy, dz, feed, cb = self._next
                self._next = None
                self._busy = True
            try:
                # a jog sent while GRBL is still finishing a jog cancel can be cut short or garbled: wait for it
                t_end = time.monotonic() + 1.0
                while time.monotonic() - self._cancel_at < 1.0 and self.m.status.state is MachineState.JOG \
                        and time.monotonic() < t_end:
                    time.sleep(0.02)
                now = time.monotonic()
                self._sent = [t for t in self._sent if t > now - 2.0] + [now]
                r = self.m.jog(dx, dy, dz, feed)
            except Exception as exc:  # noqa: BLE001 - never kill the sender thread
                r = Reply(False, str(exc))
            finally:
                with self._cond:
                    self._busy = False
            if cb is not None:
                cb(r)


class MotionService(QObject):
    statusChanged = Signal(object)  # StatusSnapshot
    eventRaised = Signal(str, object)  # kind, data dict
    connectionChanged = Signal(bool)

    def __init__(self, settings, parent: QObject | None = None):
        super().__init__(parent)
        self.s = settings.motion
        self.driver: Optional[GrblDriver] = None
        self.grbl_settings: list[str] = []
        self.build_info: list[str] = []
        self._lock = threading.Lock()
        self.planner_free_max: Optional[int] = None  # largest free-block count seen (= the planner size)
        # Last position known to be right (homed, Idle). After a reconnect the position is trusted again only if
        # the controller is Idle (not reset: a reset or power-up with homing on starts in Alarm) at this place.
        self.last_known: Optional[Pose] = None
        self.jogger = JogSender(self)

    # ------------------------------------------------------------------ connection
    @property
    def connected(self) -> bool:
        return self.driver is not None and not self.driver.lost

    def connect_transport(self, transport: Transport, banner_timeout: float = 3.0) -> tuple[bool, str]:
        self.disconnect()
        drv = GrblDriver(transport, status_hz=self.s.status_hz, on_status=self._on_status, on_event=self._on_event)
        banner = drv.wait_banner(banner_timeout)
        if banner is None:
            # Opening the port may not reset the controller (H2); a soft reset makes it identify itself.
            drv.realtime(RT_RESET)
            banner = drv.wait_banner(banner_timeout)
        if banner is None:
            drv.close()
            return False, "No GRBL banner: this port is not the CNC controller"
        self.driver = drv
        self.planner_free_max = None
        self.grbl_settings = drv.read_settings().lines
        self.build_info = drv.read_build_info().lines
        kept = self._restore_position(drv)
        self.connectionChanged.emit(True)
        return True, banner + (". Position kept from before the reconnect (no homing needed)" if kept else "")

    def _restore_position(self, drv: GrblDriver) -> bool:
        """Reconnected to a controller that was not reset and stands where it stood: trust its position again."""
        last = self.last_known
        if last is None:
            return False
        a, b = drv.wait_status(1.0), drv.wait_status(1.0)
        if a is None or b is None or drv.alarm:
            return False
        if all(s.state is MachineState.IDLE and s.machine_pos is not None and drv._at(last, s.machine_pos) for s in (a, b)):
            drv.confidence = PositionConfidence.KNOWN
            drv._republish()
            return True
        return False

    def connect_port(self, port: str) -> tuple[bool, str]:
        try:
            t = SerialTransport(port, self.s.baud)
        except Exception as exc:  # noqa: BLE001 - user-presentable
            return False, f"Cannot open {port}: {exc}"
        return self.connect_transport(t)

    def disconnect(self) -> None:
        if self.driver is not None:
            self.driver.close()
            self.driver = None
            self.statusChanged.emit(StatusSnapshot.disconnected())
            self.connectionChanged.emit(False)

    def _on_status(self, snap: StatusSnapshot) -> None:
        if snap.planner_buffer is not None and (self.planner_free_max is None or snap.planner_buffer > self.planner_free_max):
            self.planner_free_max = snap.planner_buffer
        drv = self.driver
        if drv is not None and drv.confidence is PositionConfidence.KNOWN and snap.state is MachineState.IDLE \
                and snap.machine_pos is not None:
            self.last_known = snap.machine_pos
        self.statusChanged.emit(snap)

    def _on_event(self, kind: str, data: dict) -> None:
        self.eventRaised.emit(kind, data)

    # ------------------------------------------------------------------ state
    @property
    def status(self) -> StatusSnapshot:
        return self.driver.status if self.driver else StatusSnapshot.disconnected()

    @property
    def confidence(self) -> PositionConfidence:
        return self.driver.confidence if self.driver else PositionConfidence.LOST

    def pose(self) -> Optional[Pose]:
        return self.status.machine_pos

    def fresh_pose(self, timeout: float = 1.0) -> Optional[Pose]:
        if not self.driver:
            return None
        st = self.driver.wait_status(timeout)
        return st.machine_pos if st else None

    def ready_for_motion(self) -> tuple[bool, str]:
        if not self.connected:
            return False, "CNC not connected"
        if self.driver.desync:
            return False, "CNC command stream out of step: press Resync (Setup) or reconnect"
        if self.driver.alarm:
            return False, f"CNC alarm: {self.driver.alarm}. Home or unlock"
        if self.confidence is not PositionConfidence.KNOWN:
            return False, "Position not known: home the CNC"
        return True, ""

    # ------------------------------------------------------------------ real-time (never queued)
    def hold(self) -> None:
        if self.driver:
            self.driver.realtime(RT_HOLD)

    def resume(self) -> None:
        if self.driver:
            self.driver.realtime(RT_RESUME)

    def soft_reset(self) -> None:
        if self.driver:
            self.driver.realtime(RT_RESET)

    def jog_cancel(self) -> None:
        self.jogger.cancelled()
        if self.driver:
            self.driver.realtime(RT_JOG_CANCEL)

    def request_jog(self, dx: float, dy: float, dz: float, feed: float,
                    on_done: Optional[Callable[[Reply], None]] = None) -> tuple[bool, str]:
        """Non-blocking jog for the UI (see JogSender). Returns (accepted, why not)."""
        if not self.connected:
            return False, "CNC not connected"
        return self.jogger.request(dx, dy, dz, feed, on_done)

    # ------------------------------------------------------------------ blocking API (routines, worker threads)
    def home(self) -> MoveResult:
        if not self.connected:
            return MoveResult(False, "CNC not connected")
        r = self.driver.home(self.s.homing_timeout_s)
        return MoveResult(r.ok, r.error or "", self.pose())

    def unlock(self) -> Reply:
        return self.driver.unlock() if self.driver else Reply(False, "not connected")

    def resync(self) -> tuple[bool, str]:
        """Manual recovery of the command stream (Setup > Resync)."""
        if not self.connected:
            return False, "CNC not connected"
        return self.driver.recover()

    def jog(self, dx: float, dy: float, dz: float, feed: float) -> Reply:
        if not self.connected:
            return Reply(False, "not connected")
        return self.driver.jog(dx, dy, dz, feed)

    def move_to(self, x: Optional[float] = None, y: Optional[float] = None, z: Optional[float] = None,
                feed: Optional[float] = None, timeout: Optional[float] = None) -> MoveResult:
        """Confirmed machine-coordinate move: accepted, then Idle at the target on two fresh reports."""
        ok, why = self.ready_for_motion()
        if not ok:
            return MoveResult(False, why)
        start = self.fresh_pose() or self.pose()
        if start is None:
            return MoveResult(False, "no position report")
        target = Pose(start.x if x is None else x, start.y if y is None else y, start.z if z is None else z)
        r = self.driver.move_machine(x, y, z, feed or self.s.travel_feed)
        if not r.ok:
            return MoveResult(False, r.error or "move refused")
        done, why = self.driver.wait_idle_at(target, timeout or self.s.move_timeout_s)
        if not done:
            return MoveResult(False, why, self.pose())
        return MoveResult(True, "", self.pose())

    def travel_to(self, x: float, y: float, z_travel: float, z_final: Optional[float] = None) -> MoveResult:
        """Lift to z_travel, travel, final approach from -X/-Y (fixed direction, backlash), lower to z_final.

        The moves are queued in GRBL together (it runs them in order without stopping in between) and
        confirmed once, at the end: Idle at the target on two fresh reports."""
        ok, why = self.ready_for_motion()
        if not ok:
            return MoveResult(False, why)
        start = self.fresh_pose() or self.pose()
        if start is None:
            return MoveResult(False, "no position report")
        a = self.s.approach_mm
        z_up = max(z_travel, start.z)
        z_end = z_up if z_final is None else z_final
        moves = [(None, None, z_up, self.s.z_feed),
                 (x - a, y - a, None, self.s.travel_feed),
                 (x, y, None, self.s.approach_feed)]
        if abs(z_end - z_up) > 1e-6:
            moves.append((None, None, z_end, self.s.z_feed))
        for mx, my, mz, feed in moves:
            r = self.driver.move_machine(mx, my, mz, feed)
            if not r.ok:
                # the moves already queued (lift, travel at the safe height) are harmless: let them finish
                self.driver.wait_idle_at(None, self.s.move_timeout_s)
                return MoveResult(False, r.error or "move refused", self.pose())
        done, why = self.driver.wait_idle_at(Pose(x, y, z_end), self.s.move_timeout_s)
        if not done:
            return MoveResult(False, why, self.pose())
        return MoveResult(True, "", self.pose())

    def lift_to(self, z: float) -> MoveResult:
        p = self.pose()
        if p is not None and p.z >= z:
            return MoveResult(True, "", p)
        return self.move_to(z=z, feed=self.s.z_feed)

    def step_z(self, dz: float, feed: float, timeout: float) -> MoveResult:
        """One small Z step (probing). Waits for Idle at the new Z."""
        p = self.fresh_pose()
        if p is None:
            return MoveResult(False, "no position report")
        return self.move_to(z=p.z + dz, feed=feed, timeout=timeout)

    def wait_idle(self, timeout: float = 5.0) -> tuple[bool, str]:
        if not self.driver:
            return False, "not connected"
        return self.driver.wait_idle_at(None, timeout)

    def in_motion(self) -> bool:
        return self.status.state in (MachineState.RUN, MachineState.JOG, MachineState.HOME)
