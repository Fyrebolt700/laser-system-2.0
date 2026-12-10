"""Keyboard: Esc = HOLD, Ctrl+N = tab, Space = Next (Treat tab only, obeys the busy guard), keyboard jog on the pad."""

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit

from laser_dashboard.app.main_window import MainWindow
from laser_dashboard.application.app_state import AppState
from laser_dashboard.application.command_bus import CommandBus
from laser_dashboard.application.context import AppContext
from laser_dashboard.application.station import Station
from laser_dashboard.core.models import Hold
from laser_dashboard.ui.widgets.controls import JogPad


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(qapp, settings, session, tmp_path):
    ctx = AppContext(settings, session, AppState(), CommandBus(session.events))
    st = Station(ctx, sim=True)
    st.store.root = tmp_path / "calibration"
    w = MainWindow(ctx, st)
    w.force_close = True
    w.show()
    w.activateWindow()
    QTest.qWaitForWindowActive(w)
    yield w
    w.close()
    qapp.processEvents()


def tab_index(w, title):
    return next(i for i in range(w.tabs.count()) if w.tabs.tabText(i) == title)


def test_escape_posts_hold_and_ctrl_digits_switch_tabs(window, monkeypatch):
    posted = []
    monkeypatch.setattr(window, "post", lambda c: posted.append(c) or True)
    QTest.keyClick(window, Qt.Key.Key_Escape)
    assert [type(c) for c in posted] == [Hold]
    QTest.keyClick(window, Qt.Key.Key_3, Qt.KeyboardModifier.ControlModifier)
    assert window.tabs.currentIndex() == 2


def test_space_is_next_only_on_treat_and_only_when_enabled(window, qapp, monkeypatch):
    calls = []
    monkeypatch.setattr(window.station, "next_pulse", lambda *a: calls.append(a))
    treat = window.pages[tab_index(window, "Treat")]

    window.tabs.setCurrentIndex(0)  # Setup: Space does nothing
    QTest.keyClick(window.tabs.currentWidget(), Qt.Key.Key_Space)
    assert calls == []

    window.tabs.setCurrentIndex(tab_index(window, "Treat"))
    treat.table.setFocus()
    qapp.processEvents()
    QTest.keyClick(treat.table, Qt.Key.Key_Space)
    assert len(calls) == 1

    treat.b_next.setEnabled(False)  # busy guard: a routine is running
    QTest.keyClick(treat.table, Qt.Key.Key_Space)
    assert len(calls) == 1
    treat.b_next.setEnabled(True)

    note = treat.findChildren(QLineEdit)[0]  # typing a note: Space is a space
    note.setFocus()
    QTest.keyClick(note, Qt.Key.Key_Space)
    assert len(calls) == 1


def test_keyboard_jog(qapp):
    pad = JogPad()
    pad.show()
    jogs, stops = [], []
    pad.jogRequested.connect(lambda *a: jogs.append(a))
    pad.stopRequested.connect(lambda: stops.append(1))

    QTest.keyPress(pad, Qt.Key.Key_D)  # off by default
    assert jogs == []

    pad.keyboard.setChecked(True)
    pad.step.setCurrentText("1")
    QTest.keyPress(pad, Qt.Key.Key_D)
    held = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_D, Qt.KeyboardModifier.NoModifier, "d", True)  # auto-repeat
    QApplication.sendEvent(pad, held)
    assert jogs == [(1.0, 0.0, 0.0, pad.feed.value())]
    QTest.keyRelease(pad, Qt.Key.Key_D)
    assert stops == [1]

    QTest.keyClick(pad, Qt.Key.Key_W)
    QTest.keyClick(pad, Qt.Key.Key_F)
    assert jogs[1][:3] == (0.0, 1.0, 0.0) and jogs[2][:3] == (0.0, 0.0, -1.0)

    QTest.keyClick(pad, Qt.Key.Key_BracketRight)
    assert pad.step.currentText() == "5"
    QTest.keyClick(pad, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)  # modifiers: not a jog
    assert len(jogs) == 3

    pad.hide()
    assert not pad.keyboard.isChecked()


def test_space_on_the_treat_jog_pad_stops_the_jog_and_is_not_next(window, qapp, monkeypatch):
    """Jogging now exists on the Treat tab too: with keyboard jog on, Space must never mark a pulse fired."""
    calls, stops = [], []
    monkeypatch.setattr(window.station, "next_pulse", lambda *a: calls.append(a))
    window.tabs.setCurrentIndex(tab_index(window, "Treat"))
    treat = window.pages[tab_index(window, "Treat")]
    pad = treat.motion_panel.jog
    pad.stopRequested.connect(lambda: stops.append(1))
    pad.keyboard.setChecked(True)
    qapp.processEvents()
    QTest.keyClick(pad, Qt.Key.Key_Space)
    assert calls == [] and stops


def test_every_tab_with_the_microscope_can_jog(window):
    for title in ("Setup", "Calibration", "Register", "Treat"):
        assert window.pages[tab_index(window, title)].motion_panel.jog is not None
