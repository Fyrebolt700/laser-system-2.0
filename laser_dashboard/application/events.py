"""Append-only session event log (events.jsonl): every command, state change and fault.

One JSON object per line, flushed per line. Thread-safe, because services will log from
their own threads. Timestamps are monotonic (for ordering and durations) plus wall clock.
"""

from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, IO, Optional


class EventKind(str, Enum):
    SESSION_START = "session_start"
    SESSION_END = "session_end"
    COMMAND = "command"
    COMMAND_DONE = "command_done"
    STATE_CHANGE = "state_change"
    FAULT = "fault"
    UI = "ui"
    NOTE = "note"


@dataclass(frozen=True)
class Event:
    seq: int
    t_monotonic: float
    wall: str
    kind: str
    data: dict[str, Any] = field(default_factory=dict)

    def to_json(self) -> str:
        return json.dumps(
            {"seq": self.seq, "t": self.t_monotonic, "wall": self.wall, "kind": self.kind, "data": self.data},
            default=str,
            separators=(",", ":"),
        )


class EventLog:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()
        self._seq = 0
        self._fh: Optional[IO[str]] = open(path, "a", encoding="utf-8")

    def append(self, kind: "EventKind | str", **data: Any) -> Event:
        kind_value = kind.value if isinstance(kind, EventKind) else str(kind)
        with self._lock:
            if self._fh is None:
                raise ValueError("EventLog is closed")
            self._seq += 1
            event = Event(
                seq=self._seq,
                t_monotonic=time.monotonic(),
                wall=datetime.now().astimezone().isoformat(timespec="milliseconds"),
                kind=kind_value,
                data=data,
            )
            self._fh.write(event.to_json() + "\n")
            self._fh.flush()
        return event

    @property
    def closed(self) -> bool:
        return self._fh is None

    def close(self) -> None:
        with self._lock:
            if self._fh is not None:
                self._fh.close()
                self._fh = None
