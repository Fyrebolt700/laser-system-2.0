"""Correct from crater (2026-12-26): craters were all about 0.3 mm off in the same direction, so the fiber offset is
corrected from a crater on the stone itself, and the correction is kept for the next stones."""

import math
from types import SimpleNamespace

import numpy as np
import pytest

pytest.importorskip("PySide6")

from data_paths import needs_aligner, needs_stone_info
from laser_dashboard.application.calibration_store import DEFAULT_OFFSET, CalibrationStore
from laser_dashboard.application.records import read_pulse_log
from laser_dashboard.application.treat import Visit
from laser_dashboard.core import frames
from laser_dashboard.core.calibration import blend_offset
from laser_dashboard.core.models import Pose, PulseState
from test_treat_options import _do, _wait, answer, qapp, start, treat_tab, window  # noqa: F401 (fixtures)


# ----------------------------------------------------------------------------- pure parts

def test_first_and_large_differences_are_taken_in_full_small_ones_are_averaged():
    assert blend_offset((-16.0, 5.0), (-16.02, 5.01), 0, 0.1) == ((-16.02, 5.01), 1)
    assert blend_offset((-16.0, 5.0), (-16.2, 5.2), 7, 0.1) == ((-16.2, 5.2), 1)
    o, n = blend_offset((-16.0, 5.0), (-16.06, 5.0), 1, 0.1)
    assert n == 2 and o == pytest.approx((-16.03, 5.0))
    o, n = blend_offset((-16.0, 5.0), (-16.06, 5.0), 9, 0.1)  # never less than 30 %: it still follows a slow drift
    assert o == pytest.approx((-16.018, 5.0))


def test_offsets_saved_in_the_same_second_are_all_kept_and_the_last_one_wins(tmp_path):
    s = CalibrationStore(tmp_path)
    names = [s.save_offset((float(i), 0.0), [], None, crater_n=i) for i in range(12)]
    assert len(set(names)) == 12
    assert s.latest_offset()["offset"] == [11.0, 0.0] and s.latest_offset()["crater_n"] == 11


# ----------------------------------------------------------------------------- station without hardware

def fired(st, pid):
    """The fiber stands on pulse `pid` and the operator pressed the pedal."""
    t = st.treat
    xy, _, z = t.fiber_target(pid)
    t.last_visit = Visit(pid, xy, 0.0, z, None, PulseState.READY)
    t.state[pid] = PulseState.READY
    st.motion.pose = lambda: Pose(*xy, z)
    return xy


def look(st, pid, miss_mm):
    """Camera where the offset in use expects the crater; returns the pixel of a crater `miss_mm` away from it."""
    x, y = st.treat.fired_at(pid)
    st.crater_view = SimpleNamespace(pose=Pose(x - st.cs.offset[0], y - st.cs.offset[1], -26.75), height_mm=0.25)
    return tuple(frames.reference_pixel() + np.linalg.inv(frames.a_matrix(st.cs, 0.25)) @ np.asarray(miss_mm, float))


@needs_stone_info
def test_correction_moves_every_target_and_keeps_setup_and_registration(window, monkeypatch):
    answer(window, monkeypatch, yes=False)
    st, tab = window.station, treat_tab(window)
    assert start(window)
    t, first = st.treat, st.treat.run.current
    before, cam, old = dict(st.result.fiber_targets), dict(st.result.camera_targets), st.offset
    assert t.crater_pulse() is None  # nothing fired
    fired(st, first)
    assert t.crater_pulse() == first  # just fired, Next not pressed yet
    u = look(st, first, (-0.16, -0.25))

    assert st.crater_click(first, u) == pytest.approx(0.297, abs=0.002)  # the check alone changes nothing
    assert st.offset == old and st.result.fiber_targets == before
    st.crater_click(first, u, correct=True)
    assert st.offset == pytest.approx((old[0] + 0.16, old[1] + 0.25), abs=1e-6)
    assert st.cs.offset == t.cs.offset == st.offset and t.result is st.result
    assert st.result.camera_targets == cam
    for i, (x, y) in st.result.fiber_targets.items():
        assert (x, y) == pytest.approx((before[i][0] + 0.16, before[i][1] + 0.25), abs=1e-6)
    assert t.block(True) is None and st.offset_problem() is None  # goes straight on
    assert st.store.latest_offset()["version"] == st.offset_version == st.result.fiber_offset_version
    assert any(r["event"] == "offset_changed" for r in read_pulse_log(t.log.path))
    assert not tab.b_undo.isHidden() and "corrected by 0.297 mm" in tab.detail.text()

    # the same crater again: on target now, nothing is applied twice
    v = st.offset_version
    assert st.crater_click(first, look(st, first, (0.0, 0.0)), correct=True) == pytest.approx(0.0, abs=1e-6)
    assert st.offset_version == v

    tab.b_undo.click()
    assert st.offset == pytest.approx(old) and tab.b_undo.isHidden()
    assert all(st.result.fiber_targets[i] == pytest.approx(before[i]) for i in before)


