from laser_dashboard.application.app_state import AppState
from laser_dashboard.core.models import DeviceHealth


def test_update_emits_only_on_change():
    state, seen = AppState(), []
    state.changed.connect(seen.append)
    state.update(calibration_valid=True)
    state.update(calibration_valid=True)  # no change
    state.update(microscope=DeviceHealth(True, "ok"))
    assert len(seen) == 2 and seen[-1].microscope.connected
    assert state.snapshot is seen[-1]


def test_snapshot_is_immutable_replace():
    state = AppState()
    before = state.snapshot
    state.update(last_message="x")
    assert before.last_message == "" and state.snapshot.last_message == "x"
