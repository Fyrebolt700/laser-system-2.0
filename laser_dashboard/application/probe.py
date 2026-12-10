"""ProbeRoutine (design 7.3): lower in small confirmed steps until the load cell feels the touch,
then back off slightly so the fiber still touches but is not bent (the old system's behaviour).

The baseline is taken with the fiber already submerged (water tank: buoyancy shifts the
load), so the caller first moves to `z_start` above the predicted surface. Every decision
uses samples received after the step finished, never the backlog.
"""

from __future__ import annotations

import time
from typing import Callable, Optional

from laser_dashboard.application.routines import CancelToken
from laser_dashboard.core.models import ProbeReason, ProbeResult, SensorSample
from laser_dashboard.core.touch import Baseline, StepDecision, TouchRules, median

Progress = Callable[[str], None]


def _fast_descent(motion, sensor, touch, rules: TouchRules, base: float, budget_mm: float, token: CancelToken,
                  progress: Progress) -> tuple[str, str]:
    """Continuous descent (GRBL jog) that checks every load-cell sample and cancels the jog at the first drop.

    Much faster than stepping (no stop, settle and 3 samples per 0.08 mm). The feed is chosen so the fiber
    moves at most half a probing step between two samples, so it presses no harder than one fine step would.
    Returns (outcome, message): outcome is "touch", "limit", "skip" (fall back to stepping), "rise", "stale"
    or "cancelled". The jog is always stopped and Idle when this returns (except "skip": nothing moved).
    """
    rate = sensor.measure_rate(1.0)
    if rate < 2.0:
        return "skip", f"sensor rate {rate:.1f} Hz too low for a continuous descent"
    feed = min(touch.fast_max_feed, touch.step_mm / 2 * rate * 60.0)
    if feed < 5.0 or budget_mm <= touch.step_mm:
        return "skip", "no room for a continuous descent"
    r = motion.jog(0.0, 0.0, -budget_mm, feed)
    if not r.ok:
        return "skip", f"jog refused ({r.error})"
    progress(f"Descending at {feed:.0f} mm/min, watching the load ({rate:.0f} samples/s)")
    t0 = time.monotonic()
    expected = budget_mm / feed * 60.0
    outcome, msg, rises = "limit", "", 0
    while True:
        if token.cancelled:
            outcome, msg = "cancelled", "Probe cancelled"
            break
        loads = sensor.wait_fresh_grams(1, timeout=touch.sample_timeout_s, skip=0)
        if not loads:
            outcome, msg = "stale", "Load cell went stale during the descent"
            break
        d = rules.step(base, loads[0])
        if d is StepDecision.TOUCH:
            outcome, msg = "touch", f"Load dropped {loads[0] - base:+.2f} g"
            break
        rises = rises + 1 if d is StepDecision.RISE else 0
        if rises >= 2:  # two samples in a row: not a single noisy one
            outcome, msg = "rise", f"Load rose {loads[0] - base:+.2f} g: something pushed up. Aborted"
            break
        elapsed = time.monotonic() - t0
        if elapsed > 0.5 and not motion.in_motion():
            break  # the jog ran its full length
        if elapsed > expected * 2 + 5:
            outcome, msg = "stale", "Descent did not finish in time"
            break
    motion.jog_cancel()  # harmless when the jog has already ended
    ok, why = motion.wait_idle(5.0)
    if not ok and outcome in ("touch", "limit"):
        outcome, msg = "stale", f"Not Idle after the descent: {why}"
    return outcome, msg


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
    if getattr(touch, "fast_approach", False):
        outcome, msg = _fast_descent(motion, sensor, touch, rules, base.value, touch.max_travel_mm, token, progress)
        if outcome == "cancelled":
            return lift(ProbeReason.CANCELLED, msg, baseline_g=base.value)
        if outcome == "rise":
            return lift(ProbeReason.ABORTED_RISE, msg, baseline_g=base.value)
        if outcome == "stale":
            return lift(ProbeReason.STALE_SENSOR, msg, baseline_g=base.value)
        if outcome in ("touch", "limit"):
            p = motion.fresh_pose()
            if p is None:
                return lift(ProbeReason.FAULT, "No position report after the descent", baseline_g=base.value)
            if outcome == "limit":
                return lift(ProbeReason.TRAVEL_LIMIT, f"No touch within {touch.max_travel_mm:.1f} mm", baseline_g=base.value)
            # Touched while moving: lift clear, then find the surface again with the fine steps.
            up = touch.fast_lift_mm
            for _ in range(3):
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
            travelled = z0 - p.z if p else 0.0
            progress(f"Contact near Z {p.z - up if p else 0:.3f}. Fine steps from Z {p.z if p else 0:.3f}")
        else:
            progress(f"Stepping down ({msg})")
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
