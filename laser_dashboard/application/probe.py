"""ProbeRoutine (design 7.3): lower in small confirmed steps until the load cell feels the touch,
then back off slightly so the fiber still touches but is not bent (the old system's behaviour).

The baseline is taken with the fiber already submerged (water tank: buoyancy shifts the
load), so the caller first moves to `z_start` above the predicted surface. Every decision
uses samples received after the step finished, never the backlog.
"""

from __future__ import annotations

from typing import Callable, Optional

from laser_dashboard.application.routines import CancelToken
from laser_dashboard.core.models import ProbeReason, ProbeResult, SensorSample
from laser_dashboard.core.touch import Baseline, StepDecision, TouchRules, median

Progress = Callable[[str], None]


def _fresh_load(sensor, n: int, timeout: float) -> Optional[float]:
    loads = sensor.wait_fresh_grams(n, timeout=timeout, skip=1)
    return median(loads) if loads else None


def probe(motion, sensor, touch, token: CancelToken, progress: Progress = lambda s: None,
          z_start: Optional[float] = None) -> ProbeResult:
    """Probe down from z_start (or the current Z). On anything but a touch, lifts back to the start."""
    ok, why = motion.ready_for_motion()
    if not ok:
        return ProbeResult(False, ProbeReason.NOT_READY, message=why)
    if not sensor.connected or not sensor.fresh():
        return ProbeResult(False, ProbeReason.NOT_READY, message="Load cell not connected or stale")
    latest = sensor.latest()
    if latest is None or latest.grams is None:
        return ProbeResult(False, ProbeReason.NOT_READY, message="Load cell not tared")

    if z_start is not None:
        progress(f"Moving to probe start Z {z_start:.3f}")
        r = motion.move_to(z=z_start, feed=motion.s.z_feed)
        if not r.ok:
            return ProbeResult(False, ProbeReason.FAULT, message=f"Move to probe start failed: {r.reason}")
    start = motion.fresh_pose()
    if start is None:
        return ProbeResult(False, ProbeReason.FAULT, message="No position report")
    z0 = start.z
    rules = TouchRules(touch.drop_threshold_g, touch.abort_rise_g, touch.contact_min_g)
    trace: list[SensorSample] = []

    def lift(reason: ProbeReason, msg: str, **extra) -> ProbeResult:
        motion.move_to(z=z0, feed=motion.s.z_feed)
        return ProbeResult(False, reason, force_trace=tuple(trace), message=msg, **extra)

    token.sleep(touch.settle_s)
    loads = sensor.wait_fresh_grams(touch.baseline_samples, timeout=touch.sample_timeout_s + touch.baseline_samples)
    if not loads:
        return ProbeResult(False, ProbeReason.STALE_SENSOR, message="No fresh samples for the baseline")
    base = Baseline(loads, touch.baseline_max_spread_g)
    if not base.stable:
        return ProbeResult(False, ProbeReason.NOT_READY, baseline_g=base.value,
                           message=f"Baseline not stable ({base.spread:.2f} g spread). Wait for the water to settle")
    progress(f"Baseline {base.value:.2f} g. Stepping down")

    step_timeout = max(5.0, touch.step_mm / max(touch.feed, 1) * 60 * 4 + 2)
    travelled = 0.0
    touch_load: Optional[float] = None
    z_touch: Optional[float] = None
    while travelled < touch.max_travel_mm - 1e-9:
        if token.cancelled:
            return lift(ProbeReason.CANCELLED, "Probe cancelled", baseline_g=base.value)
        r = motion.step_z(-touch.step_mm, touch.feed, step_timeout)
        if not r.ok:
            return lift(ProbeReason.FAULT, f"Step failed: {r.reason}", baseline_g=base.value)
        travelled += touch.step_mm
        token.sleep(touch.settle_s)
        load = _fresh_load(sensor, 3, touch.sample_timeout_s)
        if load is None:
            return lift(ProbeReason.STALE_SENSOR, "Load cell went stale during the probe", baseline_g=base.value)
        latest = sensor.latest()
        if latest is not None:
            trace.append(latest)
        d = rules.step(base.value, load)
        if d is StepDecision.RISE:
            return lift(ProbeReason.ABORTED_RISE, f"Load rose {load - base.value:+.2f} g: something pushed up. Aborted",
                        baseline_g=base.value)
        if d is StepDecision.TOUCH:
            touch_load = load
            p = motion.fresh_pose()
            z_touch = p.z if p else z0 - travelled
            break
        progress(f"Z {z0 - travelled:.3f}  load {load:.2f} g")
    if z_touch is None:
        return lift(ProbeReason.TRAVEL_LIMIT, f"No touch within {touch.max_travel_mm:.1f} mm", baseline_g=base.value)

    # back off so the fiber is not bent but still touches; if contact is lost, go back down by half the back-off
    backoff = touch.backoff_mm
    after: Optional[float] = None
    for attempt in range(3):
        rise = backoff if attempt == 0 else -backoff / 2
        r = motion.step_z(rise, touch.feed, step_timeout)
        if not r.ok:
            return lift(ProbeReason.FAULT, f"Back-off failed: {r.reason}", baseline_g=base.value)
        token.sleep(touch.settle_s)
        after = _fresh_load(sensor, 3, touch.sample_timeout_s)
        if after is None:
            return lift(ProbeReason.STALE_SENSOR, "Load cell went stale after the back-off", baseline_g=base.value)
        good, why = rules.backoff_ok(base.value, touch_load, after)
        if good:
            p = motion.fresh_pose()
            return ProbeResult(True, ProbeReason.TOUCHED, z_touch=z_touch, z_final=p.z if p else None,
                               baseline_g=base.value, touch_load_g=touch_load, backoff_load_g=after,
                               force_trace=tuple(trace), message=f"Touched at Z {z_touch:.3f}")
        if why.startswith("load did not relax"):
            break
    return lift(ProbeReason.CONTACT_LOST, "Touched, but could not hold light contact after the back-off",
                baseline_g=base.value, touch_load_g=touch_load, backoff_load_g=after)
