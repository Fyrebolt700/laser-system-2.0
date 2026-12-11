"""Phase 2: GRBL driver against the simulator, with fault injection (design section 11)."""

import time

import pytest

from laser_dashboard.core.models import MachineState, Pose, PositionConfidence
from laser_dashboard.drivers.grbl import GrblDriver, parse_status
from laser_dashboard.sim.fake_grbl import FakeGrbl, FakeGrblConfig


def make(**cfg):
    fake = FakeGrbl(FakeGrblConfig(speedup=20.0, **cfg))
    events = []
    drv = GrblDriver(fake, status_hz=50, on_event=lambda k, d: events.append((k, d)))
    assert drv.wait_banner(2.0)
    return fake, drv, events


@pytest.fixture
def homed():
    fake, drv, events = make()
    assert drv.home(timeout=5).ok
    yield fake, drv, events
    drv.close()


def test_parse_status_with_wco_and_wpos():
    st = parse_status("<Idle|WPos:1.000,2.000,3.000|Bf:15,128|WCO:-10.000,-20.000,-5.000>", None)
    state, mpos, wpos, bf, wco = st
    assert state is MachineState.IDLE and mpos == Pose(-9, -18, -2) and bf == 15
    state, mpos, *_ = parse_status("<Hold:0|MPos:0.000,0.000,-1.500|FS:0,0>", None)
    assert state is MachineState.HOLD and mpos.z == -1.5
    assert parse_status("garbage", None) is None


def test_boot_alarm_home_and_known_position(homed):
    fake, drv, _ = homed
    assert drv.confidence is PositionConfidence.KNOWN
    st = drv.wait_status()
    assert st.state is MachineState.IDLE and st.machine_pos == Pose(0, 0, 0)
    assert "$$" not in fake.lines_received[:0]


def test_ok_is_not_completion_wait_idle_is(homed):
    fake, drv, _ = homed
    assert drv.move_machine(-30.0, -20.0, -5.0, 1500).ok
    st = drv.wait_status()
    assert st.state is MachineState.RUN  # accepted, still moving
    ok, why = drv.wait_idle_at(Pose(-30, -20, -5), timeout=10)
    assert ok, why
    assert fake.lines_received[-1].startswith("G53 G1")  # machine coordinates


def test_status_between_command_and_ok_does_not_desync(homed):
    fake, drv, _ = homed
    fake.config.latency_s = 0.2  # many status reports arrive before each ok
    for i in range(3):
        assert drv.move_machine(-1.0 * (i + 1), -1.0, -1.0, 2000).ok
    assert drv.wait_idle_at(Pose(-3, -1, -1), timeout=10)[0]


def test_dropped_ok_without_recovery_latches_desync(homed):
    fake, drv, events = homed
    fake.config.drop_ok = True
    r = drv.send("G4 P0", timeout=0.5, recover=False)
    assert not r.ok and r.error == "timeout"
    assert drv.desync and drv.confidence is PositionConfidence.UNCERTAIN
    assert not drv.move_machine(-1, -1, -1, 500).ok  # refused until resync
    assert drv.resync()
    assert drv.move_machine(-1, -1, -1, 500).ok


def test_dropped_ok_recovers_by_itself_and_keeps_the_position(homed):
    """The field fault: a jog got no reply, the stream was locked and the position lost until Resync + Home."""
    fake, drv, events = homed
    assert drv.move_machine(-12.0, -7.0, -2.0, 2000).ok and drv.wait_idle_at(Pose(-12, -7, -2), 10)[0]
    fake.config.drop_ok = True
    r = drv.jog(0, -10, 0, 800)
    assert not r.ok and "recovered automatically, position kept" in r.error
    assert not drv.desync and drv.confidence is PositionConfidence.KNOWN
    assert drv.move_machine(-13, -7, -2, 2000).ok and drv.wait_idle_at(Pose(-13, -7, -2), 10)[0]


