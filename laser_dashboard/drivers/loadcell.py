"""Load-cell driver (design section 7.2). Plain Python thread, no Qt.

Reads `LOADCELL v2 rate=<Hz>` banners and `seq,micros,raw` lines (and, for the old
firmware, bare `raw` lines). Keeps the partial-line tail like the old `_pull_lines`, so a
half-received number is never parsed. Every sample is timestamped on arrival; decisions
use only samples received after the caller asked (`wait_fresh`), never the backlog.
"""

from __future__ import annotations

import collections
import math
import re
import threading
import time
from typing import Callable, Optional

from laser_dashboard.core.models import SensorSample
from laser_dashboard.drivers.transport import Transport

_BANNER_RE = re.compile(r"^LOADCELL\s+v(\d+)\s+rate=(\d+)")


class LoadCellDriver:
    def __init__(
        self,
        transport: Transport,
        *,
        scale_g_per_count: float,
        tare_raw: Optional[float] = None,
        on_sample: Optional[Callable[[SensorSample], None]] = None,
        on_event: Optional[Callable[[str, dict], None]] = None,
        clock: Callable[[], float] = time.monotonic,
        buffer_size: int = 4000,
    ):
        self._t = transport
        self.scale = scale_g_per_count
        self.tare_raw = tare_raw
        self._on_sample = on_sample or (lambda s: None)
        self._on_event = on_event or (lambda k, d: None)
        self._clock = clock
        self._buf = bytearray()
        self._cond = threading.Condition()
        self.samples: collections.deque[SensorSample] = collections.deque(maxlen=buffer_size)
        self._count = 0
        self._host_seq = 0
        self._last_seq: Optional[int] = None
        self.dropped = 0
        self.banner: Optional[str] = None
        self.banner_rate: Optional[int] = None
        self.legacy = False  # old firmware (bare raw lines)
        self.lost = False
        self.bad_lines = 0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="loadcell-reader", daemon=True)
        self._thread.start()

    def grams(self, raw: float) -> Optional[float]:
        if self.tare_raw is None:
            return None
        return (raw - self.tare_raw) * self.scale

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                data = self._t.read(0.05)
            except Exception as exc:  # noqa: BLE001 - port vanished
                self.lost = True
                if self._stop.is_set():  # closing on purpose
                    return
                self._on_event("fault", {"code": "sensor-lost", "text": f"Load cell connection lost: {exc}"})
                with self._cond:
                    self._cond.notify_all()
                return
            if not data:
                continue
            self._buf.extend(data)
            while True:
                i = self._buf.find(b"\n")
                if i < 0:
                    break
                line = bytes(self._buf[:i]).decode(errors="ignore").strip()
                del self._buf[: i + 1]
                if line:
                    self._ingest(line)
            if len(self._buf) > 256:  # garbage (wrong baud rate)
                self._buf.clear()

    def _ingest(self, line: str) -> None:
        m = _BANNER_RE.match(line)
        if m:
            with self._cond:
                self.banner = line
                self.banner_rate = int(m[2])
                self._cond.notify_all()
            return
        parts = line.split(",")
        try:
            if len(parts) == 3:
                seq, raw = int(parts[0]), int(parts[2])
            elif len(parts) == 1:
                self.legacy = True
                raw_f = float(parts[0])
                if not math.isfinite(raw_f):
                    raise ValueError
                raw, seq = int(raw_f), self._host_seq
            else:
                raise ValueError
        except ValueError:
            self.bad_lines += 1
            return
        self._host_seq += 1
        if self._last_seq is not None and seq > self._last_seq + 1:
            self.dropped += seq - self._last_seq - 1
        if self._last_seq is not None and seq < self._last_seq:  # firmware restarted
            self._on_event("message", {"line": "load cell sequence restarted"})
        self._last_seq = seq
        g = self.grams(raw)
        sample = SensorSample(seq=max(seq, 0), t_monotonic=self._clock(), raw=raw, grams=g)
        with self._cond:
            self.samples.append(sample)
            self._count += 1
            self._cond.notify_all()
        self._on_sample(sample)

    # ------------------------------------------------------------------ queries
    def latest(self) -> Optional[SensorSample]:
        with self._cond:
            return self.samples[-1] if self.samples else None

    def wait_banner(self, timeout: float) -> Optional[str]:
        deadline = self._clock() + timeout
        with self._cond:
            while self.banner is None and not self.lost:
                left = deadline - self._clock()
                if left <= 0:
                    return None
                self._cond.wait(left)
            return self.banner

    def wait_fresh(self, n: int = 1, timeout: float = 2.0, skip: int = 1) -> Optional[list[SensorSample]]:
        """n samples that all arrived after this call; `skip` more are discarded first (old read_fresh_loads)."""
        deadline = self._clock() + timeout
        with self._cond:
            start = self._count
            while self._count - start < n + skip:
                if self.lost:
                    return None
                left = deadline - self._clock()
                if left <= 0:
                    return None
                self._cond.wait(left)
            new = self._count - start
            items = list(self.samples)[-new:]
        return items[skip: skip + n]

    def measure_rate(self, window_s: float = 1.0) -> float:
        with self._cond:
            start = self._count
        t0 = self._clock()
        time.sleep(window_s)
        with self._cond:
            n = self._count - start
        return n / max(self._clock() - t0, 1e-6)

    def set_tare(self, tare_raw: Optional[float]) -> None:
        self.tare_raw = tare_raw

    def close(self) -> None:
        self._stop.set()
        try:
            self._t.close()
        finally:
            self._thread.join(timeout=1.0)


def median(values: list[float]) -> float:
    v = sorted(values)
    n = len(v)
    return v[n // 2] if n % 2 else 0.5 * (v[n // 2 - 1] + v[n // 2])
