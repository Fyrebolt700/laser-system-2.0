import json
import re
from datetime import datetime

import pytest

from laser_dashboard import __version__
from laser_dashboard.application.session import Session

NAME = re.compile(r"^\d{4}-\d{2}-\d{2}_\d{4}_[0-9a-f]{6}$")


def test_start_creates_folder_manifest_and_events(tmp_path, settings):
    s = Session.start(tmp_path / "sessions", settings)
    try:
        assert NAME.match(s.path.name) and s.session_id == s.path.name
        assert (s.path / "frames").is_dir() and (s.path / "recording").is_dir()
        manifest = json.loads((s.path / "manifest.json").read_text())
        assert manifest["session_id"] == s.session_id
        assert manifest["software_version"] == __version__
        assert manifest["ended_at"] is None and manifest["stone"] is None
        assert manifest["settings"] == settings.to_dict()
        first = json.loads((s.path / "events.jsonl").read_text().splitlines()[0])
        assert first["kind"] == "session_start"
    finally:
        s.close()


def test_folder_name_uses_given_time(tmp_path, settings):
    s = Session.start(tmp_path, settings, now=datetime(2026, 12, 7, 14, 50).astimezone())
    s.close()
    assert s.path.name.startswith("2026-12-07_1450_")


def test_sessions_never_overwrite(tmp_path, settings):
    when = datetime(2026, 12, 7, 14, 50).astimezone()
    sessions = [Session.start(tmp_path, settings, now=when) for _ in range(20)]
    [s.close() for s in sessions]
    assert len({s.path for s in sessions}) == 20


def test_update_manifest_persists_and_rejects_unknown_fields(session):
    session.update_manifest(stone=27, fiber_offset=[-20.4, 2.0])
    data = json.loads((session.path / "manifest.json").read_text())
    assert data["stone"] == 27 and data["fiber_offset"] == [-20.4, 2.0]
    with pytest.raises(KeyError):
        session.update_manifest(nonsense=1)
    assert not (session.path / "manifest.json.tmp").exists()


def test_close_records_end_and_is_idempotent(tmp_path, settings):
    s = Session.start(tmp_path, settings)
    s.close()
    s.close()
    data = json.loads((s.path / "manifest.json").read_text())
    assert data["ended_at"] is not None
    kinds = [json.loads(l)["kind"] for l in (s.path / "events.jsonl").read_text().splitlines()]
    assert kinds == ["session_start", "session_end"]


def test_operator_override(tmp_path, settings):
    s = Session.start(tmp_path, settings, operator="R")
    s.close()
    assert json.loads((s.path / "manifest.json").read_text())["operator"] == "R"
