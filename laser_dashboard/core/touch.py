"""Touch detection rules (design sections 7.2 and 7.3), ported from the old `move_until_touch`.

Pure functions, so recorded force traces can be replayed in tests. Touch is a load DROP
below the baseline (sign to be confirmed on hardware, open item H5).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional, Sequence


class Baseline:
    def __init__(self, loads: Sequence[float], max_spread_g: float):
        if not loads:
            raise ValueError("no samples for the baseline")
        self.loads = list(loads)
        self.spread = max(loads) - min(loads)
        self.value = sum(loads) / len(loads)
        self.stable = self.spread <= max_spread_g


class StepDecision(str, Enum):
    CONTINUE = "continue"
    TOUCH = "touch"
    RISE = "rise"


@dataclass(frozen=True)
class TouchRules:
    drop_threshold_g: float = 1.0
    abort_rise_g: float = 3.0
    contact_min_g: float = 0.3

    def step(self, baseline: float, load: float) -> StepDecision:
        """Decision after one probing step (old: load <= baseline - drop -> touch; >= baseline + rise -> abort)."""
        if load <= baseline - self.drop_threshold_g:
            return StepDecision.TOUCH
        if load >= baseline + self.abort_rise_g:
            return StepDecision.RISE
        return StepDecision.CONTINUE

    def backoff_ok(self, baseline: float, touch_load: float, load_after: float) -> tuple[bool, str]:
        """After the back-off the fiber must still touch but be less loaded than at the touch."""
        still_touching = load_after <= baseline - self.contact_min_g
        relieved = load_after > touch_load
        if not still_touching:
            return False, "contact lost after back-off"
        if not relieved:
            return False, "load did not relax after back-off"
        return True, ""


def median(values: Sequence[float]) -> Optional[float]:
    v = sorted(values)
    if not v:
        return None
    n = len(v)
    return v[n // 2] if n % 2 else 0.5 * (v[n // 2 - 1] + v[n // 2])


def replay(trace: Sequence[float], baseline: float, rules: TouchRules) -> tuple[StepDecision, int]:
    """Replay a per-step load trace; returns the first non-CONTINUE decision and its index (or CONTINUE, len)."""
    for i, load in enumerate(trace):
        d = rules.step(baseline, load)
        if d is not StepDecision.CONTINUE:
            return d, i
    return StepDecision.CONTINUE, len(trace)
