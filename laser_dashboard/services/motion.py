"""MotionService (design section 7.1): the only code that talks to the CNC.

Owns a GrblDriver. Publishes StatusSnapshots as a Qt signal (for the UI) and offers a
thread-safe blocking API for routines. Knows machine coordinates only: tools, offsets and
plans belong to core and the application layer.
"""

from __future__ import annotations

import threading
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
        self.grbl_settings = drv.read_settings().lines
        self.build_info = drv.read_build_info().lines
        self.connectionChanged.emit(True)
        return True, banner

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
            return False, "CNC command stream out of step: resync (Diagnostics)"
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
        if self.driver:
            self.driver.realtime(RT_JOG_CANCEL)

    # ------------------------------------------------------------------ blocking API (routines, worker threads)
    def home(self) -> MoveResult:
        if not self.connected:
            return MoveResult(False, "CNC not connected")
        r = self.driver.home(self.s.homing_timeout_s)
        return MoveResult(r.ok, r.error or "", self.pose())

    def unlock(self) -> Reply:
        return self.driver.unlock() if self.driver else Reply(False, "not connected")

    def resync(self) -> bool:
        return self.driver.resync() if self.driver else False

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

    def travel_to(self, x: float, y: float, z_travel: float, z_final: float) -> MoveResult:
        """Lift to z_travel, travel, final approach from -X/-Y (fixed direction, backlash), lower to z_final."""
        a = self.s.approach_mm
        steps = [
            dict(z=max(z_travel, (self.pose() or Pose(0, 0, z_travel)).z), feed=self.s.z_feed),
            dict(x=x - a, y=y - a, feed=self.s.travel_feed),
            dict(x=x, y=y, feed=self.s.approach_feed),
            dict(z=z_final, feed=self.s.z_feed),
        ]
        last = MoveResult(False, "no move")
        for st in steps:
            last = self.move_to(**st)
            if not last.ok:
                return last
        return last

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
