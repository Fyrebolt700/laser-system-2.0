"""A simulated bench: CNC, stone in a tank, fiber on a load cell, microscope (design section 11).

The ground truth here (camera geometry, fiber offset, stone pose, surface heights) is what
the dashboard has to measure. Machine XY is the camera's reference point; the fiber tip is
at machine XY + `true_offset`. Machine Z goes down (negative) towards the stone.

The dashboard's offset o (fiber position at the mark - camera position over the mark) is
therefore -true_offset; the default gives o = (-20.4, 2.0), the old system's value.
"""

from __future__ import annotations

import math
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import numpy as np

from laser_dashboard.core.plan import silhouette_stone_mask

try:
    import cv2
except ImportError:  # pragma: no cover
    cv2 = None


@dataclass
class WorldConfig:
    true_offset: tuple[float, float] = (20.4, -2.0)
    camera_rot_deg: float = 2.0  # rotation of the machine X axis in the image
    flip_y: bool = True  # machine +Y appears as image up
    lean: tuple[float, float] = (0.0, 0.0)  # mm the view moves on the stone per mm of height
    f_px: float = 925.0  # pinhole: s = f / (h + d0)
    d0_mm: float = 25.0  # camera-to-surface distance when the fiber touches
    z_stone: float = -30.0  # machine Z where the fiber touches the stone
    stone_tilt: tuple[float, float] = (0.01, -0.005)  # dz/dx, dz/dy of the stone top (mm/mm)
    z_floor: float = -33.0
    z_plate: float = -31.0
    plate_rect: tuple[float, float, float, float] = (-120.0, -60.0, -110.0, -50.0)  # x0, y0, x1, y1 (fiber XY)
    stone_center: tuple[float, float] = (-100.0, -60.0)  # machine XY of the canvas centre (camera frame)
    stone_rot_deg: float = 12.0
    k_g_per_mm: float = 20.0  # fiber contact stiffness
    buckle_g: Optional[float] = None  # contact force at which the fiber bends: pressing further adds no load
    buoyancy_g: float = 0.15
    water_depth_mm: float = 3.0
    noise_g: float = 0.02
    image_noise: float = 2.0
    blur_per_mm: float = 1.2  # Gaussian sigma (px) per mm of defocus
    ripple_s: float = 0.4
    ripple_px: float = 1.5
    live_px_per_mm_cap: float = 80.0  # canvas is resampled to at most this before warping
    crater_radius_mm: float = 0.15


