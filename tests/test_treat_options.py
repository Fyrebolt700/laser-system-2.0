"""Operator requests of 2026-12-26: override instead of a hard stop, visit only one laser setting, ink mode,
arrow keys, zoom on the Treat view, screenshots."""

import json
import threading
import time
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from data_paths import PLAN_DIR, REFERENCE_DIR, needs_aligner, needs_stone_info
from laser_dashboard.app.main_window import MainWindow
from laser_dashboard.application import registration_flow as rf
from laser_dashboard.application.app_state import AppState
from laser_dashboard.application.calibration_store import DEFAULT_OFFSET
from laser_dashboard.application.command_bus import CommandBus
from laser_dashboard.application.context import AppContext
from laser_dashboard.application.records import read_pulse_log
from laser_dashboard.application.station import Station
from laser_dashboard.core.models import CameraSetting, Pose, PulseState
from laser_dashboard.core.plan import ExcelIndex
from laser_dashboard.core.run import Outcome, PulseRun


# ----------------------------------------------------------------------------- run bookkeeping

def test_run_visits_only_the_active_pulses():
    run = PulseRun.create(range(1, 9))
    run.start()
    assert run.set_active([2, 5, 7]) == 2  # pulse 1 is not in the set: it stays pending
    assert run.records[1].outcome is Outcome.PENDING
    assert run.complete_and_next() == 5
    assert run.previous() == 2
    assert run.previous() is None and run.current == 2
    run.goto(5)
    assert run.skip_and_next() == 7
    assert run.complete_and_next() is None  # that setting is finished, the others are still pending
    assert run.pending() == [] and run.pending(active_only=False) == [1, 3, 4, 6, 8] and not run.finished
    assert run.set_active(None) == 1


# ----------------------------------------------------------------------------- window on a stone, no hardware

@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(qapp, settings, session, tmp_path):
    ctx = AppContext(settings, session, AppState(), CommandBus(session.events))
    st = Station(ctx, sim=True)
    st.store.root = tmp_path / "calibration"
    st.offset, st.offset_version = (-20.0, 2.5), "test"
    st.paths.update(reference_dir=REFERENCE_DIR, plan_dir=PLAN_DIR)
    excel = Path(PLAN_DIR).parents[2] / "Overlay-reconfig-main" / "Overlay-reconfig-main" / "output" / "excel"
    st.excel_index = ExcelIndex(excel if excel.is_dir() else None)
    w = MainWindow(ctx, st)
    w.force_close = True
    w.resize(1400, 1000)
    w.show()
    w.activateWindow()
    QTest.qWaitForWindowActive(w)
    w.asked = []
    yield w
    w.close()
    qapp.processEvents()


def answer(window, monkeypatch, yes=True):
    """Replace the question box: record the block and answer it."""
    window.station.overrideRequested.disconnect(window._ask_override)
    window.station.overrideRequested.connect(lambda b, go: (window.asked.append(b), yes and go()))


def treat_tab(window):
    window.tabs.setCurrentIndex(4)
    QApplication.processEvents()
    QApplication.processEvents()
    return window.pages[4]


def start(window, stone="1C", reliable=True):
    """A treatment with a plausible registration; go_to_pulse is replaced, nothing moves."""
    st = window.station
    plan = st.load_stone(stone)
    st.cs = CameraSetting(g=((1, 0), (0, -1)), s_ref=37.0, h_ref=0.25, dsdh=-0.5, offset=st.offset, z_surface=-27.0)
    s = 37.0 / plan.transform.px_per_mm
    st.pending_result = rf.stone_result(plan, st.cs, Pose(-100, -60, -26.75), 0.25, np.array([[s, 0, 0], [0, s, 0]]),
                                        method="test", grade="A", aligner_reliable=reliable, inliers=9, residual_px=1.0,
                                        settings=st.settings, offset_version="test")
    ok = st.accept_registration()
    if ok:
        assert st.start_treatment()
        st.motion.ready_for_motion = lambda: (True, "")
        st.sensor.fresh = lambda: True
        st.treat.sensor_ready = lambda: True
        st.went = []

        def move(name, fn, done=None):
            pid = st.treat.run.current
            st.went.append(pid)
            st.treat.state[pid] = PulseState.READY
        st._treat_move = move
    return ok