@needs_stone_info
def test_a_large_correction_asks_first(window, monkeypatch):
    st = window.station
    treat_tab(window)
    answer(window, monkeypatch, yes=False)
    assert start(window)
    first, old = st.treat.run.current, st.offset
    fired(st, first)
    st.crater_click(first, look(st, first, (0.9, 0.0)), correct=True)
    assert len(window.asked) == 1 and "0.900 mm" in window.asked[0].reason and st.offset == old
    st.overrideRequested.connect(lambda b, go: go())
    st.crater_click(first, look(st, first, (0.9, 0.0)), correct=True)
    assert st.offset == pytest.approx((old[0] - 0.9, old[1]), abs=1e-6)


@needs_stone_info
def test_which_crater_is_looked_at(window):
    st = window.station
    treat_tab(window)
    assert start(window)
    t = st.treat
    a = t.run.current
    xy = fired(st, a)
    b = t.mark_done_and_next()
    assert t.fired[a] == xy and t.crater_pulse() == a
    fired(st, b)
    assert t.crater_pulse() == a  # b may not be fired yet, a was not looked at
    t.crater_measured.add(a)
    assert t.crater_pulse() == b
    # the fiber was jogged sideways on b: nobody knows where it fired
    x, y = t.last_visit.target
    st.motion.pose = lambda: Pose(x + 0.2, y, -27.0)
    assert t.crater_pulse() == a
    t.mark_done_and_next()
    assert b not in t.fired
    st.go_current()
    xy = fired(st, t.run.current)
    ox, oy = st.cs.offset
    st.motion.pose = lambda: Pose(xy[0] - ox, xy[1] - oy, -27.0)  # camera mode is not a jog
    c = t.run.current
    t.mark_done_and_next()
    assert t.fired[c] == xy
    t.registration_replaced(st.result, st.cs)  # the stone may have moved: the craters fired before do not count any more
    assert t.crater_pulse() is None


# ----------------------------------------------------------------------------- simulated machine

BACKLASH = (0.12, 0.10)


def connect(qapp, st):
    grbl = st.bench.grbl
    grbl.config.speedup, grbl.config.homing_time_s, grbl.config.backlash = 25.0, 0.2, BACKLASH
    _do(qapp, st, st.connect_sim)
    _do(qapp, st, st.home)
    _do(qapp, st, st.tare)


def prepare_stone(qapp, st, stone):
    st.load_stone(stone)
    w = st.bench.world
    w.marks.clear()
    st.motion.move_to(z=-20.0)
    st.motion.move_to(*w.cfg.stone_center)
    st.motion.move_to(z=-27.0)
    _do(qapp, st, st.setup_find_surface)
    _do(qapp, st, st.setup_focus_height)
    st.sim_focus()
    _do(qapp, st, st.setup_geometry)
    _do(qapp, st, st.capture_for_registration)
    assert _do(qapp, st, st.register_auto).reliable
    assert st.accept_registration() and st.start_treatment()


def miss(st, pid):
    """Truth: distance of the last simulated crater from the planned point on the stone."""
    w, plan = st.bench.world, st.plan
    p = plan.pulse(pid)
    want = w.plan_to_machine(plan.transform.matrix(), plan.transform.px_per_mm) @ np.array([p.x_mm, -p.y_mm, 1.0])
    return math.dist(w.marks[-1], want)


