"""Fake microscope with the cv2.VideoCapture read() API, rendering the SimWorld from the CNC pose."""

from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np


@dataclass
class FakeCameraConfig:
    width: int = 640
    height: int = 480
    fps: float = 15.0
    stall: bool = False  # stop delivering frames
    disconnect: bool = False  # raise a lost-camera error


class FakeCamera:
    def __init__(self, config: FakeCameraConfig | None = None, world=None):
        self.config = config or FakeCameraConfig()
        self.world = world
        self._last = 0.0
        self._open = True

    def isOpened(self) -> bool:
        return self._open and not self.config.disconnect

    def read(self):
        c = self.config
        if c.disconnect or not self._open:
            return False, None
        wait = self._last + 1.0 / c.fps - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self._last = time.monotonic()
        if c.stall:
            time.sleep(0.2)
            return False, None
        if self.world is None:
            img = np.random.default_rng().integers(0, 255, (c.height, c.width, 3), dtype=np.uint8)
        else:
            img = self.world.render(c.width, c.height)
        return True, img

    def release(self) -> None:
        self._open = False
