"""ProbeRoutine (design 7.3): lower in small confirmed steps until the load cell feels the touch,
then back off slightly so the fiber still touches but is not bent (the old system's behaviour).

The baseline is taken with the fiber already submerged (water tank: buoyancy shifts the
load), so the caller first moves to `z_start` above the predicted surface. Every decision
uses samples received after the step finished, never the backlog.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Callable, Optional

from laser_dashboard.application.routines import CancelToken
from laser_dashboard.core.models import ProbeReason, ProbeResult, SensorSample
from laser_dashboard.core.touch import Baseline, StepDecision, TouchRules, median

Progress = Callable[[str], None]


def _sample_rate(sensor) -> float:
    """Samples per second from the timestamps of the last second (no waiting; the old version slept 1 s)."""
    rs = sensor.recent(1.0)
    if len(rs) >= 3 and rs[-1].t_monotonic > rs[0].t_monotonic:
        return (len(rs) - 1) / (rs[-1].t_monotonic - rs[0].t_monotonic)
    return sensor.measure_rate(0.5)


@dataclass
class _Descent:
    outcome: str  # "touch", "limit", "skip" (fall back to stepping), "rise", "stale", "cancelled"
    message: str = ""
    load: Optional[float] = None  # the sample that showed the touch
    overshoot_mm: float = 0.0  # how far the fiber can travel between two samples at this feed


def _fast_descent(motion, sensor, touch, rules: TouchRules, base: float, budget_mm: float, token: CancelToken,
                  progress: Progress) -> _Descent:
    """Continuous descent (GRBL jog) that checks every load-cell sample and cancels the jog at the first drop.

    The feed moves the fiber at most one probing step (`step_mm`) between two samples, so it presses no
    harder than the stepping probe did, without stopping, settling and averaging at every 0.08 mm. The jog
    is stopped and Idle when this returns (except "skip": nothing moved).
    """
    rate = _sample_rate(sensor)
    if rate < 2.0:
        return _Descent("skip", f"sensor rate {rate:.1f} Hz too low for a continuous descent")
    feed = min(touch.fast_max_feed, touch.step_mm * rate * 60.0)
    if feed < 5.0 or budget_mm <= touch.step_mm:
        return _Descent("skip", "no room for a continuous descent")
    r = motion.jog(0.0, 0.0, -budget_mm, feed)
    if not r.ok:
        return _Descent("skip", f"jog refused ({r.error})")
    progress(f"Descending at {feed:.0f} mm/min, watching the load ({rate:.0f} samples/s)")
    t0 = time.monotonic()
    expected = budget_mm / feed * 60.0
    res, rises = _Descent("limit", overshoot_mm=feed / 60.0 / rate), 0
    while True:
        if token.cancelled:
            res.outcome, res.message = "cancelled", "Probe cancelled"
            break
        loads = sensor.wait_fresh_grams(1, timeout=touch.sample_timeout_s, skip=0)
        if not loads:
            res.outcome, res.message = "stale", "Load cell went stale during the descent"
            break
        d = rules.step(base, loads[0])
        if d is StepDecision.TOUCH:
            res.outcome, res.message, res.load = "touch", f"Load dropped {loads[0] - base:+.2f} g", loads[0]
            break
        rises = rises + 1 if d is StepDecision.RISE else 0
        if rises >= 2:  # two samples in a row: not a single noisy one
            res.outcome, res.message = "rise", f"Load rose {loads[0] - base:+.2f} g: something pushed up. Aborted"
            break
        elapsed = time.monotonic() - t0
        if elapsed > 0.3 and not motion.in_motion():
            break  # the jog ran its full length
        if elapsed > expected * 2 + 5:
            res.outcome, res.message = "stale", "Descent did not finish in time"
            break
    motion.jog_cancel()  # harmless when the jog has already ended
    ok, why = motion.wait_idle(5.0)
    if not ok and res.outcome in ("touch", "limit"):
        res.outcome, res.message = "stale", f"Not Idle after the descent: {why}"
    return res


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
    if touch.fast_approach:
        dsc = _fast_descent(motion, sensor, touch, rules, base.value, touch.max_travel_mm, token, progress)
        if dsc.outcome == "cancelled":
            return lift(ProbeReason.CANCELLED, dsc.message, baseline_g=base.value)
        if dsc.outcome == "rise":
            return lift(ProbeReason.ABORTED_RISE, dsc.message, baseline_g=base.value)
        if dsc.outcome == "stale":
            return lift(ProbeReason.STALE_SENSOR, dsc.message, baseline_g=base.value)
        if dsc.outcome == "limit":
            return lift(ProbeReason.TRAVEL_LIMIT, f"No touch within {touch.max_travel_mm:.1f} mm", baseline_g=base.value)
        if dsc.outcome == "touch":
            # Touched while moving. Where the jog stopped is not where contact began (sensor lag and
            # deceleration carry it further), so lift just clear and find the surface with the fine steps.
            # The lift is short, so this costs only a few steps.
            up = max(touch.fast_lift_mm, 2 * touch.step_mm, 3 * dsc.overshoot_mm)
            p = motion.fresh_pose()
            if p is None:
                return lift(ProbeReason.FAULT, "No position report after the descent", baseline_g=base.value)
            # Lift in short moves until the load is free, never above the start height.
            for _ in range(max(1, math.ceil((z0 - p.z) / up))):
                r = motion.step_z(up, touch.feed, step_timeout)
                if not r.ok:
                    return lift(ProbeReason.FAULT, f"Lift after the descent failed: {r.reason}", baseline_g=base.value)
                token.sleep(touch.settle_s)
                load = _fresh_load(sensor, 3, touch.sample_timeout_s)
                if load is None:
                    return lift(ProbeReason.STALE_SENSOR, "Load cell went stale after the descent", baseline_g=base.value)
                if load > base.value - touch.contact_min_g:
                    break  # free again
            else:
                return lift(ProbeReason.FAULT, "Still loaded after lifting off: check the fiber", baseline_g=base.value)
            p = motion.fresh_pose()
            if p is None:
                return lift(ProbeReason.FAULT, "No position report after the descent", baseline_g=base.value)
            travelled = z0 - p.z
            progress(f"Contact near Z {p.z - up:.3f}. Fine steps from Z {p.z:.3f}")
        else:
            progress(f"Stepping down ({dsc.message})")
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
