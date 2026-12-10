"""CameraService (microscope, design 7.4) and RecorderService (secondary camera, design 7.5)."""

from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Optional

import numpy as np
from PySide6.QtCore import QObject, Signal

from laser_dashboard.core.calibration import motion_difference
from laser_dashboard.core.models import Frame, StationaryFrame
from laser_dashboard.drivers import camera as cam


def list_camera_devices() -> list[tuple[int, str]]:
    """(index, name) of every camera the platform backend sees (DirectShow on Windows)."""
    return [(c.index, c.name) for c in cam.list_cameras()]


class CameraService(QObject):
    frameReady = Signal(object)  # Frame (throttled for the UI)
    eventRaised = Signal(str, object)
    connectionChanged = Signal(bool)

    def __init__(self, settings, parent: QObject | None = None):
        super().__init__(parent)
        self.s = settings.microscope
        self.cs = settings.camera_setup
        self.grabber: Optional[cam.FrameGrabber] = None
        self.name = ""
        self.offline_frame: Optional[np.ndarray] = None  # "Load frame from file" (Register only)
        self._last_emit = 0.0

    @property
    def connected(self) -> bool:
        return self.grabber is not None and not self.grabber.lost

    def open_capture(self, capture: Any, name: str = "") -> tuple[bool, str]:
        self.close()
        if not capture.isOpened():
            return False, f"Camera {name or ''} could not be opened"
        self.grabber = cam.FrameGrabber(capture, on_frame=self._on_frame, on_lost=lambda why: self.eventRaised.emit("fault", {"code": "camera-lost", "text": why}))
        fid, t, img = self.grabber.wait_newer_than(0.0, 5.0)
        if img is None:
            self.close()
            return False, "Camera is not delivering frames"
        h, w = img.shape[:2]
        if (w, h) != (self.s.width, self.s.height):
            self.close()
            return False, f"Camera delivers {w} x {h}, expected {self.s.width} x {self.s.height}"
        self.name = name
        self.connectionChanged.emit(True)
        return True, f"{name or 'camera'} streaming {w} x {h}"

    def open_index(self, index: int, name: str = "") -> tuple[bool, str]:
        return self.open_capture(cam.open_capture(index, self.s.width, self.s.height), name or f"index {index}")

    def close(self) -> None:
        if self.grabber is not None:
            self.grabber.close()
            self.grabber = None
            self.connectionChanged.emit(False)

    def _on_frame(self, fid: int, t: float, img: np.ndarray) -> None:
        now = time.monotonic()
        if now - self._last_emit >= 1 / 20:
            self._last_emit = now
            self.frameReady.emit(Frame(fid, t, img.shape[1], img.shape[0], img))

    def latest(self) -> Optional[Frame]:
        if self.offline_frame is not None:
            img = self.offline_frame
            return Frame(0, time.monotonic(), img.shape[1], img.shape[0], img)
        if not self.grabber:
            return None
        fid, t, img = self.grabber.latest()
        return None if img is None else Frame(fid, t, img.shape[1], img.shape[0], img)

    def capture_stationary(self, motion, height_mm: Optional[float] = None) -> tuple[Optional[StationaryFrame], str]:
        """Idle and settled, poses agree, and the image still (ripples), using only frames taken after Idle."""
        if self.offline_frame is not None:
            p = motion.pose() if motion is not None else None
            from laser_dashboard.core.models import Pose
            pose = p or Pose(0.0, 0.0, 0.0)
            img = self.offline_frame
            return StationaryFrame(Frame(0, time.monotonic(), img.shape[1], img.shape[0], img), pose, pose, height_mm), ""
        if not self.connected:
            return None, "Microscope not connected"
        if motion.in_motion():
            return None, "Stage is moving"
        pose_before = motion.fresh_pose()
        if pose_before is None:
            return None, "No position report"
        t_idle = time.monotonic()
        time.sleep(motion.s.settle_s)
        deadline = t_idle + self.cs.still_timeout_s
        prev = None
        diffs: list[float] = []
        while time.monotonic() < deadline:
            fid, t, img = self.grabber.wait_newer_than(max(t_idle, self.grabber.t_frame), 2.0)
            if img is None:
                return None, "No new frame from the microscope"
            d = motion_difference(prev, img) if prev is not None else None
            if d is not None:
                diffs.append(d)
            if d is not None and d <= self.cs.image_still_threshold:
                pose_after = motion.fresh_pose()
                if pose_after is None or max(abs(a - b) for a, b in zip(pose_before.as_tuple(), pose_after.as_tuple())) > 0.002:
                    return None, "Stage moved during capture"
                return StationaryFrame(Frame(fid, t, img.shape[1], img.shape[0], img), pose_before, pose_after, height_mm), ""
            prev = img
        last = f"; movement {min(diffs):.2f} at best, limit {self.cs.image_still_threshold:.2f}" if diffs else ""
        return None, (f"Image not still within {self.cs.still_timeout_s:.0f} s (ripples or vibration{last}). "
                      "Wait and retry; if it never settles, raise camera_setup.image_still_threshold in settings.json")

    def save_snapshot(self, folder: Path, name: str, img: Optional[np.ndarray] = None) -> Optional[Path]:
        if img is None:
            f = self.latest()
            if f is None:
                return None
            img = f.image
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / name
        return path if cam.save_png(path, img) else None


class RecorderService(QObject):
    """Records the whole session from the secondary camera, in segments, with pulse id burnt in."""

    eventRaised = Signal(str, object)
    stateChanged = Signal(bool, str)

    def __init__(self, settings, parent: QObject | None = None):
        super().__init__(parent)
        self.s = settings.recorder
        self.grabber: Optional[cam.FrameGrabber] = None
        self.writer: Optional[cam.SegmentWriter] = None
        self.label = ""  # e.g. "pulse 12 (12/24)"
        self.preview: Optional[np.ndarray] = None
        self.frame_index = 0

    @property
    def recording(self) -> bool:
        return self.writer is not None and self.grabber is not None and not self.grabber.lost

    def start(self, capture: Any, folder: Path) -> tuple[bool, str]:
        self.stop()
        if not capture.isOpened():
            return False, "Recording camera could not be opened"
        folder.mkdir(parents=True, exist_ok=True)
        self.writer = cam.SegmentWriter(folder, (self.s.width, self.s.height), 30.0, self.s.segment_seconds)
        self.grabber = cam.FrameGrabber(capture, on_frame=self._on_frame,
                                        on_lost=lambda why: self.eventRaised.emit("warning", {"code": "recorder-lost", "text": why}))
        self.stateChanged.emit(True, "recording")
        return True, f"Recording to {folder}"

    def start_index(self, index: int, folder: Path) -> tuple[bool, str]:
        return self.start(cam.open_capture(index, self.s.width, self.s.height, 30), folder)

    def _on_frame(self, fid: int, t: float, img: np.ndarray) -> None:
        if self.writer is None:
            return
        stamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        out = cam.put_text(img, f"{stamp}  {self.label}")
        self.frame_index = self.writer.write(out)
        self.preview = img
        if self.writer.error:
            self.eventRaised.emit("warning", {"code": "recorder-write", "text": self.writer.error})

    def stop(self) -> None:
        if self.grabber is not None:
            self.grabber.close()
            self.grabber = None
        if self.writer is not None:
            self.writer.close()
            self.writer = None
            self.stateChanged.emit(False, "stopped")

    def health(self) -> tuple[bool, str]:
        if not self.recording:
            return False, "not recording"
        return True, f"{self.writer.frames_total} frames, {self.grabber.fps:.0f} fps, {len(self.writer.files)} segment(s)"
