import json
import time

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication

from laser_dashboard.app.main_window import MainWindow
from laser_dashboard.application.app_state import AppState
from laser_dashboard.application.command_bus import CommandBus
from laser_dashboard.application.context import AppContext
from laser_dashboard.core.models import (
    AppSnapshot, DeviceHealth, Hold, MachineState, Pose, PositionConfidence, SensorSample, StatusSnapshot,
)
from laser_dashboard.ui.theme import stylesheet

EXPECTED_TABS = ["Setup", "Calibration", "Stone", "Register", "Treat", "Review", "Diagnostics"]


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    app.setStyleSheet(stylesheet())
    return app


@pytest.fixture
def window(qapp, settings, session):
    ctx = AppContext(settings, session, AppState(), CommandBus(session.events))
    w = MainWindow(ctx)
    w.show()
    qapp.processEvents()
    yield w
    w.close()


def events(session):
    return [json.loads(l) for l in (session.path / "events.jsonl").read_text().splitlines()]


def test_seven_tabs_in_workflow_order(window):
    assert [window.tabs.tabText(i) for i in range(window.tabs.count())] == EXPECTED_TABS


def test_tabs_switch_and_log(window, session):
    for i in range(window.tabs.count()):
        window.tabs.setCurrentIndex(i)
    ui = [e["data"]["tab"] for e in events(session) if e["kind"] == "ui"]
    assert ui[-1] == "Diagnostics" and "Treat" in ui


def test_status_strip_and_hold_bar_visible_on_every_tab(window, qapp):
    for i in range(window.tabs.count()):
        window.tabs.setCurrentIndex(i)
        qapp.processEvents()
        assert window.strip.isVisible() and window.hold_bar.isVisible() and window.hold_bar.hold_button.isVisible()
    assert window.strip.keys == ["cnc", "xyz", "position", "sensor", "microscope", "recorder", "calibration", "registration"]


def test_startup_pills_are_red_with_tooltips(window):
    for key in ("cnc", "position", "calibration", "registration"):
        pill = window.strip.pill(key)
        assert pill.property("level") == "bad" and pill.toolTip()
    assert window.strip.pill("recorder").property("level") == "warn"


def test_hold_without_service_is_not_silent(window, session):
    window.hold_bar.hold_button.click()
    assert "NOT delivered" in window.hold_bar.message.text()
    ev = [e for e in events(session) if e["kind"] == "command"][-1]
    assert ev["data"]["type"] == "Hold" and ev["data"]["delivered"] is False


def test_resume_and_reset_post_commands(window, session):
    window.hold_bar.resume_button.click()
    window.hold_bar.reset_button.click()
    types = [e["data"]["type"] for e in events(session) if e["kind"] == "command"]
    assert types == ["Resume", "SoftReset"]


def test_hold_reaches_registered_service(qapp, settings, session):
    bus, got = CommandBus(session.events), []
    bus.register(Hold, got.append)
    w = MainWindow(AppContext(settings, session, AppState(), bus))
    w.show()
    w.hold_bar.hold_button.click()
    assert len(got) == 1 and "NOT delivered" not in w.hold_bar.message.text()
    w.close()


def test_status_strip_follows_state(window, qapp):
    st = StatusSnapshot(time.monotonic(), MachineState.IDLE, Pose(1, 2, 3), Pose(1, 2, 3), 15, PositionConfidence.KNOWN)
    window.ctx.state.update(status=st, sensor=SensorSample(1, time.monotonic(), 5, grams=1.5),
                            microscope=DeviceHealth(True), calibration_valid=True, camera_setup_done=True)
    qapp.processEvents()
    assert window.strip.pill("cnc").property("level") == "ok"
    assert window.strip.pill("cnc").value.text() == "Idle"
    assert window.strip.pill("position").property("level") == "ok"
    assert window.strip.pill("xyz").value.text() == "1.000  2.000  3.000"
    assert window.strip.pill("sensor").value.text() == "1.50 g"
    assert window.strip.pill("calibration").property("level") == "ok"
    window.ctx.state.update(status=StatusSnapshot(time.monotonic(), MachineState.ALARM))
    assert window.strip.pill("cnc").property("level") == "bad"


def test_closing_window_finalises_session(qapp, settings, session):
    w = MainWindow(AppContext(settings, session, AppState(), CommandBus(session.events)))
    w.show()
    w.close()
    assert json.loads((session.path / "manifest.json").read_text())["ended_at"] is not None
    assert events(session)[-1]["kind"] == "session_end"


def test_pill_value_text_colour_follows_level(window, qapp):
    """Regression: child labels were not re-styled when a pill changed level (text stayed red).

    Dark cockpit: a fault shows the fault colour; a normal state shows plain text."""
    from laser_dashboard.ui.theme import COLORS

    bad = window.strip.pill("cnc").value.palette().windowText().color().name()
    window.ctx.state.update(status=StatusSnapshot(time.monotonic(), MachineState.IDLE, Pose(0, 0, 0), None, 15, PositionConfidence.KNOWN))
    qapp.processEvents()
    normal = window.strip.pill("cnc").value.palette().windowText().color().name()
    assert bad == COLORS["bad"].lower() and normal == COLORS["text"].lower()