def test_lost_end_of_line_recovers_and_the_half_line_never_runs(homed):
    fake, drv, events = homed
    fake.config.drop_newline = True
    r = drv.move_machine(-20.0, None, None, 2000)  # GRBL waits for the rest of this line forever
    assert not r.ok and "position kept" in r.error
    assert drv.move_machine(None, -5.0, None, 2000).ok  # would have merged with the half line before
    assert drv.wait_idle_at(Pose(0, -5, 0), 10)[0]
    assert fake.position()[0] == 0.0


def test_recovery_during_a_jog_stops_it_first_and_keeps_the_position(homed):
    fake, drv, events = homed
    fake.config.speedup = 1.0
    assert drv.jog(-20, 0, 0, 600).ok  # 2 s jog
    fake.config.drop_ok = True
    r = drv.jog(-1, 0, 0, 600)
    assert "position kept" in r.error, r.error
    assert fake.state == "Idle" and drv.confidence is PositionConfidence.KNOWN


def test_late_ok_is_never_taken_for_the_next_command(homed):
    fake, drv, events = homed
    fake.config.late_ok = True
    fake.config.late_ok_s = 0.8
    r = drv.send("G4 P0", timeout=0.3, recover=False)
    assert r.error == "timeout"
    time.sleep(1.0)  # the late ok arrives with nothing pending: logged, ignored
    assert any(k == "unexpected" for k, _ in events)
    assert drv.resync()


def test_banner_after_homing_keeps_the_position():
    """A Monport controller prints its banner again after $H: the position must stay known."""
    fake, drv, events = make(banner_after_home=True)
    assert drv.home(timeout=5).ok
    time.sleep(0.4)
    assert drv.confidence is PositionConfidence.KNOWN
    assert not any(k == "position_kept" for k, _ in events)  # nothing to report right after homing
    drv.close()


def test_unexpected_restart_while_moving_is_not_trusted(homed):
    fake, drv, events = homed
    fake.config.speedup = 1.0
    assert drv.move_machine(-30, 0, 0, 600).ok
    time.sleep(0.3)
    with fake._lock:
        fake._reset()  # the controller resets by itself mid-move: ALARM:3
    time.sleep(0.4)
    assert drv.confidence is not PositionConfidence.KNOWN


def test_alarm_latches_and_position_becomes_uncertain(homed):
    fake, drv, events = homed
    fake.config.alarm = True
    r = drv.move_machine(-5, -5, -1, 500)
    assert not r.ok and "ALARM:1" in r.error
    assert drv.confidence is PositionConfidence.UNCERTAIN and drv.alarm
    assert not drv.wait_idle_at(None, timeout=1)[0]
    assert drv.home(timeout=5).ok and drv.confidence is PositionConfidence.KNOWN


def test_long_homing_needs_its_own_timeout():
    fake, drv, _ = make(homing_time_s=1.5)
    assert drv.home(timeout=0.5).error.startswith("no reply")  # what the old 10 s timeout did on a slow machine
    assert drv.confidence is not PositionConfidence.KNOWN
    drv.close()
    fake, drv, _ = make(homing_time_s=1.0)
    assert drv.home(timeout=5).ok
    drv.close()


def test_hold_resume_and_soft_reset(homed):
    fake, drv, _ = homed
    fake.config.speedup = 1.0
    assert drv.move_machine(-20, 0, 0, 600).ok
    time.sleep(0.3)
    drv.realtime(b"!")
    time.sleep(0.15)
    p1 = fake.position()
    time.sleep(0.2)
    assert fake.position() == p1 and fake.state == "Hold"
    drv.realtime(b"~")
    fake.config.speedup = 50.0
    drv.realtime(b"\x18")
    time.sleep(0.3)
    assert drv.confidence is PositionConfidence.UNCERTAIN


