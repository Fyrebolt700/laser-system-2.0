"""GRBL 1.1 driver (design section 7.1). Plain Python threads, no Qt.

Rules that fix the old system's defects:
- One reader thread reads every line and routes it (`ok`, `error:n`, `ALARM:n`, `<...>`
  status, `[...]` messages, banner). Status polling can never swallow an `ok`.
- One command outstanding at a time; `ok` means accepted, not finished. Completion is
  judged from status reports (Idle at the target on two fresh reports).
- All moves are in machine coordinates (`G53 G1 ...`); the driver never writes `$` settings.
- Position comes from status reports (`MPos`, or `WPos + WCO`), never from counting commands.
- Alarms latch a fault; position becomes uncertain until homing.
"""

from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

from laser_dashboard.core.models import MachineState, Pose, PositionConfidence, StatusSnapshot
from laser_dashboard.drivers.transport import Transport

RT_STATUS = b"?"
RT_HOLD = b"!"
RT_RESUME = b"~"
RT_RESET = b"\x18"
RT_JOG_CANCEL = b"\x85"

_STATUS_RE = re.compile(r"^<([^|>]+)\|(.*)>$")
_BANNER_RE = re.compile(r"^Grbl\s+(\S+)")
POS_TOL = 0.002  # mm; GRBL reports 3 decimals

GRBL_ERRORS = {
    1: "G-code words consist of a letter and a value", 2: "Numeric value format is not valid",
    3: "'$' statement is not supported", 8: "Command requires Idle state", 9: "G-code locked out during alarm or jog",
    10: "Soft limits require homing", 15: "Jog target exceeds machine travel", 20: "Unsupported G-code command",
    22: "Feed rate has not been set", 33: "Motion target is invalid",
}
GRBL_ALARMS = {
    1: "Hard limit triggered", 2: "Soft limit: target exceeds machine travel", 3: "Reset while in motion",
    4: "Probe fail", 5: "Probe fail", 6: "Homing fail: reset during homing", 7: "Homing fail: door opened",
    8: "Homing fail: could not clear limit switch", 9: "Homing fail: limit switch not found",
}


class GrblError(RuntimeError):
    pass


@dataclass
class Reply:
    ok: bool
    error: Optional[str] = None
    lines: list[str] = field(default_factory=list)


def parse_status(line: str, last_wco: Optional[Pose]) -> Optional[tuple[MachineState, Optional[Pose], Optional[Pose], Optional[int], Optional[Pose]]]:
    """Parse `<Idle|MPos:..|Bf:..|FS:..|WCO:..>`. Returns (state, mpos, wpos, planner_free, wco) or None."""
    m = _STATUS_RE.match(line.strip())
    if not m:
        return None
    state_text = m[1].split(":")[0]
    try:
        state = MachineState(state_text)
    except ValueError:
        return None
    fields: dict[str, str] = {}
    for part in m[2].split("|"):
        if ":" in part:
            k, v = part.split(":", 1)
            fields[k] = v

    def pose(text: str) -> Optional[Pose]:
        try:
            vals = [float(v) for v in text.split(",")[:3]]
            return Pose(*vals) if len(vals) == 3 else None
        except ValueError:
            return None

    wco = pose(fields["WCO"]) if "WCO" in fields else last_wco
    mpos = pose(fields["MPos"]) if "MPos" in fields else None
    wpos = pose(fields["WPos"]) if "WPos" in fields else None
    if mpos is None and wpos is not None and wco is not None:
        mpos = Pose(wpos.x + wco.x, wpos.y + wco.y, wpos.z + wco.z)
    if wpos is None and mpos is not None and wco is not None:
        wpos = Pose(mpos.x - wco.x, mpos.y - wco.y, mpos.z - wco.z)
    bf = None
    if "Bf" in fields:
        try:
            bf = int(fields["Bf"].split(",")[0])
        except ValueError:
            bf = None
    return state, mpos, wpos, bf, wco


