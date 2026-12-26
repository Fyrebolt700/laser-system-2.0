"""End-to-end on the simulated bench (phases 5 to 7): per-stone camera setup, registration with the
unmodified stone_aligner, targets against the simulated truth, then a touch at a pulse.

Uses stones 27 and 2 (very different colour and shape, as recommended), and 1B (tiny, dark, textured),
24C2 (largest footprint, pale, low texture, 1 px canvas mismatch) and 29 (largest area, 78 pulses).
"""

import numpy as np
import pytest

pytestmark = pytest.mark.slow

from data_paths import ALIGNER_DIR, PLAN_DIR, REFERENCE_DIR, needs_aligner, needs_stone_info
from laser_dashboard.application import camera_setup as setup
from laser_dashboard.application.calibration_store import DEFAULT_OFFSET
from laser_dashboard.application.registration_flow import stone_result
from laser_dashboard.application.routines import CancelToken
from laser_dashboard.application.treat import TreatController
from laser_dashboard.core import calibration as calib
from laser_dashboard.core.plan import load_plan
from laser_dashboard.services.camera import CameraService
from laser_dashboard.services.motion import MotionService
from laser_dashboard.services.registration import RegistrationService
from laser_dashboard.services.sensor import SensorService
from laser_dashboard.sim.bench import make_bench


class HW:
    def __init__(self, motion, sensor, camera):
        self.motion, self.sensor, self.camera, self.recorder = motion, sensor, camera, None


def run_stone(stone_id, settings, tmp_path):
    plan = load_plan(stone_id, REFERENCE_DIR, PLAN_DIR)
    b = make_bench(speedup=25.0, homing_time_s=0.2)
    b.load_stone(plan)
    motion, sensor, camera = MotionService(settings), SensorService(settings, tmp_path / "cal"), CameraService(settings)
    assert motion.connect_transport(b.grbl)[0]
    assert motion.home().ok
    assert sensor.connect_transport(b.loadcell)[0]
    assert camera.open_capture(b.camera, "sim")[0]
    assert sensor.tare()[0]
    tok, say = CancelToken(), (lambda s: None)
    w = b.world
    try:
        # operator: crosshair on the stone, carriage a few mm above it
        assert motion.move_to(*w.cfg.stone_center, -27.0).ok
        # touches run in real time, like the load cell: sped up, the jog would overshoot between two samples
        b.grbl.config.speedup = 1.0
        surf = setup.find_surface(motion, sensor, settings.touch, DEFAULT_OFFSET, tok, say, lift_mm=2.0)
        b.grbl.config.speedup = 25.0
        assert surf.z_surface == pytest.approx(w.contact_z(*w.fiber_xy((*surf.fiber_xy, 0))), abs=0.12)
        z_focus = setup.go_to_focus_height(motion, surf.z_surface, settings.camera_setup.fiber_clearance_mm)
        w.focus_here()  # operator turns the focus ring
        geo = setup.measure_geometry(motion, camera, settings.camera_setup, surf.z_surface, tok, say)
        true_s = w.true_scale(z_focus)
        assert geo.s_ref == pytest.approx(true_s, rel=0.01)
        assert np.allclose(np.asarray(geo.g), w.true_g(), atol=0.01)
        assert geo.dsdh < 0
        cs = setup.make_camera_setting(geo, DEFAULT_OFFSET, surf.z_surface, "sim", None)

        sf, why = camera.capture_stationary(motion, z_focus - surf.z_surface)
        assert sf is not None, why
        h = sf.pose.z - surf.z_surface
        reg = RegistrationService(ALIGNER_DIR)
        out = reg.align(plan, sf.frame.image, cs.scale(h), settings.registration.scale_tolerance_pct)
        result = stone_result(plan, cs, sf.pose, h, out.M, method=out.method, grade=out.grade,
                              aligner_reliable=out.reliable, inliers=out.inliers, residual_px=out.residual_px,
                              settings=settings, notes=out.notes, offset_version="sim-truth")
        assert result.reliable, result.notes
        P2M = w.plan_to_machine(plan.transform.matrix(), plan.transform.px_per_mm)
        errs = []
        for p in plan.pulses:
            truth = P2M @ np.array([p.x_mm, -p.y_mm, 1.0])
            errs.append(np.hypot(*(np.asarray(result.camera_targets[p.pulse_id]) - truth)))
        errs = np.array(errs)

        # touch at the first pulse
        ctl = TreatController(HW(motion, sensor, camera), settings, tmp_path, plan, result, cs, sf.frame.image)
        first = ctl.run.start()
        b.grbl.config.speedup = 1.0
        visit = ctl.go_to_pulse(first, tok, say)
        b.grbl.config.speedup = 25.0
        tip = w.fiber_xy(b.grbl.position())
        truth = P2M @ np.array([plan.pulse(first).x_mm, -plan.pulse(first).y_mm, 1.0])
        tip_err = float(np.hypot(tip[0] - truth[0], tip[1] - truth[1]))
        assert visit.probe.touched
        d = ctl.check_drift(tok, say)
        ctl.close()
        return errs, tip_err, d, out
    finally:
        camera.close()
        sensor.disconnect()
        motion.disconnect()


@needs_stone_info
@needs_aligner
@pytest.mark.parametrize("stone_id", ["27", "2", "1B", "24C2", "29", "20B"])
def test_stone_flow_accuracy(stone_id, settings, tmp_path):
    errs, tip_err, drift, out = run_stone(stone_id, settings, tmp_path)
    print(f"stone {stone_id}: {out.method} {out.grade}, target error max {errs.max():.4f} mean {errs.mean():.4f} mm, "
          f"fiber tip error {tip_err:.4f} mm, drift {drift.shift_mm:.4f} mm")
    assert errs.max() < settings.accuracy.goal_mm
    assert tip_err < settings.accuracy.goal_mm
    assert drift.shift_mm < settings.registration.drift_warn_mm
