"""Stone folders: missing folders give a clear message; choosing them saves settings.json and finds the stones."""

import json

import pytest

pytest.importorskip("PySide6")

from data_paths import ALIGNER_DIR, PLAN_DIR, REFERENCE_DIR, needs_stone_info
from laser_dashboard.application import station as station_mod
from laser_dashboard.application.app_state import AppState
from laser_dashboard.application.command_bus import CommandBus
from laser_dashboard.application.context import AppContext
from laser_dashboard.application.station import Station
from laser_dashboard.config.settings import load_settings, project_root, resolve_dir


@pytest.fixture
def station(settings, session, tmp_path, monkeypatch):
    cfg = tmp_path / "settings.json"
    cfg.write_text(json.dumps({"motion": {"port": "COM7"}}))
    monkeypatch.setattr(station_mod, "find_config_path", lambda: cfg)
    st = Station(AppContext(settings, session, AppState(), CommandBus(session.events)))
    st.paths.update(reference_dir=tmp_path / "nope_photos", plan_dir=tmp_path / "nope_plans")
    yield st, cfg
    st.shutdown()


def test_defaults_use_the_bundled_aligner_and_no_sibling_folders():
    s = load_settings()
    assert resolve_dir(s.paths.aligner_dir, project_root()) == ALIGNER_DIR
    assert (ALIGNER_DIR / "aligner.py").is_file()
    assert resolve_dir(s.paths.excel_dir, project_root()) is None  # Excel is optional
    for k in ("reference_dir", "plan_dir"):
        assert ".." not in getattr(s.paths, k)


def test_missing_folders_are_reported(station):
    st, _ = station
    msgs = []
    st.message.connect(msgs.append)
    assert st.discover() == []
    assert "Plan folder not found" in st.stone_folders_problem()
    assert any("Stone folders" in m for m in msgs)


@needs_stone_info
def test_choosing_folders_saves_settings_and_finds_stones(station):
    st, cfg = station
    st.set_stone_folders(REFERENCE_DIR, PLAN_DIR)
    data = json.loads(cfg.read_text())
    assert data["motion"]["port"] == "COM7"  # other settings kept
    assert data["paths"]["plan_dir"] == PLAN_DIR.as_posix()
    assert st.stone_folders_problem() is None
    ids = {e.stone_id for e in st.entries}
    assert {"27", "2", "bego"} <= ids
    s = load_settings(cfg)
    assert resolve_dir(s.paths.reference_dir, project_root()) == REFERENCE_DIR.resolve()