def test_jog_and_jog_cancel(homed):
    fake, drv, _ = homed
    fake.config.speedup = 1.0
    assert drv.jog(-10, 0, 0, 300).ok
    time.sleep(0.2)
    drv.realtime(b"\x85")
    time.sleep(0.1)
    x = fake.position()[0]
    assert -10 < x < 0 and fake.state == "Idle"
    assert drv.jog(5, 0, 0, 300).error.startswith("error:15")  # beyond travel


def test_status_loss_and_wco(homed):
    fake, drv, _ = homed
    fake.config.wco = (-10.0, -20.0, -3.0)
    st = None
    for _ in range(15):
        st = drv.wait_status()
    assert st.work_pos is not None and st.work_pos.x == pytest.approx(st.machine_pos.x + 10)
    fake.config.status_loss = True
    time.sleep(0.1)
    assert drv.wait_status(0.3) is None


def test_disconnect_raises_a_fault():
    fake, drv, events = make()
    fake.config.disconnect = True
    time.sleep(0.2)
    assert drv.lost and any(d.get("code") == "cnc-lost" for k, d in events if k == "fault")
    assert not drv.send("G4 P0").ok
    drv.close()


def test_settings_and_build_info_dump(homed):
    fake, drv, _ = homed
    s = drv.read_settings()
    assert s.ok and "$130=290.000" in s.lines
    i = drv.read_build_info()
    assert i.ok and i.lines[0].startswith("[VER:1.1")


def test_soft_reset_while_idle_keeps_the_position(homed):
    fake, drv, events = homed
    assert drv.move_machine(-5, -5, -1, 2000).ok and drv.wait_idle_at(Pose(-5, -5, -1), 10)[0]
    drv.realtime(b"\x18")
    assert drv.confidence is PositionConfidence.UNCERTAIN  # until GRBL is back and reports the same position
    for _ in range(10):
        drv.wait_status(1.0)
    assert drv.confidence is PositionConfidence.KNOWN
    assert any(k == "position_kept" for k, _ in events)
    assert drv.move_machine(-6, -5, -1, 2000).ok and drv.wait_idle_at(Pose(-6, -5, -1), 10)[0]


def test_soft_reset_while_moving_needs_homing(homed):
    fake, drv, _ = homed
    fake.config.speedup = 1.0
    assert drv.move_machine(-20, 0, 0, 600).ok
    time.sleep(0.2)
    drv.realtime(b"\x18")
    for _ in range(10):
        drv.wait_status(1.0)
    assert drv.confidence is PositionConfidence.UNCERTAIN and drv.alarm.startswith("ALARM:3")
    assert drv.unlock().ok
    assert drv.confidence is PositionConfidence.UNCERTAIN  # unlocking does not make a lost position known


def test_soft_reset_after_a_completed_hold_is_kept_on_unlock(homed):
    fake, drv, _ = homed
    fake.config.speedup = 1.0
    assert drv.move_machine(-20, 0, 0, 600).ok
    time.sleep(0.2)
    drv.realtime(b"!")
    for _ in range(5):
        drv.wait_status(1.0)  # Hold:0 = stopped
    drv.realtime(b"\x18")
    for _ in range(10):
        drv.wait_status(1.0)
    assert drv.alarm.startswith("ALARM:3") and drv.confidence is PositionConfidence.UNCERTAIN
    assert drv.unlock().ok
    assert drv.confidence is PositionConfidence.KNOWN


def test_off_grid_target_with_coarse_steps_is_reached():
    """GRBL rounds targets to whole steps; with 80 steps/mm -1.2345 is reported as -1.238 (was a 60 s timeout)."""
    fake, drv, _ = make()
    for k in (100, 101, 102):
        fake.config.settings[k] = "80.000"
    assert drv.home(timeout=5).ok
    assert drv.read_settings().ok
    assert drv.move_machine(-1.2345, -2.3456, -0.0071, 3000).ok
    ok, why = drv.wait_idle_at(Pose(-1.2345, -2.3456, -0.0071), timeout=5)
    assert ok, why
    assert drv.confidence is PositionConfidence.KNOWN
    drv.close()
