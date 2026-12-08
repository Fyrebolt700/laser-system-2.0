"""Camera access (design sections 7.4 and 7.5). Plain Python threads, no Qt.

A capture object is anything with the cv2.VideoCapture `read()`, `isOpened()` and
`release()` methods, so the simulator's FakeCamera plugs in unchanged.
"""

from __future__ import annotations

import sys
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Optional

import cv2
import numpy as np


@dataclass(frozen=True)
class CameraInfo:
    index: int
    name: str
    backend: int


def platform_backend() -> int:
    if sys.platform.startswith("win"):
        return cv2.CAP_DSHOW
    if sys.platform == "darwin":
        return cv2.CAP_AVFOUNDATION
    return cv2.CAP_ANY


def list_cameras() -> list[CameraInfo]:
    """Cameras by name (cv2-enumerate-cameras), for the platform backend. Empty if enumeration is unavailable."""
    try:
        from cv2_enumerate_cameras import enumerate_cameras
    except ImportError:
        return []
    backend = platform_backend()
    try:
        return [CameraInfo(c.index, c.name, backend) for c in enumerate_cameras(backend)]
    except Exception:  # noqa: BLE001 - enumeration failure is not fatal
        return []


def open_capture(index: int, width: int, height: int, fps: Optional[float] = None) -> Any:
    cap = cv2.VideoCapture(index, platform_backend())
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
    if fps:
        cap.set(cv2.CAP_PROP_FPS, fps)
    return cap


class FrameGrabber:
    """Reads frames continuously on its own thread and keeps only the newest one."""

    def __init__(self, capture: Any, on_frame: Optional[Callable[[int, float, np.ndarray], None]] = None,
                 on_lost: Optional[Callable[[str], None]] = None):
        self.cap = capture
        self._on_frame = on_frame or (lambda i, t, f: None)
        self._on_lost = on_lost or (lambda why: None)
        self._cond = threading.Condition()
        self.frame: Optional[np.ndarray] = None
        self.frame_id = 0
        self.t_frame = 0.0
        self.failures = 0
        self.lost = False
        self.fps = 0.0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="frame-grabber", daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        last = time.monotonic()
        while not self._stop.is_set():
            try:
                ok, img = self.cap.read()
            except Exception:  # noqa: BLE001
                ok, img = False, None
            if not ok or img is None:
                self.failures += 1
                if self.failures >= 20 and not self.lost:
                    self.lost = True
                    self._on_lost("camera stopped delivering frames")
                time.sleep(0.02)
                continue
            self.failures = 0
            if self.lost:
                self.lost = False
            now = time.monotonic()
            dt, last = now - last, now
            if 0 < dt < 2:
                self.fps = 0.9 * self.fps + 0.1 / dt if self.fps else 1.0 / dt
            with self._cond:
                self.frame = img
                self.frame_id += 1
                self.t_frame = now
                fid = self.frame_id
                self._cond.notify_all()
            self._on_frame(fid, now, img)

    def latest(self) -> tuple[int, float, Optional[np.ndarray]]:
        with self._cond:
            return self.frame_id, self.t_frame, self.frame

    def wait_newer_than(self, t: float, timeout: float) -> tuple[int, float, Optional[np.ndarray]]:
        """The first frame whose capture time is after t (discards buffered frames)."""
        deadline = time.monotonic() + timeout
        with self._cond:
            while self.t_frame <= t:
                left = deadline - time.monotonic()
                if left <= 0:
                    return 0, 0.0, None
                self._cond.wait(left)
            return self.frame_id, self.t_frame, self.frame

    def close(self) -> None:
        self._stop.set()
        self._thread.join(timeout=2.0)
        try:
            self.cap.release()
        except Exception:  # noqa: BLE001
            pass


class SegmentWriter:
    """MJPG AVI written in fixed-length segments, so a crash loses at most one segment."""

    def __init__(self, folder, size: tuple[int, int], fps: float, segment_s: float, prefix: str = "session"):
        from pathlib import Path

        self.folder = Path(folder)
        self.size, self.fps, self.segment_s, self.prefix = size, max(fps, 1.0), segment_s, prefix
        self.writer = None
        self.segment = 0
        self.t_segment = 0.0
        self.frames_total = 0
        self.files: list[str] = []
        self.error: Optional[str] = None

    def _open_next(self) -> None:
        if self.writer is not None:
            self.writer.release()
        self.segment += 1
        path = self.folder / f"{self.prefix}_{self.segment:03d}.avi"
        self.writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), self.fps, self.size)
        if not self.writer.isOpened():
            self.error = f"cannot write {path.name}"
            self.writer = None
            return
        self.files.append(path.name)
        self.t_segment = time.monotonic()

    def write(self, img: np.ndarray) -> int:
        if self.writer is None or time.monotonic() - self.t_segment >= self.segment_s:
            self._open_next()
            if self.writer is None:
                return self.frames_total
        if (img.shape[1], img.shape[0]) != self.size:
            img = cv2.resize(img, self.size)
        self.writer.write(img)
        self.frames_total += 1
        return self.frames_total

    def close(self) -> None:
        if self.writer is not None:
            self.writer.release()
            self.writer = None


def save_png(path, img: np.ndarray) -> bool:
    return bool(cv2.imwrite(str(path), img))


def load_image(path) -> Optional[np.ndarray]:
    return cv2.imread(str(path), cv2.IMREAD_COLOR)


def put_text(img: np.ndarray, text: str, org=(10, 30), scale: float = 0.8) -> np.ndarray:
    out = img.copy()
    cv2.putText(out, text, org, cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 0, 0), 4, cv2.LINE_AA)
    cv2.putText(out, text, org, cv2.FONT_HERSHEY_SIMPLEX, scale, (255, 255, 255), 2, cv2.LINE_AA)
    return out