class SimWorld:
    def __init__(self, grbl, config: WorldConfig | None = None):
        self.grbl = grbl
        self.cfg = config or WorldConfig()
        self.lock = threading.Lock()
        self.marks: list[tuple[float, float]] = []  # fiber XY of every simulated shot
        self.focus_h: Optional[float] = None  # camera height (above the stone) where the image is sharp
        self._last_pos = None
        self._last_move_t = 0.0
        self.canvas = None  # BGR, resampled
        self.sil = None
        self.canvas_px_per_mm = 1.0
        self.sil_centroid = (0.0, 0.0)
        self._bg = (120, 100, 80)

    # ---------------------------------------------------------------- truth
    def true_g(self) -> np.ndarray:
        r = math.radians(self.cfg.camera_rot_deg)
        R = np.array([[math.cos(r), -math.sin(r)], [math.sin(r), math.cos(r)]])
        return R @ np.diag([1.0, -1.0 if self.cfg.flip_y else 1.0])

    def true_scale(self, cam_z: float, surface_z: Optional[float] = None) -> float:
        h = cam_z - (self.cfg.z_stone if surface_z is None else surface_z)  # height above the surface seen
        return self.cfg.f_px / (h + self.cfg.d0_mm)

    def true_a(self, cam_z: float, surface_z: Optional[float] = None) -> np.ndarray:
        return self.true_g() / self.true_scale(cam_z, surface_z)

    def surface_under_camera(self, pose) -> float:
        """The plane the camera images: the stone's top plane when a stone is loaded, else what is below."""
        if self.canvas is not None:
            c = self.cfg
            dx, dy = pose[0] - c.stone_center[0], pose[1] - c.stone_center[1]
            return c.z_stone + c.stone_tilt[0] * dx + c.stone_tilt[1] * dy
        return self.contact_z(pose[0], pose[1])

    def fiber_xy(self, pose) -> tuple[float, float]:
        return (pose[0] + self.cfg.true_offset[0], pose[1] + self.cfg.true_offset[1])

    # ---------------------------------------------------------------- stone placement
    def load_stone(self, reference_jpg: Path, silhouette_png: Optional[Path], canvas_size: tuple[int, int], mm_per_px: float) -> None:
        """Place the stone photo (resized to the overlay canvas) on the bed."""
        img = cv2.imread(str(reference_jpg), cv2.IMREAD_COLOR)
        if img is None:
            raise FileNotFoundError(reference_jpg)
        w, h = canvas_size
        img = cv2.resize(img, (w, h), interpolation=cv2.INTER_AREA)
        k = 1.0 / mm_per_px
        f = min(1.0, self.cfg.live_px_per_mm_cap / k)
        if f < 1.0:
            img = cv2.resize(img, (int(w * f), int(h * f)), interpolation=cv2.INTER_AREA)
        self.canvas = img
        self.canvas_px_per_mm = k * f
        self._bg = tuple(int(v) for v in np.median(np.concatenate([img[0], img[-1], img[:, 0], img[:, -1]]), axis=0))
        if silhouette_png is not None and Path(silhouette_png).is_file():
            sil = cv2.imread(str(silhouette_png), cv2.IMREAD_UNCHANGED)
            if sil.ndim == 3:
                sil = cv2.cvtColor(sil[:, :, :3], cv2.COLOR_BGR2GRAY)
            m = silhouette_stone_mask(sil).astype(np.uint8)  # background = the colour along the border
            self.sil = cv2.resize(m, (img.shape[1], img.shape[0]), interpolation=cv2.INTER_NEAREST)
        else:
            self.sil = np.ones(img.shape[:2], np.uint8)
        ys, xs = np.nonzero(self.sil)
        self.sil_centroid = (float(xs.mean()), float(ys.mean())) if len(xs) else ((img.shape[1] - 1) / 2, (img.shape[0] - 1) / 2)
        cx, cy = int(round(self.sil_centroid[0])), int(round(self.sil_centroid[1]))
        if len(xs) and not self.sil[min(cy, self.sil.shape[0] - 1), min(cx, self.sil.shape[1] - 1)]:
            # a stone in pieces (8, 11, 31): the centroid lies in a gap, where the simulated operator's touch would
            # find no stone. Use the point deepest inside the stone, as an operator would aim at a piece.
            d = cv2.distanceTransform(self.sil, cv2.DIST_L2, 5)
            iy, ix = np.unravel_index(int(np.argmax(d)), d.shape)
            self.sil_centroid = (float(ix), float(iy))

    def canvas_to_machine(self) -> np.ndarray:
        """2x3: resampled-canvas px -> machine mm (camera frame). Canvas +y down ~ machine -y.

        The silhouette centroid (or, if it falls in a gap, the deepest stone point) is placed at `stone_center`.
        """
        k = self.canvas_px_per_mm
        r = math.radians(self.cfg.stone_rot_deg)
        R = np.array([[math.cos(r), -math.sin(r)], [math.sin(r), math.cos(r)]]) @ np.diag([1.0, -1.0]) / k
        c = np.asarray(self.sil_centroid)
        t = np.asarray(self.cfg.stone_center) - R @ c
        return np.hstack([R, t[:, None]])

    def machine_to_canvas(self) -> np.ndarray:
        M = np.vstack([self.canvas_to_machine(), [0, 0, 1]])
        return np.linalg.inv(M)[:2]

    def plan_to_machine(self, plan_transform_matrix: np.ndarray, canvas_full_px_per_mm: float) -> np.ndarray:
        """2x3 plan (x, -y) mm -> machine mm, given the plan->full-canvas matrix (for tests)."""
        f = self.canvas_px_per_mm / canvas_full_px_per_mm
        P = np.vstack([plan_transform_matrix, [0, 0, 1]])
        S = np.diag([f, f, 1.0])
        C = np.vstack([self.canvas_to_machine(), [0, 0, 1]])
        return (C @ S @ P)[:2]

    # ---------------------------------------------------------------- surface and load
    def contact_z(self, fx: float, fy: float) -> float:
        c = self.cfg
        x0, y0, x1, y1 = c.plate_rect
        if x0 <= fx <= x1 and y0 <= fy <= y1:
            return c.z_plate
        if self.canvas is not None:
            # stone region is in the camera frame; the fiber point is a camera-frame point too
            q = self.machine_to_canvas() @ np.array([fx, fy, 1.0])
            ix, iy = int(round(q[0])), int(round(q[1]))
            if 0 <= iy < self.sil.shape[0] and 0 <= ix < self.sil.shape[1] and self.sil[iy, ix]:
                dx, dy = fx - c.stone_center[0], fy - c.stone_center[1]
                return c.z_stone + c.stone_tilt[0] * dx + c.stone_tilt[1] * dy
        return c.z_floor

    def load_g(self, pose=None) -> float:
        """Calibrated load (g, tared at 0 in air); touch is a drop."""
        if pose is None:
            pose = self.grbl.position()
        fx, fy = self.fiber_xy(pose)
        zc = self.contact_z(fx, fy)
        z = pose[2]
        load = 0.0
        if z < self.cfg.z_stone + self.cfg.water_depth_mm:  # fiber tip below the water line
            load -= self.cfg.buoyancy_g
        if z < zc:
            force = self.cfg.k_g_per_mm * (zc - z)
            if self.cfg.buckle_g is not None:
                force = min(force, self.cfg.buckle_g)
            load -= force
        return load + np.random.normal(0.0, self.cfg.noise_g)

    def fire(self) -> tuple[float, float]:
        """Simulate the pedal: a crater at the fiber tip."""
        p = self.grbl.position()
        xy = self.fiber_xy(p)
        with self.lock:
            self.marks.append(xy)
        return xy

    def focus_here(self) -> None:
        p = self.grbl.position()
        self.focus_h = p[2] - self.surface_under_camera(p)

    # ---------------------------------------------------------------- camera
    def render(self, width: int = 640, height: int = 480) -> np.ndarray:
        pose = self.grbl.position()
        now = time.monotonic()
        if self._last_pos is None or max(abs(a - b) for a, b in zip(pose, self._last_pos)) > 1e-6:
            self._last_move_t = now
            self._last_pos = pose
        c = np.array([(width - 1) / 2, (height - 1) / 2])
        surf = self.surface_under_camera(pose)
        A = self.true_a(pose[2], surf)
        look = np.asarray(pose[:2]) + np.asarray(self.cfg.lean) * (pose[2] - surf)
        # ripple: a small decaying wobble after every move (water surface)
        dt = now - self._last_move_t
        shift = np.zeros(2)
        if dt < self.cfg.ripple_s:
            amp = self.cfg.ripple_px * (1 - dt / self.cfg.ripple_s)
            shift = amp * np.array([math.sin(now * 40), math.cos(now * 33)])
        if self.canvas is None:
            img = np.full((height, width, 3), self._bg, np.uint8)
        else:
            # live u -> machine m = pose + A (u + shift - c) -> canvas q
            L2M = np.hstack([A, (look - A @ (c - shift))[:, None]])
            M2C = self.machine_to_canvas()
            L2C = (np.vstack([M2C, [0, 0, 1]]) @ np.vstack([L2M, [0, 0, 1]]))[:2]
            img = cv2.warpAffine(self.canvas, L2C, (width, height), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                                 borderMode=cv2.BORDER_CONSTANT, borderValue=self._bg)
        # craters (marks): fiber XY points seen by the camera at camera position = point
        with self.lock:
            marks = list(self.marks)
        if marks:
            Ainv = np.linalg.inv(A)
            r_px = max(1, int(round(self.cfg.crater_radius_mm * self.true_scale(pose[2], surf))))
            for mx, my in marks:
                u = c + Ainv @ (np.array([mx, my]) - look) - shift
                if -20 < u[0] < width + 20 and -20 < u[1] < height + 20:
                    cv2.circle(img, (int(round(u[0])), int(round(u[1]))), r_px, (25, 25, 30), -1, lineType=cv2.LINE_AA)
        if self.focus_h is not None:
            defocus = abs((pose[2] - surf) - self.focus_h)
        else:
            defocus = 2.0
        sigma = self.cfg.blur_per_mm * defocus
        if sigma > 0.3:
            img = cv2.GaussianBlur(img, (0, 0), sigma)
        if self.cfg.image_noise > 0:
            img = np.clip(img.astype(np.int16) + np.random.normal(0, self.cfg.image_noise, img.shape).astype(np.int16), 0, 255).astype(np.uint8)
        return img
