"""Fixes from the 2026-12-10 bench test (session 2026-12-10_1620_cf3271).

- The fiber went 11 mm off the stone on Treat: the offset measured that session was never saved (the marks
  disagreed by more than the old 0.05 mm limit), so Find surface, the camera setup and the registration used
  the OLD saved offset while the Fiber -> crosshair button used the new marks.
- A jog got no reply: the command stream locked ("resync first"), Home refused, and after a reconnect the
  position was unknown.
- Jog presses piled up in GRBL.
"""

import time

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication

from laser_dashboard.application.app_state import AppState
from laser_dashboard.application.command_bus import CommandBus
from laser_dashboard.application.context import AppContext
from laser_dashboard.application.station import Station
from laser_dashboard.core.models import CameraSetting, PositionConfidence
from laser_dashboard.services.motion import MAX_QUEUED_JOGS, MotionService
from laser_dashboard.sim.fake_grbl import FakeGrbl, FakeGrblConfig
from laser_dashboard.ui.tabs.review import export_zip


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def station(qapp, settings, session, tmp_path):
    ctx = AppContext(settings, session, AppState(), CommandBus(session.events))
    st = Station(ctx, sim=True)
    st.store.root = tmp_path / "calibration"
    said = []
    st.message.connect(said.append)
    st.said = said
    yield st
    st.shutdown()


def _mark(fiber_xy, camera_xy):
    o = (fiber_xy[0] - camera_xy[0], fiber_xy[1] - camera_xy[1])
    return {"fiber_pose": [fiber_xy[0], fiber_xy[1], -27.4], "camera_over_mark": list(camera_xy),
            "offset": list(o), "predicted_error_mm": 0.0}


def test_unsaved_offset_blocks_setup_registration_and_treatment(station):
    st = station
    st.offset, st.offset_version = (-16.09, -5.57), "offset_20261209_200046"  # the stale one from the log
    st.offset_marks = [_mark((52.0, 90.0), (67.75, 84.33))]  # measured: -15.75, +5.67
    why = st.offset_problem()
    assert why and "not saved" in why and "11.2" in why
    st.setup_find_surface()
    st.capture_for_registration()
    assert not st.start_treatment()
    assert sum("not saved" in s for s in st.said) == 3
    assert not st.runner.busy  # nothing moved


def test_saving_a_different_offset_clears_what_used_the_old_one(station):
    st = station
    st.offset, st.offset_version = (-16.09, -5.57), "old"
    st.cs = CameraSetting(g=((1, 0), (0, -1)), s_ref=30.0, h_ref=0.25, dsdh=0.0, offset=st.offset, z_surface=-27.4)
    st.surface = object()
    st.offset_marks = [_mark((52.0, 90.0), (67.75, 84.33)), _mark((52.1, 90.2), (67.80, 84.60))]
    assert st.offset_save()  # spread ~0.22 mm: accepted with the new 0.5 mm limit
    assert st.offset == pytest.approx((-15.725, 5.635), abs=0.01)
    assert st.cs is None and st.surface is None and st.result is None
    assert any("do the stone camera setup" in s for s in st.said)


def test_offset_limit_is_half_a_millimetre(settings):
    assert settings.camera_setup.offset_accept_mm == 0.5


def test_treat_gate_refuses_a_registration_made_with_another_offset(station):
    from laser_dashboard.application.treat import TreatController

    class R:
        reliable, fiber_targets, fiber_offset_version = True, {1: (0.0, 0.0)}, "old"

    t = TreatController.__new__(TreatController)
    t.hw, t.result = station, R()
    station.offset_version = "new"
    station.motion.ready_for_motion = lambda: (True, "")
    ok, why = t.gate(need_touch=False)
    assert not ok and "changed since this registration" in why


def _service(settings, fake):
    m = MotionService(settings)
    ok, msg = m.connect_transport(fake)
    assert ok, msg
    return m


def test_reconnect_keeps_the_position_when_the_controller_was_not_reset(settings):
    fake = FakeGrbl(FakeGrblConfig(speedup=20.0))
    m = _service(settings, fake)
    assert m.home().ok
    assert m.move_to(-20.0, -10.0, -3.0).ok
    time.sleep(0.2)
    m.disconnect()  # e.g. the user pressed Connect again after a fault
    fake.closed = False  # the same controller, still powered and homed
    ok, msg = m.connect_transport(fake)
    assert ok and "Position kept" in msg
    assert m.confidence is PositionConfidence.KNOWN
    m.disconnect()


def test_reconnect_after_a_power_cycle_needs_homing(settings):
    fake = FakeGrbl(FakeGrblConfig(speedup=20.0))
    m = _service(settings, fake)
    assert m.home().ok and m.move_to(-20.0, -10.0, -3.0).ok
    time.sleep(0.2)
    m.disconnect()
    fresh = FakeGrbl(FakeGrblConfig(speedup=20.0, start_pos=(-20.0, -10.0, -3.0)))  # boots in Alarm
    ok, msg = m.connect_transport(fresh)
    assert ok and "Position kept" not in msg and m.confidence is not PositionConfidence.KNOWN
    m.disconnect()


def test_jog_presses_do_not_pile_up_in_grbl(settings):
    fake = FakeGrbl(FakeGrblConfig(speedup=1.0))
    m = _service(settings, fake)
    assert m.home().ok
    accepted = 0
    most = 0
    for _ in range(12):  # 12 presses of a 1 mm jog that takes 0.3 s each
        ok, _why = m.request_jog(-1.0, 0, 0, 200.0)
        accepted += ok
        time.sleep(0.03)
        most = max(most, len(fake._segments))
    assert accepted < 12 and most <= MAX_QUEUED_JOGS
    m.jog_cancel()
    m.disconnect()


def test_jog_timeout_recovers_without_resync_and_keeps_the_position(settings):
    fake = FakeGrbl(FakeGrblConfig(speedup=20.0))
    m = _service(settings, fake)
    assert m.home().ok and m.move_to(-30.0, -40.0, -2.0).ok
    fake.config.drop_newline = True  # the line never ends: GRBL never answers
    r = m.jog(0, -10.0, 0, 799)
    assert not r.ok and "position kept" in r.error
    assert m.ready_for_motion() == (True, "")
    assert m.move_to(-31.0, -40.0, -2.0).ok
    assert fake.state == "Idle" and fake.position()[:2] == (-31.0, -40.0)
    m.disconnect()


def test_export_zip_never_collides(tmp_path):
    s = tmp_path / "sessions" / "2026-12-10_1620_cf3271"
    (s / "frames").mkdir(parents=True)
    (s / "manifest.json").write_text("{}")
    (s / "frames" / "a.png").write_bytes(b"x")
    a = export_zip(s, s.parent)  # the sessions folder itself: the old copy failed here (WinError 183)
    b = export_zip(s, s.parent)
    assert a.name == "2026-12-10_1620_cf3271.zip" and b.name == "2026-12-10_1620_cf3271 (2).zip"
    import zipfile
    assert sorted(zipfile.ZipFile(a).namelist()) == ["2026-12-10_1620_cf3271/frames/a.png",
                                                     "2026-12-10_1620_cf3271/manifest.json"]