@needs_stone_info
def test_laser_setting_choice_limits_next_previous_and_go_to(window, monkeypatch):
    answer(window, monkeypatch, yes=False)
    st, tab = window.station, treat_tab(window)
    assert start(window)
    keys = {label: key for key, label, _, _ in st.laser_settings()}
    if "Ho:YAG 0.6 J" not in keys:
        pytest.skip("datasheet of 1C not available")
    ids = [p.pulse_id for p in st.plan.pulses if (p.energy_j, p.laser_type) == (0.6, "Ho:YAG")]
    assert len(ids) == 7

    i = next(i for i in range(tab.laser.count()) if tab.laser.itemText(i).startswith("Ho:YAG 0.6 J"))
    tab.laser.setCurrentIndex(i)
    tab.laser.activated.emit(i)
    assert st.treat.run.current == ids[0]
    for _ in ids:
        st.next_pulse()
    assert st.went == ids  # the first Next only went to the first pulse: nothing had been fired there
    assert st.treat.run.counts()["done"] == len(ids) - 1
    st.previous_pulse()
    assert st.went[-1] == ids[-2]

    other = next(i for i in st.plan.pulse_ids if i not in ids)
    st.goto_pulse(other)  # refused, asks
    assert "the laser is set to Ho:YAG 0.6 J" in window.asked[-1].reason and st.treat.run.current == ids[-2]

    st.goto_pulse(ids[-1])
    st.next_pulse()
    assert st.treat.run.current is None and "change the laser" in window.ctx.state.snapshot.last_message
    assert "Ho:YAG 0.6 J finished" in tab.card.text()
    st.set_laser_filter(None)
    assert st.treat.run.current == next(i for i in st.plan.pulse_ids if i not in ids)


@needs_stone_info
def test_crater_far_from_target_can_be_overridden(window, monkeypatch):
    st = window.station
    treat_tab(window)
    assert start(window)
    st.next_pulse()
    t, before = st.treat, len(st.went)
    t.crater_error, t.crater_blocked = 1.0, True
    st.overrideRequested.disconnect(window._ask_override)
    st.next_pulse()
    assert len(st.went) == before and "1.000 mm" in window.ctx.state.snapshot.last_message  # nobody answered

    answer_yes = []
    st.overrideRequested.connect(lambda b, go: (answer_yes.append(b), go()))
    st.go_current()
    assert len(st.went) == before + 1
    st.next_pulse()
    assert len(st.went) == before + 2 and len(answer_yes) == 1  # asked once for this measurement
    assert any(r["event"] == "override" and "1.000 mm" in r["note"] for r in read_pulse_log(t.log.path))
    t.crater_error = 1.2  # a new measurement asks again
    st.next_pulse()
    assert len(answer_yes) == 2
    st.motion.ready_for_motion = lambda: (False, "Position not known: home the CNC")
    n = len(st.went)
    st.next_pulse()  # not overridable: no question, no move
    assert len(answer_yes) == 2 and len(st.went) == n


@needs_stone_info
def test_question_box_defaults_to_stop_and_override_button_continues(window, monkeypatch):
    st = window.station
    treat_tab(window)
    assert start(window)
    st.treat.crater_error, st.treat.crater_blocked = 1.0, True
    seen = []

    def press(text):
        def fake(box):
            seen.append(box.defaultButton().text())
            next(b for b in box.buttons() if b.text() == text).click()
            return 0
        monkeypatch.setattr(QMessageBox, "exec", fake)
    press("Stop here")
    st.go_current()
    assert st.went == [] and seen == ["Stop here"]
    press("Override and continue")
    st.go_current()
    assert len(st.went) == 1


