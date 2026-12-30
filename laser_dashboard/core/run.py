"""Pulse-run bookkeeping (design section 6.5): which pulse is current, what is done, skipped or revisited.

Pure and deterministic. Motion, touch and logging happen in the application layer; this
only decides where Next / Previous / Skip / Go to # lead and what each pulse's outcome is.
Firing order is pulse_id.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Iterable, Optional


class Outcome(str, Enum):
    PENDING = "pending"
    DONE = "done"
    SKIPPED = "skipped"


@dataclass
class PulseRecord:
    pulse_id: int
    outcome: Outcome = Outcome.PENDING
    visits: int = 0
    revisits: int = 0
    fired_again: int = 0
    note: str = ""
    ink: bool = False  # marked done while ink mode was on


@dataclass
class PulseRun:
    pulse_ids: list[int]
    records: dict[int, PulseRecord] = field(default_factory=dict)
    current: Optional[int] = None
    active: Optional[frozenset[int]] = None  # only these pulses are visited (one laser setting); None = all

    @classmethod
    def create(cls, pulse_ids: Iterable[int]) -> "PulseRun":
        ids = sorted(set(pulse_ids))
        return cls(ids, {i: PulseRecord(i) for i in ids}, None)

    # ---------------------------------------------------------------- queries
    def index(self, pulse_id: int) -> int:
        return self.pulse_ids.index(pulse_id)

    def counts(self) -> dict[str, int]:
        out = {o.value: 0 for o in Outcome}
        for r in self.records.values():
            out[r.outcome.value] += 1
        return out

    @property
    def finished(self) -> bool:
        return all(r.outcome is not Outcome.PENDING for r in self.records.values())

    def is_active(self, pulse_id: int) -> bool:
        return self.active is None or pulse_id in self.active

    def pending(self, active_only: bool = True) -> list[int]:
        return [i for i in self.pulse_ids if self.records[i].outcome is Outcome.PENDING
                and (self.is_active(i) or not active_only)]

    def first_pending(self) -> Optional[int]:
        return next(iter(self.pending()), None)

    def next_pending_after(self, pulse_id: Optional[int]) -> Optional[int]:
        start = -1 if pulse_id is None else self.index(pulse_id)
        for i in self.pulse_ids[start + 1:]:
            if self.is_active(i) and self.records[i].outcome is Outcome.PENDING:
                return i
        return self.first_pending()  # wrap round to anything left (e.g. skipped earlier, then un-skipped)

    # ---------------------------------------------------------------- navigation
    def start(self) -> Optional[int]:
        """Start / Restart: the first pending pulse (or the first pulse if all are finished)."""
        first = self.first_pending()
        self.current = first if first is not None else next((i for i in self.pulse_ids if self.is_active(i)), None)
        return self._visit(self.current)

    def set_active(self, pulse_ids: Optional[Iterable[int]]) -> Optional[int]:
        """Visit only these pulses from now on (None = all). A current pulse outside them is left as it is
        (still pending) and the first pending pulse inside them becomes current."""
        self.active = None if pulse_ids is None else frozenset(pulse_ids)
        if self.current is None or not self.is_active(self.current):
            self.current = self._visit(self.first_pending())
        return self.current

    def goto(self, pulse_id: int) -> int:
        if pulse_id not in self.records:
            raise KeyError(f"no pulse {pulse_id}")
        self.current = pulse_id
        return self._visit(pulse_id)

    def previous(self) -> Optional[int]:
        """The pulse before the current one, done or not (confirmed: Previous moves to done pulses)."""
        if self.current is None:
            return None
        before = [i for i in self.pulse_ids[:self.index(self.current)] if self.is_active(i)]
        if not before:
            return None
        self.current = before[-1]
        return self._visit(self.current)

    def complete_and_next(self, fired_again: bool = False) -> Optional[int]:
        """Mark the current pulse done (operator pressed Next) and move to the next pending pulse."""
        if self.current is None:
            return None
        rec = self.records[self.current]
        if rec.outcome is Outcome.DONE and fired_again:
            rec.fired_again += 1
        rec.outcome = Outcome.DONE
        nxt = self.next_pending_after(self.current)
        self.current = nxt
        return self._visit(nxt)

    def skip_and_next(self) -> Optional[int]:
        if self.current is None:
            return None
        rec = self.records[self.current]
        if rec.outcome is Outcome.PENDING:
            rec.outcome = Outcome.SKIPPED
        nxt = self.next_pending_after(self.current)
        self.current = nxt
        return self._visit(nxt)

    def unskip(self, pulse_id: int) -> None:
        rec = self.records[pulse_id]
        if rec.outcome is Outcome.SKIPPED:
            rec.outcome = Outcome.PENDING

    def _visit(self, pulse_id: Optional[int]) -> Optional[int]:
        if pulse_id is None:
            return None
        rec = self.records[pulse_id]
        rec.visits += 1
        if rec.outcome is not Outcome.PENDING:
            rec.revisits += 1
        return pulse_id

    def changed_settings(self, previous_settings, current_settings) -> bool:
        return previous_settings is not None and previous_settings != current_settings

    # ---------------------------------------------------------------- persistence (Resume)
    def to_dict(self) -> dict:
        return {"current": self.current,
                "records": {str(i): {"outcome": r.outcome.value, "visits": r.visits, "revisits": r.revisits,
                                     "fired_again": r.fired_again, "note": r.note, "ink": r.ink} for i, r in self.records.items()}}

    @classmethod
    def from_dict(cls, data: dict, pulse_ids: Iterable[int]) -> "PulseRun":
        run = cls.create(pulse_ids)
        for k, v in data.get("records", {}).items():
            i = int(k)
            if i in run.records:
                r = run.records[i]
                r.outcome = Outcome(v.get("outcome", "pending"))
                r.visits, r.revisits = int(v.get("visits", 0)), int(v.get("revisits", 0))
                r.fired_again, r.note = int(v.get("fired_again", 0)), str(v.get("note", ""))
                r.ink = bool(v.get("ink", False))
        run.current = data.get("current")
        return run
