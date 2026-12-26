"""Simulated GRBL 1.1 controller that speaks the serial protocol (a Transport).

Motion is time-based (feed-rate interpolation), so status reports show Run then Idle, and
feed hold, resume, soft reset and jog cancel behave like the real controller. Fault
switches follow design section 11: latency, dropped `ok`, late `ok`, alarm, status loss,
long homing, non-zero WCO, disconnect.
"""

from __future__ import annotations

import math
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Optional

BANNER = "Grbl 1.1h ['$' for help]"
LIMITS = ((-290.0, 0.0), (-170.0, 0.0), (-44.0, 0.0))  # 3018-PROVer travel, homed at 0


@dataclass
class FakeGrblConfig:
    latency_s: float = 0.0  # delay of every `ok`
    drop_ok: bool = False  # swallow the next `ok` (one-shot)
    late_ok: bool = False  # deliver the next `ok` late (one-shot), after `late_ok_s`
    late_ok_s: float = 1.0
    alarm: bool = False  # raise ALARM:1 at the next command (one-shot)
    status_loss: bool = False  # stop answering `?`
    homing_time_s: float = 0.0  # simulated homing duration
    homing_required: bool = True  # boot into Alarm until $H or $X
    wco: tuple[float, float, float] = (0.0, 0.0, 0.0)
    disconnect: bool = False  # every read/write raises
    drop_newline: bool = False  # lose the end of the next line (one-shot): it waits for the rest, no reply
    banner_after_home: bool = False  # print the banner again when homing ends (seen on a Monport controller)
    planner_blocks: int = 15
    speedup: float = 1.0  # >1 makes simulated motion faster than real time
    start_pos: tuple[float, float, float] = (-150.0, -90.0, -5.0)
    backlash: tuple[float, float] = (0.0, 0.0)  # XY slack (mm): the stage lags by this after moving in +X / +Y
    settings: dict = field(default_factory=lambda: {
        0: "10", 1: "25", 2: "0", 3: "0", 4: "0", 5: "0", 6: "0", 10: "1", 11: "0.010", 12: "0.002", 13: "0",
        20: "1", 21: "0", 22: "1", 23: "0", 24: "100.000", 25: "500.000", 26: "250", 27: "1.000", 30: "1000",
        31: "0", 32: "0", 100: "800.000", 101: "800.000", 102: "800.000", 110: "2000.000", 111: "2000.000",
        112: "600.000", 120: "100.000", 121: "100.000", 122: "100.000", 130: "290.000", 131: "170.000", 132: "44.000"})