@needs_stone_info
def test_unreliable_registration_can_be_accepted_and_stays_marked(window, monkeypatch):
    answer(window, monkeypatch)
    treat_tab(window)
    assert not start(window, reliable=False)  # the first call is refused, the override accepts it
    st = window.station
    assert st.result is not None and st.result.overridden and not st.result.reliable
    assert len(st.result.fiber_targets) == len(st.plan.pulses)
    assert window.strip.pill("registration").property("level") == "bad"
    assert json.loads((window.ctx.session.path / "registration.json").read_text())["overridden"] is True


@needs_stone_info
def test_failed_drift_check_does_not_stop_the_run(window, monkeypatch):
    from laser_dashboard.application.routines import RoutineOutcome
    answer(window, monkeypatch)
    st = window.station
    treat_tab(window)
    assert start(window)
    st.treat.reference_image, st.treat.done_since_drift = object(), 99
    st.drift_check = lambda done: done(RoutineOutcome("Drift check", False, error="no picture"))
    st.go_current()
    assert len(st.went) == 1 and "no picture" in window.asked[0].reason


@needs_stone_info
def test_new_registration_clears_the_old_crater_block(window):
    st = window.station
    treat_tab(window)
    assert start(window)
    t = st.treat
    t.crater_check_needed, t.crater_error, t.crater_blocked = True, 1.0, True
    t.registration_replaced(st.result, st.cs)
    assert t.block(True) is None
    st.next_pulse()
    st.treat.mark_done_and_next()
    assert "first crater" in t.block(True).reason.lower()  # the first pulse of the new registration is checked


def test_arrow_keys_on_treat_only(window, monkeypatch):
    calls = []
    st = window.station
    monkeypatch.setattr(st, "next_pulse", lambda *a: calls.append("next"))
    tab = window.pages[4]
    window.tabs.setCurrentIndex(3)
    QTest.keyClick(window.tabs.currentWidget(), Qt.Key.Key_Right)
    assert calls == []
    tab.b_prev.clicked.connect(lambda: calls.append("prev"))
    treat_tab(window)
    target = QApplication.focusWidget()
    assert target is tab  # the keys work at once, without a click first
    QTest.keyClick(target, Qt.Key.Key_Right)
    QTest.keyClick(target, Qt.Key.Key_Left)
    tab.table.setFocus()
    QTest.keyClick(tab.table, Qt.Key.Key_Right)
    assert calls == ["next", "prev", "next"]
    tab.note.setFocus()  # typing: the arrows move the text cursor
    QTest.keyClicks(tab.note, "ab")
    QTest.keyClick(tab.note, Qt.Key.Key_Left)
    assert calls == ["next", "prev", "next"] and tab.note.cursorPosition() == 1
    tab.b_next.setEnabled(False)
    tab.setFocus()
    QTest.keyClick(tab, Qt.Key.Key_Right)
    assert len(calls) == 3


def test_microscope_views_zoom(window):
    for i in (0, 1, 3, 4):
        page = window.pages[i]
        assert (page.live if i == 3 else page.view).zoomable


def test_screenshot_goes_into_the_session_folder(window):
    a = window.take_screenshot()
    window.hold_bar.shot_button.click()
    QTest.keyClick(window, Qt.Key.Key_F12)
    files = list((window.ctx.session.path / "screenshots").glob("*.png"))
    assert a in files and len(files) == 3 and a.stat().st_size > 1000
    assert "Screenshot saved" in window.hold_bar.message.text()


# ----------------------------------------------------------------------------- simulated machine

def _wait(qapp, st, timeout=60.0):
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        qapp.processEvents()
        if not st.runner.busy:
            qapp.processEvents()
            return
        time.sleep(0.005)
    raise AssertionError(f"{st.runner.name} did not finish")


