"""Session 2026-12-29_1827_5e32a1 (stone 12): the stone came out for test pulses on Bego and went back in another
direction. All 72 pulses were fired, but the run started from zero three times. Also: the rise after the touch per laser."""

import json
import math

import numpy as np
import pytest

pytest.importorskip("PySide6")

from data_paths import PLAN_DIR, needs_aligner, needs_stone_info
from laser_dashboard.application import camera_setup as setup
from laser_dashboard.application import registration_flow as rf
from laser_dashboard.application.calibration_store import DEFAULT_OFFSET, CalibrationStore
from laser_dashboard.application.records import read_pulse_log
from laser_dashboard.core.models import CameraSetting, Pose
from laser_dashboard.core.plan import ExcelIndex
from laser_dashboard.core.run import Outcome
from test_crater_correction import connect, miss, prepare_stone
from test_treat_options import _do, _wait, answer, qapp, start, treat_tab, window  # noqa: F401 (fixtures)


def register_again(st, pose=Pose(-90, -50, -28.75), z=-29.0):
    """The stone lies somewhere else now: a new camera setup and registration."""
    st.cs = CameraSetting(g=((1, 0), (0, -1)), s_ref=37.0, h_ref=0.25, dsdh=-0.5, offset=st.offset, z_surface=z)
    s = 37.0 / st.plan.transform.px_per_mm
    st.pending_result = rf.stone_result(st.plan, st.cs, pose, 0.25, np.array([[0, -s, 0], [s, 0, 0]]), method="test", grade="A",
                                        aligner_reliable=True, inliers=9, residual_px=1.0, settings=st.settings, offset_version="test")
    return st.accept_registration()


def fire(st, n):
    for _ in range(n):
        st.treat.last_visit = None
        st.treat.mark_done_and_next()


@needs_stone_info
def test_bego_in_between_keeps_the_pulses_and_the_laser_setting(window, monkeypatch):
    answer(window, monkeypatch, yes=False)
    st, tab = window.station, treat_tab(window)
    assert start(window)
    key = st.laser_settings()[0][0]
    st.set_laser_filter(key)
    ids = st.treat.run.pending()
    fire(st, 2)
    st.treat.touched[ids[0]] = (-110.0, -60.0, -26.0)  # 1 mm above the surface point
    old = st.treat.fiber_target(ids[2])[0]

    st.load_stone("bego")
    assert st.treat is None and st.laser_filter is None and st.done_pulses() == set()
    st.load_stone("1C")
    assert st.done_pulses() == set(ids[:2]) and st.laser_filter == key and "2 done" in tab.detail.text()
    assert register_again(st)  # goes on by itself
    t = st.treat
    assert t.run.counts()["done"] == 2 and t.run.current == ids[2] and window.tabs.currentIndex() == 4
    assert t.fiber_target(ids[2])[0] != pytest.approx(old) and not t.touched  # the new targets
    assert t.travel_z() == pytest.approx(-29.0 + 1.0 + st.settings.motion.clearance_mm)
    assert st.start_treatment() and st.treat.run.counts()["done"] == 2  # Start never wipes
    st.finish_treatment()
    assert st.start_treatment() and st.treat.run.counts()["done"] == 2
    assert not window.asked


@needs_stone_info
def test_registering_again_during_the_run_does_not_mark_the_pulse_it_stood_on(window):
    st = window.station
    treat_tab(window)
    assert start(window)
    fire(st, 1)
    cur = st.treat.run.current
    st.go_current()
    assert not st.treat.not_reached(cur)
    assert register_again(st)
    t = st.treat
    assert t.cs is st.cs and t.run.current == cur and t.not_reached(cur) and t.run.counts()["done"] == 1
    st.next_pulse()  # goes there first
    assert t.run.records[cur].outcome is Outcome.PENDING


@needs_stone_info
def test_start_over_asks_and_keeps_the_old_record(window, monkeypatch):
    answer(window, monkeypatch, yes=False)
    st = window.station
    treat_tab(window)
    assert start(window)
    fire(st, 3)
    assert not st.start_over() and "3 pulse(s)" in window.asked[-1].reason and st.treat.run.counts()["done"] == 3
    st.overrideRequested.connect(lambda b, go: go())
    st.start_over()
    assert st.treat.run.counts()["done"] == 0
    kept = list(st.ctx.session.path.glob("run_state_1C.before_start_over_*.json"))
    assert len(kept) == 1 and sum(r["outcome"] == "done" for r in json.loads(kept[0].read_text())["records"].values()) == 3


@needs_stone_info
def test_changed_plan_does_not_inherit_done_pulses(window):
    st = window.station
    treat_tab(window)
    assert start(window)
    fire(st, 2)
    st.treat.save_state()
    p = st.ctx.session.path / "run_state_1C.json"
    d = json.loads(p.read_text())
    d["plan"] = "other"
    p.write_text(json.dumps(d))
    assert st.saved_run() is None


