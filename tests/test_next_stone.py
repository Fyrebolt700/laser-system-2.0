"""Switching stones (session 2026-12-26_1822_73bdc7): the first stone was right with offset_20261226_183921, then the
offset was measured again between the stones, moved by 0.11 mm, and the next stone was worse. The default offset now
stays, and one press sets up the next stone."""

import math

import pytest

pytest.importorskip("PySide6")

from data_paths import needs_aligner, needs_stone_info
from laser_dashboard.application import camera_setup as setup
from laser_dashboard.application.calibration_store import DEFAULT_OFFSET, CalibrationStore
from laser_dashboard.core.models import CameraSetting
from test_crater_correction import connect, miss, prepare_stone
from test_treat_options import _do, _wait, answer, qapp, start, treat_tab, window  # noqa: F401 (fixtures)

GOOD, LATER = (-16.0663, 4.905), (-15.9603, 4.9433)


def marks_at(o):
    return [{"fiber_pose": [o[0], o[1], -27.0], "camera_over_mark": [0.0, 0.0], "offset": list(o)} for _ in range(3)]


def cs_with(dsdh, name="scope", slope_from="pictures"):
    return CameraSetting(g=((1, 0), (0, -1)), s_ref=30.9, h_ref=0.25, dsdh=dsdh, offset=GOOD, z_surface=-27.9, camera_name=name,
                         slope_from=slope_from)


# ----------------------------------------------------------------------------- default offset

def test_the_good_offset_becomes_the_default_only_where_it_was_measured(window, tmp_path):
    st = window.station
    st.store = CalibrationStore(tmp_path / "other")
    st.store.save_offset(LATER, [], 0.02)
    v = st.settings.camera_setup.default_offset_version
    assert st._adopt_default_offset(v) == "" and st.store.default_offset() is None  # another machine: nothing happens

    rec = {"version": v, "offset": list(GOOD), "spread_mm": 0.084, "marks": []}
    from laser_dashboard.application.calibration_store import _write_json
    _write_json(st.store.root / "fiber_offset" / f"{v}.json", rec)
    assert v in st._adopt_default_offset(v)
    assert st.store.default_offset()["version"] == v
    assert st.store.latest_offset()["offset"] == list(GOOD)  # in use again, although LATER was saved after it
    st.store.save_offset((-16.01, 4.9), [], None)
    assert st._adopt_default_offset(v) == ""  # once only: a later choice of the operator stays
    assert st.store.latest_offset()["offset"] == [-16.01, 4.9]


@needs_stone_info
def test_measuring_again_between_stones_does_not_replace_the_default_by_itself(window, monkeypatch):
    answer(window, monkeypatch, yes=False)
    st = window.station
    st.offset_marks = marks_at(GOOD)
    assert st.offset_save() and st.store.default_offset()["offset"] == pytest.approx(GOOD)
    assert not window.asked
    st.offset_marks = marks_at(LATER)
    assert st.offset_save() is None and "agree with the default" in window.asked[-1].reason
    assert st.offset == pytest.approx(GOOD)
    st.offset_marks = []

    st.overrideRequested.connect(lambda b, go: go())  # the operator says the fiber was bumped
    st.offset_marks = marks_at(LATER)
    st.offset_save()
    assert st.offset == pytest.approx(LATER) and not st.offset_marks
    assert st.store.default_offset()["offset"] == pytest.approx(LATER)


@needs_stone_info
def test_a_small_change_keeps_setup_and_registration_and_the_default_comes_back(window, monkeypatch):
    answer(window, monkeypatch)
    st, tab = window.station, treat_tab(window)
    st.offset_marks = marks_at(GOOD)
    st.offset_save()
    st.offset_version = "test"  # the name `start` registers with
    assert start(window)
    before, cam = dict(st.result.fiber_targets), dict(st.result.camera_targets)
    st.offset_marks = marks_at(LATER)
    st.offset_save()
    d = (LATER[0] - GOOD[0], LATER[1] - GOOD[1])
    assert st.cs is not None and st.cs.offset == pytest.approx(LATER) and st.result.camera_targets == cam
    assert all(st.result.fiber_targets[i] == pytest.approx((x + d[0], y + d[1])) for i, (x, y) in before.items())
    assert st.treat.result is st.result and st.result.fiber_offset_version == st.offset_version

    st.store.set_default_offset(next(p.stem for p in sorted((st.store.root / "fiber_offset").glob("offset_*.json"))))
    assert st.use_default_offset() and st.offset == pytest.approx(GOOD)
    assert all(st.result.fiber_targets[i] == pytest.approx(before[i]) for i in before)
    assert "in use" in window.pages[1].default_info.text()