def _do(qapp, st, call, *args):
    got = []
    call(*args, done=got.append)
    _wait(qapp, st)
    assert got and got[0].ok, got and got[0].error
    return got[0].result


class _HighestZ:
    def __init__(self, grbl):
        self.grbl, self.top, self.xy, self._stop = grbl, -1e9, None, False
        self._t = threading.Thread(target=self._run, daemon=True)
        self._t.start()

    def _run(self):
        while not self._stop:
            z = self.grbl.position()[2]
            self.top = max(self.top, z)
            time.sleep(0.001)

    def stop(self):
        self._stop = True
        self._t.join()
        return self.top


@pytest.mark.slow
@needs_stone_info
@needs_aligner
def test_ink_lift_override_and_no_load_cell_on_the_simulated_machine(qapp, window, monkeypatch):
    answer(window, monkeypatch)
    st, tab = window.station, treat_tab(window)
    grbl = st.bench.grbl
    grbl.config.speedup, grbl.config.homing_time_s = 25.0, 0.2
    _do(qapp, st, st.connect_sim)
    _do(qapp, st, st.home)
    _do(qapp, st, st.tare)
    st.offset = DEFAULT_OFFSET  # the simulator's true offset
    st.offset_version = st.store.save_offset(st.offset, [], 0.0, note="simulator truth")
    st.load_stone("27")
    st.motion.move_to(*st.bench.world.cfg.stone_center, -27.0)
    _do(qapp, st, st.setup_find_surface)
    _do(qapp, st, st.setup_focus_height)
    st.sim_focus()
    _do(qapp, st, st.setup_geometry)
    _do(qapp, st, st.capture_for_registration)
    assert _do(qapp, st, st.register_auto).reliable
    assert st.accept_registration() and st.start_treatment()
    t = st.treat

    def lift_during(call):
        z0 = st.motion.pose().z
        m = _HighestZ(grbl)
        call()
        _wait(qapp, st)
        return m.stop() - z0

    _do(qapp, st, st.go_current)
    assert t.last_visit.probe.touched
    normal = lift_during(st.next_pulse)
    assert t.last_visit.probe.touched and normal < 4.0

    tab.ink.setChecked(True)
    assert t.ink_lift_mm == 12.0  # above the stone; the fiber already stands 0.2 mm above the touch
    inked = lift_during(st.next_pulse)
    assert t.last_visit.probe.touched and 11.7 < inked < 14.0
    assert t.last_visit.probe.z_touch == pytest.approx(st.cs.z_surface, abs=2.0)
    back = lift_during(st.previous_pulse)
    assert t.last_visit.probe.touched and back > 11.7
    tab.ink_lift.setValue(40.0)  # more than the Z axis has: stops below the switch and says so
    lift_during(st.next_pulse)
    assert "ink lift was only" in t.last_visit.message
    assert t.last_visit.probe.touched and st.motion.ready_for_motion()[0]
    tab.ink.setChecked(False)
    assert t.ink_lift_mm is None

    # crater 1 mm off: asked, overridden, and it goes on
    st.view_pulse(t.run.current)
    _wait(qapp, st)
    err = st.crater_click(t.run.current, (320 + st.cs.s_ref, 240))
    assert err == pytest.approx(1.0, abs=0.1) and t.crater_blocked
    st.next_pulse()
    _wait(qapp, st)
    assert "from its target" in window.asked[-1].reason and t.state[t.run.current].value == "READY"

    # load cell gone: after the override the fiber stays above the stone, never lowered blind
    st.sensor.disconnect()
    st.next_pulse()
    _wait(qapp, st)
    assert window.asked[-1].key == "no_sensor" and t.last_visit.probe is None
    assert st.motion.pose().z > max(v[2] for v in t.touched.values()) + 1.5
    assert "NOT touching" in t.last_visit.message