class GrblDriver:
    """Owns one transport. Thread-safe blocking API for routines; callbacks for status and events."""

    def __init__(
        self,
        transport: Transport,
        *,
        status_hz: float = 10.0,
        on_status: Optional[Callable[[StatusSnapshot], None]] = None,
        on_event: Optional[Callable[[str, dict], None]] = None,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._t = transport
        self._status_period = 1.0 / max(status_hz, 0.5)
        self._on_status = on_status or (lambda s: None)
        self._on_event = on_event or (lambda kind, data: None)
        self._clock = clock

        self._write_lock = threading.Lock()
        self._cmd_lock = threading.Lock()  # one outstanding command
        self._cond = threading.Condition()
        self._pending: Optional[dict] = None
        self._buf = bytearray()
        self._stop = threading.Event()

        self.status: StatusSnapshot = StatusSnapshot.disconnected(clock())
        self._wco: Optional[Pose] = None
        self._status_seq = 0
        self.confidence = PositionConfidence.LOST
        self.banner: Optional[str] = None
        self._banner_seq = 0
        self.alarm: Optional[str] = None
        self.fault: Optional[str] = None
        self.lost = False  # transport failed
        self.desync = False  # a command timed out; replies may be out of step

        self._reader = threading.Thread(target=self._read_loop, name="grbl-reader", daemon=True)
        self._poller = threading.Thread(target=self._poll_loop, name="grbl-poller", daemon=True)
        self._reader.start()
        self._poller.start()

    # ------------------------------------------------------------------ threads
    def _write(self, data: bytes) -> None:
        with self._write_lock:
            try:
                self._t.write(data)
            except Exception as exc:  # noqa: BLE001 - lost port
                self._transport_lost(exc)

    def _transport_lost(self, exc: Exception) -> None:
        if self._stop.is_set():  # closing on purpose
            self.lost = True
            return
        if not self.lost:
            self.lost = True
            self.confidence = PositionConfidence.UNCERTAIN if self.confidence is not PositionConfidence.LOST else self.confidence
            self.fault = f"CNC connection lost: {exc}"
            self._on_event("fault", {"code": "cnc-lost", "text": self.fault})
            with self._cond:
                if self._pending is not None:
                    self._pending["reply"] = Reply(False, "connection lost")
                self._cond.notify_all()

    def _read_loop(self) -> None:
        while not self._stop.is_set():
            try:
                data = self._t.read(0.02)
            except Exception as exc:  # noqa: BLE001
                self._transport_lost(exc)
                return
            if not data:
                continue
            self._buf.extend(data)
            while True:
                i = self._buf.find(b"\n")
                if i < 0:
                    break
                line = bytes(self._buf[:i]).decode(errors="replace").strip()
                del self._buf[: i + 1]
                if line:
                    self._route(line)
            if len(self._buf) > 4096:
                self._buf.clear()

    def _poll_loop(self) -> None:
        while not self._stop.wait(self._status_period):
            if not self.lost:
                self._write(RT_STATUS)

    def _route(self, line: str) -> None:
        if line.startswith("<"):
            parsed = parse_status(line, self._wco)
            if parsed is None:
                return
            state, mpos, wpos, bf, wco = parsed
            self._wco = wco
            if state is MachineState.ALARM and self.confidence is PositionConfidence.KNOWN:
                self.confidence = PositionConfidence.UNCERTAIN
            snap = StatusSnapshot(self._clock(), state, mpos, wpos, bf, self.confidence)
            with self._cond:
                self.status = snap
                self._status_seq += 1
                self._cond.notify_all()
            self._on_status(snap)
            return
        if line == "ok" or line.startswith("error:"):
            with self._cond:
                p = self._pending
                if p is not None and p.get("reply") is None:
                    err = None
                    if line.startswith("error:"):
                        code = line.split(":", 1)[1]
                        err = f"error:{code} {GRBL_ERRORS.get(int(code), '') if code.isdigit() else ''}".strip()
                    p["reply"] = Reply(err is None, err, list(p["lines"]))
                    self._cond.notify_all()
                else:
                    self._on_event("unexpected", {"line": line})
            return
        if line.startswith("ALARM:"):
            code = line.split(":", 1)[1]
            self.alarm = f"ALARM:{code} {GRBL_ALARMS.get(int(code), '') if code.isdigit() else ''}".strip()
            if self.confidence is PositionConfidence.KNOWN:
                self.confidence = PositionConfidence.UNCERTAIN
            self.fault = self.alarm
            self._on_event("fault", {"code": "alarm", "text": self.alarm})
            with self._cond:
                if self._pending is not None and self._pending.get("reply") is None:
                    self._pending["reply"] = Reply(False, self.alarm, list(self._pending["lines"]))
                self._cond.notify_all()
            return
        m = _BANNER_RE.match(line)
        if m:
            with self._cond:
                self.banner = line
                self._banner_seq += 1
                if self.confidence is PositionConfidence.KNOWN:
                    self.confidence = PositionConfidence.UNCERTAIN
                if self._pending is not None and self._pending.get("reply") is None:
                    self._pending["reply"] = Reply(False, "controller reset", list(self._pending["lines"]))
                self._cond.notify_all()
            self._on_event("banner", {"line": line})
            return
        with self._cond:
            if self._pending is not None:
                self._pending["lines"].append(line)
        if line.startswith("[MSG:"):
            self._on_event("message", {"line": line})

    # ------------------------------------------------------------------ waiting helpers
    def wait_banner(self, timeout: float) -> Optional[str]:
        deadline = self._clock() + timeout
        with self._cond:
            while self.banner is None and not self.lost:
                left = deadline - self._clock()
                if left <= 0:
                    return None
                self._cond.wait(left)
            return self.banner

    def wait_status(self, timeout: float = 2.0) -> Optional[StatusSnapshot]:
        """The next status report received after this call (fresh by construction)."""
        deadline = self._clock() + timeout
        with self._cond:
            seq = self._status_seq
            while self._status_seq == seq and not self.lost:
                left = deadline - self._clock()
                if left <= 0:
                    return None
                self._cond.wait(left)
            return self.status if self._status_seq != seq else None

    # ------------------------------------------------------------------ commands
    def send(self, line: str, timeout: float = 5.0) -> Reply:
        """Send one line and wait for its `ok` or `error`. One command outstanding at a time."""
        if self.lost:
            return Reply(False, "not connected")
        if self.desync:
            return Reply(False, "command stream out of step after a timeout: resync first")
        with self._cmd_lock:
            with self._cond:
                self._pending = {"line": line, "lines": [], "reply": None}
            self._write((line + "\n").encode())
            deadline = self._clock() + timeout
            with self._cond:
                while self._pending["reply"] is None:
                    left = deadline - self._clock()
                    if left <= 0:
                        self._pending = None
                        # a late `ok` must never be taken as the reply to the next command
                        self.desync = True
                        if self.confidence is PositionConfidence.KNOWN:
                            self.confidence = PositionConfidence.UNCERTAIN
                        self.fault = f"No reply to '{line}' within {timeout:.1f} s"
                        self._on_event("fault", {"code": "timeout", "text": self.fault})
                        return Reply(False, "timeout")
                    self._cond.wait(min(left, 0.1))
                reply = self._pending["reply"]
                self._pending = None
            return reply

    def realtime(self, byte: bytes) -> None:
        """Real-time byte (hold, resume, reset, jog cancel): bypasses the command queue."""
        if byte == RT_RESET:
            if self.confidence is PositionConfidence.KNOWN:
                self.confidence = PositionConfidence.UNCERTAIN
        self._write(byte)

    def read_settings(self) -> Reply:
        return self.send("$$", timeout=3.0)

    def read_build_info(self) -> Reply:
        return self.send("$I", timeout=3.0)

    def home(self, timeout: float) -> Reply:
        """`$H`: GRBL answers `ok` only after homing completes, so the timeout must cover homing (H3)."""
        reply = self.send("$H", timeout=timeout)
        if reply.ok:
            st = self.wait_status(2.0)
            if st is not None and st.state is MachineState.IDLE:
                self.confidence = PositionConfidence.KNOWN
                self.alarm = None
                self.fault = None
                self._republish()
            else:
                return Reply(False, "homing finished but the controller is not Idle")
        return reply

    def unlock(self) -> Reply:
        reply = self.send("$X")
        if reply.ok:
            self.alarm = None
        return reply

    def clear_fault(self) -> None:
        self.fault = None

    def resync(self, quiet_s: float = 0.5, timeout: float = 3.0) -> bool:
        """After a timeout: let late replies drain (they are discarded), then check with a no-op command."""
        time.sleep(quiet_s)
        self.desync = False
        reply = self.send("G4 P0", timeout=timeout)
        if not reply.ok:
            self.desync = True
            return False
        self.fault = None
        return True

    def jog(self, dx: float, dy: float, dz: float, feed: float) -> Reply:
        parts = " ".join(f"{a}{v:.4f}" for a, v in (("X", dx), ("Y", dy), ("Z", dz)) if abs(v) > 0)
        if not parts:
            return Reply(True)
        return self.send(f"$J=G91 G21 {parts} F{feed:.0f}")

    def move_machine(self, x: Optional[float], y: Optional[float], z: Optional[float], feed: float) -> Reply:
        parts = " ".join(f"{a}{v:.4f}" for a, v in (("X", x), ("Y", y), ("Z", z)) if v is not None)
        if not parts:
            return Reply(True)
        return self.send(f"G53 G1 {parts} F{feed:.0f}")

    def wait_idle_at(self, target: Optional[Pose], timeout: float, tol: float = POS_TOL) -> tuple[bool, str]:
        """Idle (and at target, if given) on two consecutive fresh status reports."""
        deadline = self._clock() + timeout
        good = 0
        while self._clock() < deadline:
            if self.lost:
                return False, "connection lost"
            if self.alarm:
                return False, self.alarm
            st = self.wait_status(min(2.0, max(0.05, deadline - self._clock())))
            if st is None:
                return False, "no status report"
            if st.state is MachineState.ALARM:
                return False, self.alarm or "alarm"
            at = True
            if target is not None and st.machine_pos is not None:
                p = st.machine_pos
                at = abs(p.x - target.x) <= tol and abs(p.y - target.y) <= tol and abs(p.z - target.z) <= tol
            if st.state is MachineState.IDLE and at:
                good += 1
                if good >= 2:
                    return True, ""
            elif st.state is MachineState.IDLE and not at:
                good = 0
                # Idle but not at target: maybe an older report; give it one more cycle
            else:
                good = 0
        if self.confidence is PositionConfidence.KNOWN:
            self.confidence = PositionConfidence.UNCERTAIN
        return False, "timeout waiting for Idle at target"

    def _republish(self) -> None:
        st = self.status
        snap = StatusSnapshot(st.t_monotonic, st.state, st.machine_pos, st.work_pos, st.planner_buffer, self.confidence)
        with self._cond:
            self.status = snap
        self._on_status(snap)

    def close(self) -> None:
        self._stop.set()
        try:
            self._t.close()
        finally:
            self._reader.join(timeout=1.0)
            self._poller.join(timeout=1.0)
