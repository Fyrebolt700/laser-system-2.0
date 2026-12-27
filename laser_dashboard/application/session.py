"""Session record (design section 8). One folder per run, never overwritten.

Phase 0 creates the folder, `manifest.json`, `events.jsonl` and the empty `frames/` and
`recording/` folders. Later phases add plan_pulses.csv, registration.json, pulse_log.csv
and sensor.csv in the same folder.
"""

from __future__ import annotations

import json
import os
import platform
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from laser_dashboard import COMMIT, __version__
from laser_dashboard.application.events import EventKind, EventLog
from laser_dashboard.config.settings import Settings

MANIFEST_NAME = "manifest.json"
EVENTS_NAME = "events.jsonl"
MANIFEST_SCHEMA_VERSION = 1


class Session:
    def __init__(self, session_id: str, path: Path, events: EventLog, manifest: dict[str, Any]):
        self.session_id = session_id
        self.path = path
        self.events = events
        self._manifest = manifest
        self._closed = False

    @classmethod
    def start(
        cls,
        sessions_root: Path,
        settings: Settings,
        *,
        operator: Optional[str] = None,
        now: Optional[datetime] = None,
    ) -> "Session":
        """Create a new session folder. Raises if it cannot be created; never reuses an existing folder."""
        now = now or datetime.now().astimezone()
        sessions_root.mkdir(parents=True, exist_ok=True)
        stamp = now.strftime("%Y-%m-%d_%H%M")
        for _ in range(10):
            run_id = uuid.uuid4().hex[:6]
            folder = sessions_root / f"{stamp}_{run_id}"
            try:
                folder.mkdir()
            except FileExistsError:
                continue
            break
        else:  # pragma: no cover - 10 collisions of a random id
            raise RuntimeError("Could not allocate a unique session folder")

        (folder / "frames").mkdir()
        (folder / "recording").mkdir()
        manifest: dict[str, Any] = {
            "schema_version": MANIFEST_SCHEMA_VERSION,
            "session_id": folder.name,
            "run_id": run_id,
            "software_version": __version__,
            "software_commit": COMMIT,
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "started_at": now.isoformat(timespec="seconds"),
            "started_monotonic": time.monotonic(),
            "ended_at": None,
            "operator": settings.session.operator if operator is None else operator,
            "stone": None,
            "settings": settings.to_dict(),
            "grbl_settings_dump": None,
            "calibration_versions": {},
            "fiber_offset": None,
            "registration": None,
        }
        events = EventLog(folder / EVENTS_NAME)
        session = cls(folder.name, folder, events, manifest)
        session._write_manifest()
        events.append(EventKind.SESSION_START, session_id=folder.name, software_version=__version__, software_commit=COMMIT)
        return session

    @property
    def manifest(self) -> dict[str, Any]:
        return dict(self._manifest)

    def update_manifest(self, **fields: Any) -> None:
        """Replace top-level manifest fields (e.g. stone=..., registration=...) and rewrite the file atomically."""
        unknown = [k for k in fields if k not in self._manifest]
        if unknown:
            raise KeyError(f"Unknown manifest field(s): {unknown}")
        self._manifest.update(fields)
        self._write_manifest()

    def close(self) -> None:
        """Record the end time and close the event log. Safe to call more than once."""
        if self._closed:
            return
        self._closed = True
        ended = datetime.now().astimezone().isoformat(timespec="seconds")
        self.events.append(EventKind.SESSION_END, session_id=self.session_id)
        self._manifest["ended_at"] = ended
        self._write_manifest()
        self.events.close()

    def _write_manifest(self) -> None:
        target = self.path / MANIFEST_NAME
        tmp = self.path / (MANIFEST_NAME + ".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self._manifest, fh, indent=2, default=str)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, target)
