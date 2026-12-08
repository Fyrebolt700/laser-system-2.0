"""Simulated load cell speaking firmware v2 (`LOADCELL v2 rate=..`, then `seq,micros,raw`)."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional

import numpy as np

DEFAULT_SCALE = -6.57867e-05  # g per count (manual's value)
DEFAULT_TARE = -3210433.0


@dataclass
class FakeLoadCellConfig:
    sample_hz: float = 80.0
    stale: bool = False  # stop sending
    noise_g: float = 0.0
    spikes: bool = False  # occasional +5 g spike
    legacy: bool = False  # old firmware: bare raw lines, no banner
    disconnect: bool = False
    drop_every: int = 0  # drop every n-th line (seq gaps)


class FakeLoadCell:
    """Transport-compatible simulator. `load_fn()` gives the true calibrated load in g."""

    def __init__(self, config: FakeLoadCellConfig | None = None, load_fn: Optional[Callable[[], float]] = None,
                 scale: float = DEFAULT_SCALE, tare: float = DEFAULT_TARE):
        self.config = config or FakeLoadCellConfig()
        self.load_fn = load_fn or (lambda: 0.0)
        self.scale, self.tare = scale, tare
        self._lock = threading.Lock()
        self._seq = 0
        self._t_next = time.monotonic()
        self._pending = bytearray()
        self.closed = False
        if not self.config.legacy:
            self._pending.extend(f"LOADCELL v2 rate={int(self.config.sample_hz)}\r\n".encode())

    def _generate(self) -> None:
        now = time.monotonic()
        period = 1.0 / self.config.sample_hz
        while self._t_next <= now:
            self._t_next += period
            if self.config.stale:
                continue
            g = self.load_fn()
            if self.config.noise_g:
                g += float(np.random.normal(0, self.config.noise_g))
            if self.config.spikes and self._seq % 37 == 5:
                g += 5.0
            raw = int(round(self.tare + g / self.scale))
            seq = self._seq
            self._seq += 1
            if self.config.drop_every and seq % self.config.drop_every == 0 and seq:
                continue
            if self.config.legacy:
                self._pending.extend(f"{raw}\r\n".encode())
            else:
                self._pending.extend(f"{seq},{int(now * 1e6) & 0xFFFFFFFF},{raw}\r\n".encode())
        if now - self._t_next > 1.0:  # stalled for a long time: do not burst
            self._t_next = now

    def write(self, data: bytes) -> None:
        if self.config.disconnect or self.closed:
            raise OSError("simulated sensor port disconnected")

    def read(self, timeout: float) -> bytes:
        deadline = time.monotonic() + timeout
        while True:
            if self.config.disconnect or self.closed:
                raise OSError("simulated sensor port disconnected")
            with self._lock:
                self._generate()
                if self._pending:
                    out = bytes(self._pending)
                    self._pending.clear()
                    return out
            if time.monotonic() >= deadline:
                return b""
            time.sleep(0.002)

    def close(self) -> None:
        self.closed = True