def pixel_of_last_crater(st):
    w = st.bench.world
    pose = st.bench.grbl.position()
    A = w.true_a(pose[2], w.surface_under_camera(pose))
    return frames.reference_pixel() + np.linalg.inv(A) @ (np.asarray(w.marks[-1]) - np.asarray(pose[:2]))


@pytest.mark.slow
@needs_stone_info
@needs_aligner
def test_wrong_offset_and_backlash_are_corrected_on_this_stone_and_the_next(qapp, window):
    st, tab = window.station, treat_tab(window)
    connect(qapp, st)
    st.offset = (DEFAULT_OFFSET[0] - 0.16, DEFAULT_OFFSET[1] - 0.25)  # 0.3 mm wrong, like the real machine
    st.offset_version = st.store.save_offset(st.offset, [], 0.0, note="0.3 mm wrong")
    prepare_stone(qapp, st, "27")
    t = st.treat
    _do(qapp, st, st.go_current)
    st.sim_fire()
    pid = t.run.current
    assert 0.2 < miss(st, pid) < 0.4

    # the button, a click that is 1 px off, and Next: no other step
    tab._look_crater(correct=True)
    _wait(qapp, st)
    assert tab.crater_mode and tab._crater_pid == pid and tab.view.zoom > 1
    u = pixel_of_last_crater(st) + (0.7, -0.7)
    tab.view.clicked.emit(*u)
    assert not tab.crater_mode and not tab.view.frozen and tab.view.zoom == 1
    assert math.dist(st.offset, DEFAULT_OFFSET) < 0.06

    after = []
    for _ in range(5):
        st.next_pulse()
        _wait(qapp, st)
        assert t.last_visit.pulse_id == t.run.current and t.last_visit.probe.touched
        st.sim_fire()
        after.append(miss(st, t.run.current))
    print("misses after the correction (mm):", [round(m, 3) for m in after])
    assert max(after) < 0.1

    prepare_stone(qapp, st, "2")  # the next stone: its first pulse is already right
    _do(qapp, st, st.go_current)
    st.sim_fire()
    print("first pulse of the next stone (mm):", round(miss(st, st.treat.run.current), 3))
    assert miss(st, st.treat.run.current) < 0.1
    assert st.store.latest_offset()["offset"] == pytest.approx(st.offset)  # and after a restart


@pytest.mark.slow
def test_calibration_marks_do_not_contain_the_backlash(qapp, window):
    st = window.station
    connect(qapp, st)
    w = st.bench.world
    st.offset, st.offset_version = DEFAULT_OFFSET, ""
    st.cs = None
    z = w.cfg.z_floor
    # the operator jogs to the spot from +X/+Y: the opposite side from the treatment
    st.motion.move_to(-149.0, -89.0)
    st.motion.move_to(z=z + 0.8)
    assert st.jog(-1.0, -1.0, 0.0, 1000.0)
    st.motion.wait_idle()
    _do(qapp, st, st.offset_prepare_mark)
    st.sim_fire()
    _do(qapp, st, lambda done: st.offset_camera_to_mark(z + 0.25, done))
    assert st.jog(-0.3, -0.3, 0.0, 1000.0)
    st.motion.wait_idle()
    for _ in range(3):  # by eye onto the crater, from the other side than the fiber: the slack does not cancel
        dx, dy = np.asarray(w.marks[-1]) - np.asarray(st.bench.grbl.position()[:2])
        assert st.jog(float(dx), float(dy), 0.0, 1000.0)
        st.motion.wait_idle()
    assert math.dist(w.marks[-1], st.bench.grbl.position()[:2]) < 0.01  # the crosshair is on it
    assert st.offset_record_crosshair() is None  # not recorded: first it arrives like the treatment
    _wait(qapp, st)
    assert "CLICK it" in window.ctx.state.snapshot.last_message
    for _ in range(3):  # no camera setup yet: the clicks work with a guessed scale
        got = []
        assert st.centre_on_pixel(tuple(pixel_of_last_crater(st)), surface_z=z, done=got.append)
        _wait(qapp, st)
        assert got[0].ok
    mark = st.offset_record_crosshair()
    assert mark is not None and mark["offset"] == pytest.approx(DEFAULT_OFFSET, abs=0.015)
