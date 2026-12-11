"""GRBL 1.1 driver (design section 7.1). Plain Python threads, no Qt.

Rules that fix the old system's defects:
- One reader thread reads every line and routes it (`ok`, `error:n`, `ALARM:n`, `<...>`
  status, `[...]` messages, banner). Status polling can never swallow an `ok`.
- One command outstanding at a time; `ok` means accepted, not finished. Completion is
  judged from status reports (Idle at the target on two fresh reports).
- All moves are in machine coordinates (`G53 G1 ...`); the driver never writes `$` settings.
- Position comes from status reports (`MPos`, or `WPos + WCO`), never from counting commands.
- Alarms latch a fault; position becomes uncertain until homing.
- A command that gets no reply is recovered automatically (`recover`): stop, soft reset to flush the
  controller's input, and keep the position when the controller restarts stopped at the same place.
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
        self.substate = ""  # "0" in "Hold:0" (hold complete), "1" while still decelerating
        # How close a reported position must be to a commanded target. GRBL rounds every target to whole
        # steps, so with few steps/mm the reported position can never equal an arbitrary target to 0.002 mm.
        self.axis_tol: tuple[float, float, float] = (POS_TOL, POS_TOL, POS_TOL)
        # Soft reset while stopped keeps GRBL's position: (pose at the reset, "idle" | "hold", banner seq at the reset)
        self._reset_keep: Optional[tuple[Pose, str, int]] = None
        self.lost = False  # transport failed
        self.desync = False  # a command timed out; replies may be out of step
        self._homed_at = -1e9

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
            head = line.strip()[1:].split("|", 1)[0]
            self.substate = head.split(":", 1)[1] if ":" in head else ""
            if state is MachineState.ALARM and self.confidence is PositionConfidence.KNOWN:
                self.confidence = PositionConfidence.UNCERTAIN
            self._check_reset_keep(state, mpos)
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
                st = self.status
                if self.confidence is PositionConfidence.KNOWN and self._reset_keep is None and not self.alarm \
                        and st.state is MachineState.IDLE and st.machine_pos is not None:
                    # A restart we did not ask for (some controllers print the banner again after $H, or reset
                    # themselves). It happened while stopped: if GRBL comes back Idle at the same position, it
                    # kept its position (a power-up would report Alarm and a different position).
                    self._reset_keep = (st.machine_pos, "banner", self._banner_seq - 1)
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
    def send(self, line: str, timeout: float = 5.0, recover: bool = True) -> Reply:
        """Send one line and wait for its `ok` or `error`. One command outstanding at a time.

        If no reply comes in time, the controller is recovered at once (see `recover`) so the next command
        works without a manual resync; the reply says what happened."""
        reply = self._send(line, timeout)
        if reply.error == "timeout":
            if recover and not self.lost:
                ok, how = self.recover()
                return Reply(False, f"no reply within {timeout:.1f} s; {how}")
            if self.confidence is PositionConfidence.KNOWN:
                self.confidence = PositionConfidence.UNCERTAIN
        return reply

    def _send(self, line: str, timeout: float) -> Reply:
        if self.lost:
            return Reply(False, "not connected")
        if self.desync:
            return Reply(False, "command stream out of step after a timeout: press Resync (Setup)")
        if line.strip().upper() != "$X":
            self._reset_keep = None  # anything but an unlock ends the "position kept after reset" window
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
                        # a late `ok` must never be taken as the reply to the next command; the caller recovers
                        self.desync = True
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
            self._reset_keep = None
            st = self.status
            if self.confidence is PositionConfidence.KNOWN and st.machine_pos is not None and not self.alarm:
                # GRBL keeps its position over a soft reset unless steps may have been lost. Stopped (Idle,
                # or a completed hold) is safe; anything moving is not (ALARM:3, home again).
                if st.state is MachineState.IDLE:
                    self._reset_keep = (st.machine_pos, "idle", self._banner_seq)
                elif st.state is MachineState.HOLD and self.substate == "0":
                    self._reset_keep = (st.machine_pos, "hold", self._banner_seq)
            if self.confidence is PositionConfidence.KNOWN:
                self.confidence = PositionConfidence.UNCERTAIN
        self._write(byte)

    def _at(self, a: Pose, b: Pose) -> bool:
        return all(abs(p - q) <= t for p, q, t in zip(a.as_tuple(), b.as_tuple(), self.axis_tol))

    def _check_reset_keep(self, state: MachineState, mpos: Optional[Pose]) -> None:
        """After a soft reset from a stopped machine: trust the position again once GRBL is back, Idle, and
        reports the same position as before the reset. Called by the reader thread for every status report."""
        keep = self._reset_keep
        if keep is None or self._banner_seq <= keep[2] or mpos is None:
            return  # no reset pending, or the controller has not restarted yet
        pose, mode, _ = keep
        if state is MachineState.ALARM and mode == "hold":
            return  # reset from a completed hold raises ALARM:3; Unlock ($X) restores it (see unlock)
        self._reset_keep = None
        if state is MachineState.IDLE and self._at(pose, mpos) and not self.alarm:
            self.confidence = PositionConfidence.KNOWN
            self.fault = None
            if mode == "banner" and self._clock() - self._homed_at < 5.0:
                return  # the controller prints its banner again after homing: nothing to report
            text = ("Controller restarted while stopped: position kept, no homing needed" if mode == "banner"
                    else "Soft reset while stopped: position kept, no homing needed")
            self._on_event("position_kept", {"text": text})

    def read_settings(self) -> Reply:
        r = self.send("$$", timeout=3.0)
        if r.ok:
            self._parse_steps(r.lines)
        return r

    def _parse_steps(self, lines: list[str]) -> None:
        spm = {}
        for ln in lines:
            m = re.match(r"^\$(10[0-2])=([\d.]+)", ln.strip())
            if m and float(m[2]) > 0:
                spm[int(m[1]) - 100] = float(m[2])
        self.axis_tol = tuple(POS_TOL + (0.5 / spm[i] if i in spm else 0.0) for i in range(3))  # type: ignore[assignment]

    def read_build_info(self) -> Reply:
        return self.send("$I", timeout=3.0)

    def home(self, timeout: float) -> Reply:
        """`$H`: GRBL answers `ok` only after homing completes, so the timeout must cover homing (H3)."""
        if self.desync:
            self.recover()  # homing starts from a clean command stream, never "resync first"
        reply = self.send("$H", timeout=timeout)
        if reply.ok:
            st = self.wait_status(2.0)
            if st is not None and st.state is MachineState.IDLE:
                self.confidence = PositionConfidence.KNOWN
                self.alarm = None
                self.fault = None
                self._homed_at = self._clock()
                self._republish()
            else:
                return Reply(False, "homing finished but the controller is not Idle")
        return reply

    def unlock(self) -> Reply:
        keep = self._reset_keep
        reply = self.send("$X")
        if reply.ok:
            self.alarm = None
            if keep is not None and keep[1] == "hold" and self._banner_seq > keep[2]:
                # ALARM:3 came from a reset during a COMPLETED hold: the steppers had already stopped, so no
                # steps were lost. Trust the position again only if it is unchanged.
                st = self.wait_status(2.0)
                if st is not None and st.state is MachineState.IDLE and st.machine_pos is not None \
                        and self._at(keep[0], st.machine_pos):
                    self.confidence = PositionConfidence.KNOWN
                    self.fault = None
                    self._republish()
                    self._on_event("position_kept", {"text": "Unlocked after a reset from a completed hold: position kept"})
            self._reset_keep = None
        return reply

    def clear_fault(self) -> None:
        self.fault = None

    def resync(self, quiet_s: float = 0.5, timeout: float = 3.0) -> bool:
        """Manual resync (Setup > Resync): the same recovery as after a timeout."""
        ok, _ = self.recover()
        return ok

    def recover(self, stop_timeout: float = 10.0, banner_timeout: float = 3.0) -> tuple[bool, str]:
        """Bring the command stream back in step after a command got no reply, keeping the position if possible.

        A reply can go missing because the controller never got the whole line (it then waits for the rest)
        or because the `ok` was lost. Either way the controller's input may hold half a line, so the only
        safe way back is a soft reset, which empties it. A soft reset while moving loses the position, so
        the motion is stopped first (jog cancel, or feed hold for a G-code move). GRBL keeps its position
        over a reset while stopped; the driver trusts it again only if GRBL comes back at the same place."""
        if self.lost:
            return False, "CNC not connected"
        with self._cmd_lock:  # no command may go out while the controller restarts
            self.desync = True
            self._write(RT_JOG_CANCEL)
            deadline = self._clock() + stop_timeout
            held = False
            silent = 0
            while self._clock() < deadline:
                st = self.wait_status(0.5)
                if st is None:
                    silent += 1
                    if silent >= 3:
                        break  # no status reports: try the reset anyway
                    continue
                if st.state is MachineState.RUN and not held:
                    self._write(RT_HOLD)
                    held = True
                elif st.state in (MachineState.IDLE, MachineState.ALARM):
                    break
                elif st.state is MachineState.HOLD and self.substate == "0":
                    break
            seq = self._banner_seq
            self.realtime(RT_RESET)
            end = self._clock() + banner_timeout
            with self._cond:
                while self._banner_seq == seq and not self.lost:
                    left = end - self._clock()
                    if left <= 0:
                        break
                    self._cond.wait(left)
                restarted = self._banner_seq != seq
            if not restarted:
                self.fault = "CNC not responding after a timeout: disconnect and connect it again"
                self._on_event("fault", {"code": "no-restart", "text": self.fault})
                return False, "the controller did not answer a reset: reconnect it"
            self.desync = False
        # After a reset from a finished hold GRBL raises ALARM:3; unlock restores the position if unchanged.
        st = self.wait_status(1.0)
        keep = self._reset_keep
        if st is not None and st.state is MachineState.ALARM and keep is not None and keep[1] == "hold":
            self.unlock()
        self.wait_status(1.0)
        self.wait_status(1.0)  # the reader re-checks the kept position on each report
        if self.confidence is PositionConfidence.KNOWN:
            self.fault = None
            self._on_event("recovered", {"text": "CNC command stream recovered: position kept"})
            return True, "recovered automatically, position kept"
        self.fault = "CNC recovered after a timeout, but the position is not known: home"
        self._on_event("recovered", {"text": self.fault})
        return True, "recovered automatically, but the position is not known: home"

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

    def wait_idle_at(self, target: Optional[Pose], timeout: float, tol: Optional[float] = None) -> tuple[bool, str]:
        """Idle (and at target, if given) on two consecutive fresh status reports.

        The tolerance per axis is half a step (GRBL rounds targets to whole steps, from $100-$102) plus the
        report's rounding, unless `tol` is given."""
        tols = (tol, tol, tol) if tol is not None else self.axis_tol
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
                at = all(abs(a - b) <= t for a, b, t in zip(p.as_tuple(), target.as_tuple(), tols))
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