# ----------------------------------------------------------------------------- the stone setup

def test_scale_slope_comes_from_several_setups(tmp_path):
    s = CalibrationStore(tmp_path)
    for i, d in enumerate((-0.435, -0.451, -0.44)):  # the old way, from two noisy scales: never used
        s.save_camera_setting(f"a{i}", cs_with(d, slope_from=""))
    assert s.typical_dsdh("scope") is None
    for i, d in enumerate((-1.21, -1.23, -0.6)):  # one bad measurement does not decide
        s.save_camera_setting(f"b{i}", cs_with(d))
    assert s.typical_dsdh("scope") == -1.21 and s.typical_dsdh("other") is None
    assert s.latest_geometry("other") is None


@needs_stone_info
def test_setup_on_a_treated_stone_asks_first(window, monkeypatch):
    answer(window, monkeypatch, yes=False)
    st = window.station
    treat_tab(window)
    assert start(window)
    st.store.save_offset(st.offset, [], 0.0)
    asked = []
    assert not st._surface_blocked(lambda: None)
    st.next_pulse()
    st.next_pulse()
    assert st._surface_blocked(lambda: asked.append(1)) and "still loaded" in window.asked[-1].reason
    st.load_stone("2")
    assert not st._surface_blocked(lambda: None)


def test_the_running_commit_is_recorded(session):
    assert "software_commit" in session.manifest


@pytest.mark.slow
@needs_stone_info
@needs_aligner
@pytest.mark.parametrize("bad_pictures", [False, True])
def test_next_stone_with_two_presses(qapp, window, monkeypatch, bad_pictures):
    answer(window, monkeypatch)
    st = window.station
    connect(qapp, st)
    st.offset = DEFAULT_OFFSET
    st.offset_version = st.store.save_offset(st.offset, [], 0.0)
    prepare_stone(qapp, st, "27")
    _do(qapp, st, st.go_current)
    st.sim_fire()
    z = st.motion.fresh_pose().z

    _do(qapp, st, st.next_stone)
    p = st.motion.fresh_pose()
    assert p.z > z + 10 and (p.x, p.y) == pytest.approx(st.surface.camera_xy, abs=0.01)
    assert st.treat is None and window.tabs.currentIndex() == 2
    st.load_stone("2")
    assert window.tabs.currentIndex() == 1
    w = st.bench.world
    w.marks.clear()
    st.motion.move_to(*w.cfg.stone_center)
    st.motion.move_to(z=-27.0)
    if bad_pictures:
        def bad(*_a, **_k):
            raise setup.PictureError("Geometry fit residual 0.32 px exceeds 0.3 px")
        monkeypatch.setattr(setup, "measure_geometry", bad)
    st.setup_stone_auto()  # the focus is not touched
    _wait(qapp, st)
    if st.runner.busy or st.pending_result is None:
        _wait(qapp, st)
    assert st.pending_result is not None and st.pending_result.reliable, st.ctx.state.snapshot.last_message
    assert window.tabs.currentIndex() == 3 and window.pages[3].live.frozen
    assert st.setup_stone == "2" and st.accept_registration() and st.start_treatment()
    misses = []
    for _ in range(3):
        _do(qapp, st, st.go_current)
        st.sim_fire()
        misses.append(miss(st, st.treat.run.current))
        st.treat.mark_done_and_next()
    print("next stone, misses (mm):", [round(m, 3) for m in misses])
    assert max(misses) < 0.1 and math.dist(st.offset, DEFAULT_OFFSET) < 1e-9
