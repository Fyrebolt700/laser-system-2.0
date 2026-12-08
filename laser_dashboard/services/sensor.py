"""SensorService (design section 7.2): continuous, timestamped, stale-aware force data, tare and scale."""

from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, Signal

from laser_dashboard.core.models import SensorSample
from laser_dashboard.drivers.loadcell import LoadCellDriver, median
from laser_dashboard.drivers.transport import SerialTransport, Transport

SCALE_FILE = "loadcell_scale.json"


class SensorService(QObject):
    sampleReceived = Signal(object)  # SensorSample, throttled for the UI
    eventRaised = Signal(str, object)
    connectionChanged = Signal(bool)

    def __init__(self, settings, calibration_dir: Path, parent: QObject | None = None):
        super().__init__(parent)
        self.s = settings.sensor
        self.calibration_dir = Path(calibration_dir)
        self.driver: Optional[LoadCellDriver] = None
        self.scale, self.scale_source = self._load_scale()
        self._last_emit = 0.0
        self.sample_sink = None  # callable(SensorSample) for the session's sensor.csv

    # ------------------------------------------------------------------ scale persistence
    def _load_scale(self) -> tuple[float, str]:
        p = self.calibration_dir / SCALE_FILE
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            return float(data["scale_g_per_count"]), f"saved {data.get('date', '')}"
        except (OSError, ValueError, KeyError):
            return self.s.default_scale_g_per_count, "default (not calibrated on this machine)"

    def save_scale(self, scale: float, known_g: float) -> None:
        self.calibration_dir.mkdir(parents=True, exist_ok=True)
        (self.calibration_dir / SCALE_FILE).write_text(json.dumps(
            {"scale_g_per_count": scale, "known_weight_g": known_g, "date": datetime.now().isoformat(timespec="seconds")}, indent=2))
        self.scale, self.scale_source = scale, "saved now"
        if self.driver:
            self.driver.scale = scale

    # ------------------------------------------------------------------ connection
    @property
    def connected(self) -> bool:
        return self.driver is not None and not self.driver.lost

    def connect_transport(self, transport: Transport, banner_timeout: float = 3.0) -> tuple[bool, str]:
        self.disconnect()
        drv = LoadCellDriver(transport, scale_g_per_count=self.scale, on_sample=self._on_sample,
                             on_event=lambda k, d: self.eventRaised.emit(k, d))
        banner = drv.wait_banner(banner_timeout)
        if banner is None:
            fresh = drv.wait_fresh(3, timeout=1.5, skip=0)
            if not fresh or not drv.legacy:
                drv.close()
                return False, "No load-cell banner or samples: this port is not the load cell"
            banner = "legacy firmware (no banner): update to load_sensor_v2"
        self.driver = drv
        self.connectionChanged.emit(True)
        return True, banner

    def connect_port(self, port: str) -> tuple[bool, str]:
        try:
            t = SerialTransport(port, self.s.baud)
        except Exception as exc:  # noqa: BLE001
            return False, f"Cannot open {port}: {exc}"
        return self.connect_transport(t)

    def disconnect(self) -> None:
        if self.driver is not None:
            self.driver.close()
            self.driver = None
            self.connectionChanged.emit(False)

    def _on_sample(self, s: SensorSample) -> None:
        if self.sample_sink is not None:
            self.sample_sink(s)
        now = time.monotonic()
        if now - self._last_emit >= 0.05:
            self._last_emit = now
            self.sampleReceived.emit(s)

    # ------------------------------------------------------------------ queries (any thread)
    def latest(self) -> Optional[SensorSample]:
        return self.driver.latest() if self.driver else None

    def fresh(self) -> bool:
        s = self.latest()
        return s is not None and time.monotonic() - s.t_monotonic <= self.s.stale_after_s

    def wait_fresh_grams(self, n: int = 1, timeout: float = 2.0, skip: int = 1) -> Optional[list[float]]:
        if not self.driver:
            return None
        got = self.driver.wait_fresh(n, timeout, skip)
        if got is None or any(s.grams is None for s in got):
            return None
        return [s.grams for s in got]

    def recent(self, seconds: float) -> list[SensorSample]:
        if not self.driver:
            return []
        t0 = time.monotonic() - seconds
        return [s for s in list(self.driver.samples) if s.t_monotonic >= t0]

    def measure_rate(self, window_s: float = 1.0) -> float:
        return self.driver.measure_rate(window_s) if self.driver else 0.0

    # ------------------------------------------------------------------ tare and weight calibration
    def tare(self) -> tuple[bool, str]:
        if not self.driver:
            return False, "Load cell not connected"
        got = self.driver.wait_fresh(max(self.s.tare_min_samples, 5), timeout=3.0, skip=1)
        if not got:
            return False, "No fresh samples for the tare"
        raws = [s.raw for s in got]
        spread_g = abs((max(raws) - min(raws)) * self.scale)
        if spread_g > self.s.tare_max_spread_g:
            return False, f"Baseline too noisy to tare ({spread_g:.2f} g spread, limit {self.s.tare_max_spread_g:.2f} g)"
        self.driver.set_tare(median(raws))
        return True, f"Tared at raw {median(raws):.0f} (spread {spread_g:.2f} g)"

    def calibrate_weight(self, known_g: float, samples: int = 20) -> tuple[bool, str]:
        """Call with the known weight resting on the load cell (after a tare without it)."""
        if not self.driver or self.driver.tare_raw is None:
            return False, "Tare first, without the weight"
        got = self.driver.wait_fresh(samples, timeout=samples / 2 + 3, skip=2)
        if not got:
            return False, "No fresh samples"
        raw = median([s.raw for s in got]) - self.driver.tare_raw
        if abs(raw) < 10:
            return False, "No change in reading: is the weight on the load cell?"
        scale = known_g / raw
        self.save_scale(scale, known_g)
        return True, f"Scale {scale:.4e} g/count saved"
