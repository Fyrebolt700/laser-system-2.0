"""Builds a complete simulated bench: CNC, load cell and microscope sharing one SimWorld.

Used by `--sim` and by the integration tests. The stone photo is placed with a known pose,
so registration accuracy can be measured against the truth.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from laser_dashboard.sim.fake_camera import FakeCamera, FakeCameraConfig
from laser_dashboard.sim.fake_grbl import FakeGrbl, FakeGrblConfig
from laser_dashboard.sim.fake_loadcell import FakeLoadCell, FakeLoadCellConfig
from laser_dashboard.sim.world import SimWorld, WorldConfig


@dataclass
class SimBench:
    grbl: FakeGrbl
    world: SimWorld
    loadcell: FakeLoadCell
    camera: FakeCamera
    recorder_camera: FakeCamera
    notes: list[str] = field(default_factory=list)

    def load_stone(self, plan) -> None:
        """Place a StonePlan's reference photo on the bed (silhouette defines where the fiber can touch)."""
        files = plan.files
        if plan.mode == "bego" or not files.get("reference") or not Path(files["reference"]).is_file():
            self.notes.append(f"{plan.stone_id}: no reference photo, simulated bed is plain")
            self.world.canvas = None
            return
        import cv2

        ov = cv2.imread(str(files["overlay"]), cv2.IMREAD_UNCHANGED)
        size = (ov.shape[1], ov.shape[0]) if ov is not None else None
        if size is None:
            return
        self.world.load_stone(files["reference"], files.get("silhouette"), size, 1.0 / plan.transform.px_per_mm)


def make_bench(world_config: Optional[WorldConfig] = None, speedup: float = 4.0, homing_time_s: float = 1.0) -> SimBench:
    grbl = FakeGrbl(FakeGrblConfig(speedup=speedup, homing_time_s=homing_time_s))
    world = SimWorld(grbl, world_config)
    lc = FakeLoadCell(FakeLoadCellConfig(sample_hz=80), load_fn=world.load_g)
    cam = FakeCamera(FakeCameraConfig(), world)
    rec = FakeCamera(FakeCameraConfig(fps=15), None)
    return SimBench(grbl, world, lc, cam, rec)
