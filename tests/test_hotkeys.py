"""Keyboard: Esc = HOLD, Ctrl+N = tab, Space = Next (Treat tab only, obeys the busy guard), window-wide keyboard jog."""

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit

from laser_dashboard.app.main_window import MainWindow
from laser_dashboard.application.app_state import AppState
from laser_dashboard.application.command_bus import CommandBus
from laser_dashboard.application.context import AppContext
from laser_dashboard.application.station import Station
from laser_dashboard.core.models import Hold, Jog, JogCancel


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


def _jogs(window, monkeypatch):
    """Record the Jog / JogCancel commands the window posts, and the held-key pieces sent to the station."""
    posted, pieces = [], []
    bus = window.ctx.bus
    real = bus.post
    monkeypatch.setattr(bus, "post", lambda c: posted.append(c) or real(c))
    monkeypatch.setattr(window.station, "jog", lambda *a, **k: pieces.append(a) or True)
    monkeypatch.setattr(window.station, "touch_here", lambda *a: posted.append("touch"))
    return posted, pieces


def test_keyboard_jog_taps_with_the_old_modifiers(window, qapp, monkeypatch):
    posted, _ = _jogs(window, monkeypatch)
    pad = window.pages[0].motion_panel.jog
    target = window.tabs.currentWidget()
    QTest.keyClick(target, Qt.Key.Key_D)  # off by default
    assert posted == []

    pad.keyboard.setChecked(True)
    QTest.keyClick(target, Qt.Key.Key_D)
    QTest.keyClick(target, Qt.Key.Key_W, Qt.KeyboardModifier.ShiftModifier)
    QTest.keyClick(target, Qt.Key.Key_F, Qt.KeyboardModifier.AltModifier)
    QTest.keyClick(target, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)  # Ctrl: not a jog
    jogs = [(c.dx, c.dy, c.dz) for c in posted if isinstance(c, Jog)]
    assert jogs == [(0.1, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, -5.0)]
    assert not any(isinstance(c, JogCancel) for c in posted)  # a tap finishes its exact step

    QTest.keyClick(target, Qt.Key.Key_X)
    assert posted[-1] == "touch"


def test_keyboard_jog_hold_keeps_moving_until_release(window, qapp, monkeypatch):
    posted, pieces = _jogs(window, monkeypatch)
    window.pages[0].motion_panel.jog.keyboard.setChecked(True)
    target = window.tabs.currentWidget()
    QTest.keyPress(target, Qt.Key.Key_S, Qt.KeyboardModifier.ShiftModifier)
    QTest.qWait(700)
    assert pieces[0] == (0.0, -1.0, 0.0, 800.0)  # the tap step first (through the bus)
    held = pieces[1:]
    assert len(held) >= 3 and all(p[1] < 0 and p[0] == 0 and p[3] == 300.0 for p in held)
    QTest.keyRelease(target, Qt.Key.Key_S, Qt.KeyboardModifier.ShiftModifier)
    assert isinstance(posted[-1], JogCancel)
    n = len(pieces)
    QTest.qWait(300)
    assert len(pieces) == n  # nothing after the release


def test_keyboard_jog_is_one_switch_for_every_tab_and_survives_leaving_it(window, qapp, monkeypatch):
    posted, _ = _jogs(window, monkeypatch)
    pads = [window.pages[tab_index(window, t)].motion_panel.jog for t in ("Setup", "Calibration", "Register", "Treat")]
    pads[0].keyboard.setChecked(True)
    assert all(p.keyboard.isChecked() for p in pads)
    window.tabs.setCurrentIndex(tab_index(window, "Treat"))
    qapp.processEvents()
    window.tabs.setCurrentIndex(tab_index(window, "Calibration"))
    qapp.processEvents()
    QTest.keyClick(window.tabs.currentWidget(), Qt.Key.Key_R)  # focus anywhere: still works
    assert [(c.dz) for c in posted if isinstance(c, Jog)] == [0.1]
    pads[2].keyboard.setChecked(False)
    assert not any(p.keyboard.isChecked() for p in pads)


def test_keyboard_jog_leaves_text_boxes_alone(window, qapp, monkeypatch):
    posted, _ = _jogs(window, monkeypatch)
    window.pages[0].motion_panel.jog.keyboard.setChecked(True)
    window.tabs.setCurrentIndex(tab_index(window, "Treat"))
    treat = window.pages[tab_index(window, "Treat")]
    note = treat.findChildren(QLineEdit)[0]
    note.setFocus()
    qapp.processEvents()
    QTest.keyClicks(note, "wasd")
    assert note.text().endswith("wasd") and not any(isinstance(c, Jog) for c in posted)


def test_space_stays_next_on_treat_with_keyboard_jog_on(window, qapp, monkeypatch):
    """Keyboard jog no longer uses Space (releasing the key stops), so Space keeps meaning Next on Treat."""
    calls = []
    monkeypatch.setattr(window.station, "next_pulse", lambda *a: calls.append(a))
    window.pages[0].motion_panel.jog.keyboard.setChecked(True)
    window.tabs.setCurrentIndex(tab_index(window, "Treat"))
    treat = window.pages[tab_index(window, "Treat")]
    treat.table.setFocus()
    qapp.processEvents()
    QTest.keyClick(treat.table, Qt.Key.Key_Space)
    assert len(calls) == 1


def test_every_tab_with_the_microscope_can_jog(window):
    for title in ("Setup", "Calibration", "Register", "Treat"):
        assert window.pages[tab_index(window, title)].motion_panel.jog is not None
