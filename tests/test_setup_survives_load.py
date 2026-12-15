"""Fix from the 2026-12-15 bench test: Capture said "Do the per-stone camera setup first" right after the
camera setup was saved without error. Loading a stone (Stone tab > Load, also re-loading the same stone)
always threw the camera setting away, so a setup done before pressing Load was silently lost.
"""

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication

from data_paths import PLAN_DIR, REFERENCE_DIR, needs_stone_info
from laser_dashboard.application.app_state import AppState
from laser_dashboard.application.command_bus import CommandBus
from laser_dashboard.application.context import AppContext
from laser_dashboard.application.station import Station
from laser_dashboard.core.models import CameraSetting


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def station(qapp, settings, session, tmp_path):
    ctx = AppContext(settings, session, AppState(), CommandBus(session.events))
    st = Station(ctx, sim=True)
    st.store.root = tmp_path / "calibration"
    st.paths.update(reference_dir=REFERENCE_DIR, plan_dir=PLAN_DIR)
    st.offset_version = st.store.save_offset(st.offset, [], 0.0, note="test")
    said = []
    st.message.connect(said.append)
    st.said = said
    yield st
    st.shutdown()


def _cs(st):
    return CameraSetting(g=((1, 0), (0, -1)), s_ref=30.0, h_ref=0.25, dsdh=0.0, offset=st.offset, z_surface=-27.4)


def _stones(st, n):
    st.discover()
    ids = [e.stone_id for e in st.entries if e.treatable]
    if len(ids) < n:
        pytest.skip(f"need {n} treatable stones")
    return ids[:n]


@needs_stone_info
def test_setup_done_before_load_is_kept(station):
    st = station
    (sid,) = _stones(st, 1)
    st.cs, st.setup_stone = st.store.save_camera_setting("none", _cs(st)), ""  # measured with no stone loaded
    st.load_stone(sid)
    assert st.cs is not None and st.cs.version.startswith(f"camera_{sid}_")
    assert st.ctx.state.snapshot.camera_setup_done
    assert st.store.latest_camera_setting(sid) is not None  # Reuse finds it under the stone's name


@needs_stone_info
def test_reloading_the_same_stone_keeps_the_setup(station):
    st = station
    (sid,) = _stones(st, 1)
    st.load_stone(sid)
    st.cs, st.setup_stone = _cs(st), sid
    st.load_stone(sid)
    assert st.cs is not None and st.setup_stone == sid


@needs_stone_info
def test_another_stone_clears_the_setup_and_capture_says_why(station):
    st = station
    a, b = _stones(st, 2)
    st.load_stone(a)
    st.cs, st.setup_stone = _cs(st), a
    st.load_stone(b)
    assert st.cs is None
    st.said.clear()
    st.capture_for_registration()
    assert any(f"for stone {a}" in s and f"stone {b} was loaded" in s for s in st.said)
    assert not st.runner.busy


def test_capture_message_points_at_the_missing_step(station):
    st = station
    assert "Find surface" in st.camera_setup_missing()
    st.surface = object()
    assert "Measure geometry" in st.camera_setup_missing()


@needs_stone_info
def test_stray_load_of_another_stone_can_be_undone_by_loading_it_again(station):
    st = station
    a, b = _stones(st, 2)
    st.load_stone(a)
    st.cs, st.setup_stone = _cs(st), a
    st.load_stone(b)  # stray double-click in the stone list (session 2026-12-15_1729_e78b70)
    assert st.cs is None
    st.load_stone(a)
    assert st.cs is not None and st.setup_stone == a
    assert any("restored" in s for s in st.said)


@needs_stone_info
def test_no_restore_once_something_was_measured(station):
    st = station
    a, b = _stones(st, 2)
    st.load_stone(a)
    st.cs, st.setup_stone = _cs(st), a
    st.load_stone(b)
    st._parked_setup = None  # what Find surface on stone b does
    st.load_stone(a)
    assert st.cs is None