class FakeGrbl:
    """Transport-compatible simulator. Thread-safe."""

    def __init__(self, config: FakeGrblConfig | None = None):
        self.config = config or FakeGrblConfig()
        self._lock = threading.RLock()
        self._out: list[tuple[float, bytes]] = []
        self._inbuf = bytearray()
        self._pos = list(self.config.start_pos)
        self._stage = list(self._pos)  # where the stage really is (backlash); GRBL reports _pos
        self._segments: list[dict] = []  # each {start, end, t0, dur}
        self._held_at: Optional[float] = None
        self._homing_until: Optional[float] = None
        self._state = "Alarm" if self.config.homing_required else "Idle"
        self._homed = False
        self._status_count = 0
        self._absolute = True
        self.closed = False
        self.lines_received: list[str] = []
        self._emit(BANNER + "\r\n", 0.0)
        if self.config.homing_required:
            self._emit("[MSG:'$H'|'$X' to unlock]\r\n", 0.0)

    # ---------------------------------------------------------------- time and motion
    def _now(self) -> float:
        return time.monotonic()

    def _advance(self) -> None:
        """Bring position up to date with the clock."""
        now = self._now()
        if self._homing_until is not None:
            if now >= self._homing_until:
                self._homing_until = None
                self._pos = [0.0, 0.0, 0.0]
                self._stage = [0.0, 0.0, 0.0]
                self._homed = True
                self._state = "Idle"
                self._emit("ok\r\n", self.config.latency_s)
                if self.config.banner_after_home:
                    self._emit(BANNER + "\r\n", self.config.latency_s + 0.05)
            return
        if self._held_at is not None:
            return
        while self._segments:
            seg = self._segments[0]
            if seg["t0"] is None:
                seg["t0"] = now
            frac = 1.0 if seg["dur"] <= 0 else (now - seg["t0"]) / seg["dur"]
            if frac >= 1.0:
                self._pos = list(seg["end"])
                self._drag_stage()
                self._segments.pop(0)
                if self._segments:
                    self._segments[0]["t0"] = seg["t0"] + seg["dur"]
                continue
            self._pos = [s + (e - s) * frac for s, e in zip(seg["start"], seg["end"])]
            self._drag_stage()
            return
        if self._state in ("Run", "Jog"):
            self._state = "Idle"

    def _drag_stage(self) -> None:
        """The screw turns through its slack before it pulls the stage along."""
        for i, b in enumerate((*self.config.backlash, 0.0)):
            self._stage[i] = min(max(self._stage[i], self._pos[i] - b), self._pos[i])

    def _quantize(self, target: list[float]) -> list[float]:
        """GRBL plans in whole steps: the reached position is the target rounded to 1 / ($100..$102)."""
        out = []
        for i, v in enumerate(target):
            spm = float(self.config.settings.get(100 + i, 0) or 0)
            out.append(round(v * spm) / spm if spm > 0 else v)
        return out

    def _queue_move(self, target: list[float], feed: float, jog: bool = False) -> None:
        target = self._quantize(target)
        start = list(self._segments[-1]["end"]) if self._segments else list(self._pos)
        dist = math.dist(start, target)
        dur = (dist / max(feed, 1e-6)) * 60.0 / max(self.config.speedup, 1e-6)
        self._segments.append({"start": start, "end": list(target), "t0": None, "dur": dur})
        if self._state == "Idle":
            self._state = "Jog" if jog else "Run"

    def position(self) -> tuple[float, float, float]:
        """Where the stage really is (what the simulated fiber and camera see)."""
        with self._lock:
            self._advance()
            return tuple(self._stage)

    @property
    def state(self) -> str:
        with self._lock:
            self._advance()
            return self._state

    # ---------------------------------------------------------------- output
    def _emit(self, text: str, delay: float) -> None:
        self._out.append((self._now() + delay, text.encode()))

    def _reply_ok(self, extra_delay: float = 0.0) -> None:
        c = self.config
        if c.drop_ok:
            c.drop_ok = False
            return
        if c.late_ok:
            c.late_ok = False
            self._emit("ok\r\n", extra_delay + c.late_ok_s)
            return
        self._emit("ok\r\n", extra_delay + c.latency_s)

    def _error(self, code: int) -> None:
        self._emit(f"error:{code}\r\n", self.config.latency_s)

    def _alarm(self, code: int) -> None:
        self._segments.clear()
        self._held_at = None
        self._state = "Alarm"
        self._emit(f"ALARM:{code}\r\n", 0.0)

    # ---------------------------------------------------------------- Transport
    def write(self, data: bytes) -> None:
        if self.config.disconnect or self.closed:
            raise OSError("simulated port disconnected")
        with self._lock:
            self._advance()
            for b in data:
                ch = bytes([b])
                if ch == b"?":
                    self._status()
                elif ch == b"!":
                    self._hold()
                elif ch == b"~":
                    self._resume()
                elif ch == b"\x18":
                    self._reset()
                elif ch == b"\x85":
                    self._jog_cancel()
                elif ch == b"\n" and self.config.drop_newline:
                    self.config.drop_newline = False  # the byte never arrived
                elif ch == b"\n":
                    line = self._inbuf.decode(errors="replace").strip()
                    self._inbuf.clear()
                    if line:
                        self.lines_received.append(line)
                        self._command(line)
                elif ch != b"\r":
                    self._inbuf.extend(ch)

    def read(self, timeout: float) -> bytes:
        deadline = self._now() + timeout
        while True:
            if self.config.disconnect or self.closed:
                raise OSError("simulated port disconnected")
            with self._lock:
                self._advance()
                now = self._now()
                ready = [b for t, b in self._out if t <= now]
                if ready:
                    self._out = [(t, b) for t, b in self._out if t > now]
                    return b"".join(ready)
            if self._now() >= deadline:
                return b""
            time.sleep(0.002)

    def close(self) -> None:
        self.closed = True

    # ---------------------------------------------------------------- real-time
    def _status(self) -> None:
        if self.config.status_loss:
            return
        self._status_count += 1
        state = self._state
        if state == "Hold":
            state = "Hold:0"
        x, y, z = self._pos
        wco = ""
        if self._status_count % 10 == 1:
            wx, wy, wz = self.config.wco
            wco = f"|WCO:{wx:.3f},{wy:.3f},{wz:.3f}"
        free = max(0, self.config.planner_blocks - len(self._segments))
        self._emit(f"<{state}|MPos:{x:.3f},{y:.3f},{z:.3f}|Bf:{free},128|FS:0,0{wco}>\r\n", 0.0)

    def _hold(self) -> None:
        if self._state in ("Run", "Jog") and self._held_at is None:
            self._held_at = self._now()
            if self._segments:
                # split the active segment at the current position; the rest runs after resume
                seg = self._segments[0]
                full = math.dist(seg["start"], seg["end"])
                left = math.dist(self._pos, seg["end"])
                seg["dur"] = seg["dur"] * (left / full) if full > 0 else 0.0
                seg["start"], seg["t0"] = list(self._pos), None
            self._state = "Hold"
        elif self._state == "Idle":
            self._state = "Hold"  # GRBL enters Hold even from Idle

    def _resume(self) -> None:
        if self._state == "Hold":
            self._held_at = None
            self._state = "Run" if self._segments else "Idle"
            if self._segments:
                self._segments[0]["t0"] = None

    def _reset(self) -> None:
        """Like GRBL 1.1: position and state survive a soft reset. Only a reset while moving, homing or
        holding raises ALARM:3 (mc_reset). The boot alarm (homing_required) happens at power-up only."""
        self._advance()
        aborted = self._state in ("Run", "Jog", "Hold", "Home")
        self._segments.clear()
        self._held_at = None
        self._homing_until = None
        self._inbuf.clear()
        self._out.clear()
        if aborted:
            self._emit("ALARM:3\r\n", 0.0)
            self._state = "Alarm"
        self._emit(BANNER + "\r\n", 0.05)
        if self._state == "Alarm":
            self._emit("[MSG:'$H'|'$X' to unlock]\r\n", 0.05)

    def _jog_cancel(self) -> None:
        if self._state == "Jog":
            self._segments.clear()
            self._state = "Idle"

    # ---------------------------------------------------------------- line commands
    def _command(self, line: str) -> None:
        c = self.config
        if c.alarm:
            c.alarm = False
            self._alarm(1)
            return
        up = line.upper().replace(" ", "")
        if up == "$$":
            for k in sorted(c.settings):
                self._emit(f"${k}={c.settings[k]}\r\n", 0.0)
            self._reply_ok()
        elif up == "$I":
            self._emit("[VER:1.1h.20190825:]\r\n[OPT:V,15,128]\r\n", 0.0)
            self._reply_ok()
        elif up == "$H":
            self._state = "Home"
            self._segments.clear()
            self._homing_until = self._now() + c.homing_time_s
            if c.homing_time_s <= 0:
                self._advance()
        elif up == "$X":
            if self._state == "Alarm":
                self._state = "Idle"
                self._emit("[MSG:Caution: Unlocked]\r\n", 0.0)
            self._reply_ok()
        elif up.startswith("$J="):
            self._jog(line[3:])
        elif up.startswith("$"):
            self._error(3)
        elif self._state == "Alarm":
            self._error(9)
        elif up.startswith("G4"):
            # dwell: GRBL waits for the planner to empty before acknowledging
            self._reply_ok(sum(s["dur"] for s in self._segments))
        else:
            self._gcode(up)

    def _parse_axes(self, text: str) -> dict[str, float]:
        return {a: float(v) for a, v in re.findall(r"([XYZF])(-?[\d.]+)", text.upper())}

    def _in_limits(self, target: list[float]) -> bool:
        return all(lo - 1e-9 <= v <= hi + 1e-9 for v, (lo, hi) in zip(target, LIMITS))

    def _jog(self, body: str) -> None:
        up = body.upper().replace(" ", "")
        vals = self._parse_axes(up)
        if "F" not in vals:
            self._error(22)
            return
        start = list(self._segments[-1]["end"]) if self._segments else list(self._pos)
        rel = "G91" in up
        target = [start[i] + vals.get(a, 0.0) if rel else vals.get(a, start[i]) for i, a in enumerate("XYZ")]
        if "G53" not in up and not rel:
            target = [vals[a] + self.config.wco[i] if a in vals else start[i] for i, a in enumerate("XYZ")]
        if self._homed and not self._in_limits(target):
            self._error(15)
            return
        self._queue_move(target, vals["F"], jog=True)
        self._reply_ok()

    def _gcode(self, up: str) -> None:
        if up in ("G90", "G91", "G21", "G17", "G94"):
            self._absolute = up != "G91" if up in ("G90", "G91") else self._absolute
            self._reply_ok()
            return
        if not re.match(r"^(G53)?G[01]", up) and not up.startswith("G53G1") and not up.startswith("G53G0"):
            self._error(20)
            return
        vals = self._parse_axes(re.sub(r"^G53", "", up)[2:] if up.startswith("G53") else up[2:])
        start = list(self._segments[-1]["end"]) if self._segments else list(self._pos)
        machine = up.startswith("G53")
        target = []
        for i, a in enumerate("XYZ"):
            if a not in vals:
                target.append(start[i])
            elif machine:
                target.append(vals[a])
            elif self._absolute:
                target.append(vals[a] + self.config.wco[i])
            else:
                target.append(start[i] + vals[a])
        if self._homed and not self._in_limits(target):
            self._alarm(2)
            return
        feed = vals.get("F", 500.0)
        self._queue_move(target, feed)
        self._reply_ok()
