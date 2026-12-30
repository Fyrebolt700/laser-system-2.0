"""How far the fiber rises after the touch, tried out on the machine (Calibration > Fiber lift).

A TFL fiber is thinner and bends more than a Holmium fiber, so the rise that takes the bend out differs. The fiber
touches where it stands, then goes to a chosen height above the touch, and the load shows whether it still touches.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from laser_dashboard.application.probe import _fresh_load, probe
from laser_dashboard.core.touch import TouchRules

MAX_LIFT_MM = 2.0


class LiftTestError(RuntimeError):
    pass


@dataclass(frozen=True)
class LiftTry:
    lift_mm: float
    load_g: float  # against the load with the fiber free: negative = pressing on the stone
    touching: bool


@dataclass
class LiftTest:
    xy: tuple[float, float]
    z_touch: float
    baseline_g: float
    tries: list[LiftTry] = field(default_factory=list)

    def stands_here(self, pose) -> bool:
        """The fiber is still where the last try left it."""
        return pose is not None and bool(self.tries) and abs(pose.x - self.xy[0]) < 0.01 and abs(pose.y - self.xy[1]) < 0.01 \
            and abs(pose.z - self.z_touch - self.tries[-1].lift_mm) < 0.01


def touch_for_test(motion, sensor, touch, token, progress) -> LiftTest:
    """Touch where the fiber is now and stay pressed in, exactly as the touch leaves it."""
    res = probe(motion, sensor, replace(touch, backoff_mm=0.0), token, progress)
    if not res.touched:
        raise LiftTestError(f"No touch: {res.message}")
    p = motion.fresh_pose()
    if p is None:
        raise LiftTestError("No position report")
    return LiftTest((p.x, p.y), res.z_touch, res.baseline_g, [LiftTry(0.0, res.backoff_load_g - res.baseline_g, True)])


def try_lift(motion, sensor, touch, test: LiftTest, lift_mm: float, token, progress) -> LiftTry:
    """Go to `lift_mm` above the touch and read the load. Always reached going up, like after a real touch."""
    lift_mm = min(max(lift_mm, 0.0), MAX_LIFT_MM)
    steps = [test.z_touch + lift_mm]
    if lift_mm < test.tries[-1].lift_mm:
        steps.insert(0, test.z_touch)
    for z in steps:
        token.check()
        r = motion.move_to(z=z, feed=touch.feed)
        if not r.ok:
            raise LiftTestError(f"Z move failed: {r.reason}")
    token.sleep(touch.settle_s)
    load = _fresh_load(sensor, 5, touch.sample_timeout_s)
    if load is None:
        raise LiftTestError("The load cell sends no new values")
    rules = TouchRules(touch.drop_threshold_g, touch.abort_rise_g, touch.contact_min_g)
    t = LiftTry(lift_mm, load - test.baseline_g, rules.in_contact(test.baseline_g, load))
    test.tries.append(t)
    return t
