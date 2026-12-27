"""ProbeRoutine (design 7.3): lower until the load cell feels the touch, then rise a little, still touching.

After the touch the fiber is pressed in and bent, so it rises by `touch.backoff_mm` (0.2 mm). The load must still
show contact: if not, it goes back down in small steps until it does. It is left there, ready to fire.

The descent is one continuous GRBL jog that checks every load-cell sample, at a feed that moves the fiber at
most one probing step (`step_mm`) between two samples. Every decision uses samples received after the
baseline, never the backlog.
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
BACKOFF_STEP_MM = 0.05  # steps back down when the rise after the touch lost the contact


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
                  progress: Progress, fast_mm: float = 0.0) -> _Descent:
    """Continuous descent (GRBL jog) that checks every load-cell sample and cancels the jog at the first drop.

    The feed moves the fiber at most one probing step (`step_mm`) between two samples, so it presses no
    harder than the stepping probe did. The first `fast_mm` (well above the predicted surface) may go faster
    than `touch.fast_max_feed`, up to the Z feed, but still at most one step per sample; the rest goes at the
    capped feed. Both parts are queued as two jogs, so there is no stop between them. The jog is stopped and
    Idle when this returns (except "skip": nothing moved).
    """
    rate = _sample_rate(sensor)
    if rate < 2.0:
        return _Descent("skip", f"sensor rate {rate:.1f} Hz too low for a continuous descent")
    per_sample = touch.step_mm * rate * 60.0  # feed that moves one step between two samples
    feed = min(touch.fast_max_feed, per_sample)
    if feed < 5.0 or budget_mm <= touch.step_mm:
        return _Descent("skip", "no room for a continuous descent")
    fast_feed = max(feed, min(motion.s.z_feed, per_sample))
    fast_mm = min(max(fast_mm, 0.0), budget_mm) if fast_feed > feed * 1.05 else 0.0
    segments = [(d, f) for d, f in ((fast_mm, fast_feed), (budget_mm - fast_mm, feed)) if d > 1e-4]
    for i, (d, f) in enumerate(segments):
        r = motion.jog(0.0, 0.0, -d, f)
        if not r.ok:
            if i == 0:
                return _Descent("skip", f"jog refused ({r.error})")
            motion.jog_cancel()
            motion.wait_idle(5.0)
            return _Descent("stale", f"Second part of the descent refused ({r.error})")
    feed_text = f"{fast_feed:.0f} then {feed:.0f}" if len(segments) > 1 else f"{segments[0][1]:.0f}"
    progress(f"Descending at {feed_text} mm/min, watching the load ({rate:.0f} samples/s)")
    t0 = time.monotonic()
    expected = sum(d / f * 60.0 for d, f in segments)
    res, rises = _Descent("limit", overshoot_mm=max(f for _, f in segments) / 60.0 / rate), 0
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


def _lift_step(touch) -> float:
    return max(touch.fast_lift_mm, 2 * touch.step_mm)


def _lift_until_free(motion, sensor, touch, free_g: float, z_ceiling: float, up: float, step_timeout: float,
                     token: CancelToken) -> tuple[Optional[ProbeReason], str]:
    """Lift in short moves until the load is back near `free_g` (not touching), never far above z_ceiling.

    Returns (None, "") once free, else the failure reason and message (the fiber is left where it is).
    """
    p = motion.fresh_pose()
    if p is None:
        return ProbeReason.FAULT, "No position report"
    for _ in range(max(1, math.ceil((z_ceiling - p.z) / up))):
        r = motion.step_z(up, touch.feed, step_timeout)
        if not r.ok:
            return ProbeReason.FAULT, f"Lift off the stone failed: {r.reason}"
        token.sleep(touch.settle_s)
        load = _fresh_load(sensor, 3, touch.sample_timeout_s)
        if load is None:
            return ProbeReason.STALE_SENSOR, "Load cell went stale while lifting off the stone"
        if load > free_g - touch.contact_min_g:
            return None, ""
    return ProbeReason.FAULT, "Still loaded after lifting off: check the fiber"


def _stable_baseline(sensor, touch, token: CancelToken, tries: int = 3) -> tuple[Optional[Baseline], str]:
    base = None
    for _ in range(tries):
        token.sleep(touch.settle_s)
        loads = sensor.wait_fresh_grams(touch.baseline_samples, timeout=touch.sample_timeout_s + touch.baseline_samples)
        if not loads:
            return None, "No fresh samples for the baseline"
        base = Baseline(loads, touch.baseline_max_spread_g)
        if base.stable:
            return base, ""
    return None, f"Baseline not stable ({base.spread:.2f} g spread). Wait for the water to settle"


@dataclass
class Approach:
    ok: bool
    message: str = ""
    free_load_g: Optional[float] = None  # load with the fiber clear of the stone (reference for the probe)
    contact: bool = False  # touched before z_target: the surface is higher than expected


def approach(motion, sensor, touch, z_target: float, token: CancelToken,
             progress: Progress = lambda s: None) -> Approach:
    """Lower the fiber to z_target while watching the load, never blind.

    Must start with the fiber clear of the stone (the safe travel height): the load there is the free
    reference. The descent is the probe's continuous one (at most one probing step between two samples), so
    a surface higher than predicted is felt before the fiber bends. On contact the fiber is lifted just
    clear and left there (above z_target); the probe then starts from there.
    """
    ok, why = motion.ready_for_motion()
    if not ok:
        return Approach(False, why)
    if not sensor.connected or not sensor.fresh():
        return Approach(False, "Load cell not connected or stale")
    start = motion.fresh_pose()
    if start is None:
        return Approach(False, "No position report")
    z0 = start.z
    if z_target >= z0 - 1e-6:  # going up (or nowhere): nothing to hit
        r = motion.move_to(z=z_target, feed=motion.s.z_feed)
        if not r.ok:
            return Approach(False, f"Move failed: {r.reason}")
    base, why = _stable_baseline(sensor, touch, token)
    if base is None:
        return Approach(False, why)
    if z_target >= z0 - 1e-6:
        return Approach(True, free_load_g=base.value)

    rules = TouchRules(touch.drop_threshold_g, touch.abort_rise_g, touch.contact_min_g)
    step_timeout = max(5.0, touch.step_mm / max(touch.feed, 1) * 60 * 4 + 2)
    budget = z0 - z_target
    progress(f"Lowering to Z {z_target:.3f}, watching the load")
    dsc = _fast_descent(motion, sensor, touch, rules, base.value, budget, token, progress)
    if dsc.outcome == "skip":
        # no continuous descent possible: confirmed probing-size steps, checking the load after each
        dsc = _Descent("limit")
        while True:
            p = motion.fresh_pose()
            if p is None:
                return Approach(False, "No position report")
            left = p.z - z_target
            if left <= 1e-4:
                break
            token.check()
            r = motion.step_z(-min(touch.step_mm, left), touch.feed, step_timeout)
            if not r.ok:
                return Approach(False, f"Step failed: {r.reason}")
            token.sleep(touch.settle_s)
            load = _fresh_load(sensor, 3, touch.sample_timeout_s)
            if load is None:
                dsc = _Descent("stale", "Load cell went stale while lowering")
                break
            d = rules.step(base.value, load)
            if d is not StepDecision.CONTINUE:
                dsc = _Descent("touch" if d is StepDecision.TOUCH else "rise",
                               f"Load {'dropped' if d is StepDecision.TOUCH else 'rose'} {load - base.value:+.2f} g")
                break
    if dsc.outcome == "limit":
        p = motion.fresh_pose()
        if p is None or abs(p.z - z_target) > 0.01:
            r = motion.move_to(z=z_target, feed=touch.feed)  # the jog stops a hair short at most
            if not r.ok:
                return Approach(False, f"Move failed: {r.reason}")
        return Approach(True, free_load_g=base.value)
    if dsc.outcome == "touch":
        p = motion.fresh_pose()
        z_hit = p.z if p is not None else float("nan")
        reason, why = _lift_until_free(motion, sensor, touch, base.value, z0, _lift_step(touch), step_timeout, token)
        if reason is not None:
            return Approach(False, f"Touched the stone at Z {z_hit:.3f} while lowering, then: {why}")
        return Approach(True, f"Touched the stone at Z {z_hit:.3f}, {z_hit - z_target:.2f} mm above the expected "
                              f"start height: probing from just above it", free_load_g=base.value, contact=True)
    motion.move_to(z=z0, feed=motion.s.z_feed)  # rise, stale, cancelled: back to the safe height
    if dsc.outcome == "cancelled":
        token.check()
    return Approach(False, dsc.message or "Lowering stopped")


def probe(motion, sensor, touch, token: CancelToken, progress: Progress = lambda s: None,
          z_start: Optional[float] = None, free_load_g: Optional[float] = None,
          max_travel_mm: Optional[float] = None, fast_until_z: Optional[float] = None) -> ProbeResult:
    """Lower from z_start (or the current Z) until the fiber touches, then rise by touch.backoff_mm, still in contact.

    On anything but a touch, lifts back to the start. `max_travel_mm` is how far below the start to search
    (default `touch.max_travel_mm`). Down to `fast_until_z` the descent may go faster (see `_fast_descent`):
    the treatment starts from the travel height, well above the predicted surface.

    `free_load_g` is the load measured with the fiber clear of the stone. With it, a baseline that is already a
    touch lower (the fiber was touching where the probe started) is recognised: the fiber is lifted clear
    first, instead of probing on from a baseline that hides the touch.
    """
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
    travel = touch.max_travel_mm if max_travel_mm is None else max_travel_mm

    def lift(reason: ProbeReason, msg: str, **extra) -> ProbeResult:
        motion.move_to(z=z0, feed=motion.s.z_feed)
        return ProbeResult(False, reason, force_trace=tuple(trace), message=msg, **extra)

    step_timeout = max(5.0, touch.step_mm / max(touch.feed, 1) * 60 * 4 + 2)

    def baseline_failed(why: str) -> ProbeResult:
        stale = why.startswith("No fresh")
        return ProbeResult(False, ProbeReason.STALE_SENSOR if stale else ProbeReason.NOT_READY, message=why)

    base, why = _stable_baseline(sensor, touch, token)
    if base is None:
        return baseline_failed(why)
    if free_load_g is not None and base.value <= free_load_g - rules.drop_threshold_g:
        # Already touching: every later drop would be measured from a load that hides the touch. Lift clear,
        # then start again from there.
        progress(f"Fiber already touching ({base.value - free_load_g:+.2f} g from the free load): lifting clear")
        reason, why = _lift_until_free(motion, sensor, touch, free_load_g, z0 + touch.max_travel_mm,
                                       _lift_step(touch), step_timeout, token)
        if reason is not None:
            return ProbeResult(False, reason, baseline_g=base.value, message=f"Touching at the start, then: {why}")
        start = motion.fresh_pose()
        if start is None:
            return ProbeResult(False, ProbeReason.FAULT, message="No position report")
        z0 = start.z  # the new start: lift() must not take the fiber back down into the stone
        base, why = _stable_baseline(sensor, touch, token)
        if base is None:
            return baseline_failed(why)
        if base.value <= free_load_g - rules.drop_threshold_g:
            return ProbeResult(False, ProbeReason.FAULT, baseline_g=base.value,
                               message="Load still low after lifting clear: check the fiber and tare")
    progress(f"Baseline {base.value:.2f} g. Lowering until the fiber touches")

    touch_load: Optional[float] = None
    held: Optional[float] = None
    z_touch: Optional[float] = None
    if touch.fast_approach:
        for _ in range(3):  # a ripple can look like a touch: then the descent goes on
            p = motion.fresh_pose()
            if p is None:
                return lift(ProbeReason.FAULT, "No position report", baseline_g=base.value)
            left = travel - (z0 - p.z)
            if left <= touch.step_mm:
                break
            fast_mm = p.z - fast_until_z if fast_until_z is not None else 0.0
            dsc = _fast_descent(motion, sensor, touch, rules, base.value, left, token, progress, fast_mm)
            if dsc.outcome == "skip":
                progress(f"Stepping down ({dsc.message})")
                break
            if dsc.outcome == "cancelled":
                return lift(ProbeReason.CANCELLED, dsc.message, baseline_g=base.value)
            if dsc.outcome == "rise":
                return lift(ProbeReason.ABORTED_RISE, dsc.message, baseline_g=base.value)
            if dsc.outcome == "stale":
                return lift(ProbeReason.STALE_SENSOR, dsc.message, baseline_g=base.value)
            if dsc.outcome == "limit":
                return lift(ProbeReason.TRAVEL_LIMIT, f"No touch within {travel:.1f} mm", baseline_g=base.value)
            # Touched while moving and stopped. Confirm with fresh samples that the fiber is on the stone.
            loads = sensor.wait_fresh_grams(2, timeout=touch.sample_timeout_s, skip=0)
            if not loads:
                return lift(ProbeReason.STALE_SENSOR, "Load cell went stale after the touch", baseline_g=base.value)
            load = median(loads)
            if load <= base.value - touch.contact_min_g:
                p = motion.fresh_pose()
                if p is None:
                    return lift(ProbeReason.FAULT, "No position report after the touch", baseline_g=base.value)
                z_touch, touch_load, held = p.z, dsc.load, load
                break
            progress(f"Load back to {load - base.value:+.2f} g after the stop (a ripple?): lowering on")
    if z_touch is None:
        # Fine steps: no continuous descent was possible (or it could not confirm the touch).
        p = motion.fresh_pose()
        if p is None:
            return lift(ProbeReason.FAULT, "No position report", baseline_g=base.value)
        travelled = z0 - p.z
        while travelled < travel - 1e-9:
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
                touch_load = held = load
                p = motion.fresh_pose()
                z_touch = p.z if p else z0 - travelled
                break
            progress(f"Z {z0 - travelled:.3f}  load {load:.2f} g")
    if z_touch is None:
        return lift(ProbeReason.TRAVEL_LIMIT, f"No touch within {travel:.1f} mm", baseline_g=base.value)

    def touching(z_final: float, load: float) -> ProbeResult:
        up = z_final - z_touch
        return ProbeResult(True, ProbeReason.TOUCHED, z_touch=z_touch, z_final=z_final, baseline_g=base.value,
                           touch_load_g=touch_load, backoff_load_g=load, force_trace=tuple(trace),
                           message=f"Touching the stone at Z {z_final:.3f} ({load - base.value:+.2f} g"
                                   + (f", {up:.2f} mm up from the touch)" if up > 0.001 else ")"))

    if touch.backoff_mm <= 0:
        return touching(z_touch, held)

    # The load cell answers late, so the fiber is pressed in and bends (2026-12-26: about 8 g at every pulse, where
    # it buckles). Rise by backoff_mm. If that is too far and the contact is gone, go back down in small steps, at
    # most to where the touch was felt.
    down = min(BACKOFF_STEP_MM, touch.backoff_mm)
    rise = touch.backoff_mm
    while True:
        if token.cancelled:
            return lift(ProbeReason.CANCELLED, "Probe cancelled", baseline_g=base.value)
        r = motion.step_z(rise, touch.feed, step_timeout)
        if not r.ok:
            return lift(ProbeReason.FAULT, f"Rising after the touch failed: {r.reason}", baseline_g=base.value)
        token.sleep(touch.settle_s)
        after = _fresh_load(sensor, 3, touch.sample_timeout_s)
        if after is None:
            return lift(ProbeReason.STALE_SENSOR, "Load cell went stale after the touch", baseline_g=base.value)
        p = motion.fresh_pose()
        if p is None:
            return lift(ProbeReason.FAULT, "No position report after the touch", baseline_g=base.value)
        if rules.in_contact(base.value, after):
            return touching(p.z, after)
        left = p.z - z_touch
        if left <= 0.002:
            return lift(ProbeReason.CONTACT_LOST, "Touched, but the contact was gone after rising and coming back down",
                        baseline_g=base.value, touch_load_g=touch_load, backoff_load_g=after)
        rise = -min(down, left)