@needs_stone_info
def test_lift_is_kept_per_laser_and_follows_the_pulse(window, tmp_path):
    st = window.station
    treat_tab(window)
    assert set(st.lifts) == {"TFL", "Ho:YAG"} and set(st.lifts.values()) == {0.2}
    st.excel_index = ExcelIndex(PLAN_DIR.parents[1] / "excel")
    st.set_fiber("Ho:YAG")
    assert st.save_lift(0.45) and st.settings.touch.backoff_mm == 0.45
    st.set_fiber("TFL")
    assert st.settings.touch.backoff_mm == 0.2
    assert CalibrationStore(st.store.root).lifts() == {"in_use": "TFL", "lift_mm": {"Ho:YAG": 0.45, "TFL": 0.2}}
    assert "0.45" in window.pages[1].lift_saved.text() and window.pages[1].fiber.currentText() == "TFL"
    assert start(window, "12" if (PLAN_DIR / "12_pulses.csv").is_file() else "1C")
    ho = next((p.pulse_id for p in st.plan.pulses if p.laser_type == "Ho:YAG"), None)
    if ho is None:
        pytest.skip("datasheet of 1C not available")
    st.goto_pulse(ho)
    assert st.fiber == "Ho:YAG" and st.treat.settings.touch.backoff_mm == 0.45


@pytest.mark.slow
@needs_stone_info
def test_trying_the_lift_on_the_machine(qapp, window):
    st = window.station
    connect(qapp, st)
    w = st.bench.world
    w.canvas, w.cfg.buckle_g = None, 9.0
    w.cfg.k_g_per_mm = 40.0
    st.motion.move_to(z=w.cfg.z_floor + 3)
    _do(qapp, st, lambda done: st.try_lift(0.0, done))
    test = st.lift_test
    assert test.tries[-1].touching and test.tries[-1].load_g < -1.0
    for mm in (0.05, 1.9, 0.02):
        _do(qapp, st, lambda done: st.try_lift(mm, done))
        assert st.lift_test is test and st.motion.fresh_pose().z == pytest.approx(test.z_touch + mm, abs=0.01)
    assert [t.touching for t in test.tries[-3:]] == [True, False, True]
    st.motion.move_to(z=w.cfg.z_floor + 3)
    _do(qapp, st, lambda done: st.try_lift(0.1, done))
    assert st.lift_test is not test  # moved away: it touches again first


@pytest.mark.slow
@needs_stone_info
@needs_aligner
@pytest.mark.parametrize("new_tip_mm", [0.0, 2.0])
def test_stone_out_bego_in_and_the_stone_back_turned(qapp, window, monkeypatch, new_tip_mm):
    answer(window, monkeypatch)
    st = window.station
    connect(qapp, st)
    st.offset = DEFAULT_OFFSET
    st.offset_version = st.store.save_offset(st.offset, [], 0.0)
    st.bench.grbl.config.speedup = 5.0  # faster, the touch overshoots by up to 1 mm: then the camera height really differs
    prepare_stone(qapp, st, "27")
    scale = st.cs.s_ref
    first = []
    for _ in range(2):
        _do(qapp, st, st.go_current)
        st.sim_fire()
        first.append(st.treat.run.current)
        st.treat.mark_done_and_next()
    assert len(st.treat.run.pending()) > 3

    _do(qapp, st, st.take_stone_out)
    assert st.treat is None and st.cs is None and st.result is None and st.stone_out.stone_id == "27"
    assert not st.start_treatment()
    st.load_stone("bego")
    assert st.stone_out is not None and not window.pages[2].out_box.isHidden()

    w = st.bench.world
    w.marks.clear()
    w.cfg.stone_rot_deg += 130.0
    w.cfg.stone_center = (w.cfg.stone_center[0] + 0.8, w.cfg.stone_center[1] - 0.6)
    w.cfg.z_stone += new_tip_mm
    if new_tip_mm:  # the fiber was mounted again with its tip lower: the camera stands higher above the stone
        w.cfg.d0_mm += new_tip_mm
        w.focus_h = None if w.focus_h is None else w.focus_h - new_tip_mm
        w.cfg.blur_per_mm = 0.3
    said = []
    st.progress.connect(said.append)
    full = []
    measure = setup.measure_geometry
    monkeypatch.setattr(setup, "measure_geometry", lambda *a, **k: full.append(1) or measure(*a, **k))
    _do(qapp, st, st.put_stone_back)
    assert st.plan.stone_id == "27" and window.tabs.currentIndex() == 1 and st.stone_out is None
    st.setup_stone_auto()
    _wait(qapp, st)
    if st.runner.busy or st.pending_result is None:
        _wait(qapp, st)
    assert st.pending_result is not None and st.pending_result.reliable, st.ctx.state.snapshot.last_message
    assert bool(full) == bool(new_tip_mm), " | ".join(said[5:9])  # measured again only when the camera height really changed
    if not new_tip_mm:
        assert st.cs.s_ref == pytest.approx(scale, rel=0.005)
    assert st.accept_registration() and st.treat is not None  # the run goes on by itself
    assert st.done_pulses() == set(first) and st.treat.run.current not in first
    misses = []
    for _ in range(3):
        _do(qapp, st, st.go_current)
        st.sim_fire()
        misses.append(miss(st, st.treat.run.current))
        st.treat.mark_done_and_next()
    print("stone back, misses (mm):", [round(m, 3) for m in misses])
    assert max(misses) < 0.1
    assert sum(r["event"] == "done" for r in read_pulse_log(st.ctx.session.path / "pulse_log.csv")) == 5
