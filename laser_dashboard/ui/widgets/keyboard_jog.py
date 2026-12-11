"""Keyboard jog for the whole window: one switch shared by every tab, keys that work wherever the focus is.

The old pad-level keyboard jog only worked while the jog pad had the keyboard focus, so clicking anything
else (or waiting until a dialog took the focus) silently stopped it, and leaving the tab switched it off.
This one watches the keyboard for the whole application, and only steps aside while a text field or spin
box is being typed in, or while a dialog is open.

Keys (the previous dashboard's, plus hold-to-move):
    W / S = Y+ / Y-     A / D = X- / X+     R / F = Z+ / Z-
    tap        0.1 mm     hold: keeps moving slowly (1 mm/s)
    Shift+tap  1 mm       hold: medium (5 mm/s)
    Alt+tap    5 mm       hold: fast (20 mm/s)
    X          Touch (move down until the load cell feels the stone, then back off)
A tap always moves exactly its step. Holding the key longer keeps the axis moving until the key is released;
the motion is sent as short pieces, so even a lost key release stops the machine within a fraction of a second.
Esc stays the window-wide feed hold.
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QAbstractSpinBox, QApplication, QComboBox, QDialog, QLineEdit, QPlainTextEdit, QTextEdit

from laser_dashboard.core.models import Jog, JogCancel

AXES = {
    Qt.Key.Key_D: (1, 0, 0), Qt.Key.Key_A: (-1, 0, 0),
    Qt.Key.Key_W: (0, 1, 0), Qt.Key.Key_S: (0, -1, 0),
    Qt.Key.Key_R: (0, 0, 1), Qt.Key.Key_F: (0, 0, -1),
}
TOUCH_KEY = Qt.Key.Key_X
# modifier -> (tap step mm, hold feed mm/min)
SPEEDS = {"": (0.1, 60.0), "shift": (1.0, 300.0), "alt": (5.0, 1200.0)}
TAP_FEED = 800.0  # mm/min for the tap steps
HOLD_AFTER_MS = 300  # a key held longer than this keeps moving
TICK_MS = 100  # while held: one short jog piece per tick
PIECE_S = 0.25  # each piece is this many seconds of motion (GRBL holds at most two, see JogSender)

HELP = ("Keyboard jog: W/S = Y+/Y-, A/D = X-/X+, R/F = Z+/Z-. Tap = 0.1 mm, Shift = 1 mm, Alt = 5 mm; "
        "hold the key to keep moving (Shift/Alt faster). X = Touch. Works on every tab, except while typing "
        "in a box. Esc = HOLD.")


def _modifier(mods) -> Optional[str]:
    """'' / 'shift' / 'alt', or None for combinations that are not jog keys (Ctrl, Shift+Alt, ...)."""
    m = mods & ~Qt.KeyboardModifier.KeypadModifier
    if m == Qt.KeyboardModifier.NoModifier:
        return ""
    if m == Qt.KeyboardModifier.ShiftModifier:
        return "shift"
    if m == Qt.KeyboardModifier.AltModifier:
        return "alt"
    return None


def _typing() -> bool:
    """A text field, spin box or editable list has the focus: letters belong to it."""
    w = QApplication.focusWidget()
    if isinstance(w, (QLineEdit, QAbstractSpinBox, QTextEdit, QPlainTextEdit)):
        return True
    return isinstance(w, QComboBox) and w.isEditable()


def _dialog_open() -> bool:
    return QApplication.activeModalWidget() is not None or isinstance(QApplication.activeWindow(), QDialog) \
        or QApplication.activeWindow() is None


class KeyboardJog(QObject):
    """One per station: the shared on/off switch and the application-wide key handling."""

    toggled = Signal(bool)

    def __init__(self, ctx, station, parent: QObject | None = None):
        super().__init__(parent)
        self.ctx = ctx
        self.station = station
        self.enabled = False
        self._held: Optional[tuple[int, tuple[int, int, int], str]] = None  # key, direction, modifier
        self._moving = False  # the held key passed HOLD_AFTER_MS: pieces are being sent
        self._hold_timer = QTimer(self)
        self._hold_timer.setSingleShot(True)
        self._hold_timer.timeout.connect(self._start_moving)
        self._tick = QTimer(self)
        self._tick.timeout.connect(self._send_piece)
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

    @classmethod
    def of(cls, ctx, station) -> "KeyboardJog":
        kj = getattr(station, "_keyboard_jog", None)
        if kj is None:
            kj = cls(ctx, station, station)
            station._keyboard_jog = kj
        return kj

    def close(self) -> None:
        """Window closing: stop listening to the keyboard (the filter is on the whole application)."""
        self._release_quietly()
        self.enabled = False
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)

    def set_enabled(self, on: bool) -> None:
        on = bool(on)
        if on == self.enabled:
            return
        self.enabled = on
        if not on:
            self._release()
        self.toggled.emit(on)

    # ------------------------------------------------------------------ events
    def eventFilter(self, obj, ev) -> bool:  # noqa: N802 - Qt API
        if not self.enabled and self._held is None:
            return False
        try:
            return self._filter(ev)
        except Exception:  # noqa: BLE001 - a key handler must never break the application's event loop
            self._release_quietly()
            return False

    def _release_quietly(self) -> None:
        self._hold_timer.stop()
        self._tick.stop()
        self._held, self._moving = None, False

    def _filter(self, ev) -> bool:
        t = ev.type()
        if t in (QEvent.Type.ApplicationDeactivate, QEvent.Type.WindowDeactivate) and self._held is not None:
            self._release()
            return False
        if t not in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease, QEvent.Type.ShortcutOverride):
            return False
        if not self.enabled:
            return False
        key = ev.key()
        if t == QEvent.Type.KeyRelease:
            if self._held is not None and key == self._held[0] and not ev.isAutoRepeat():
                self._release()
                return True
            return False
        mod = _modifier(ev.modifiers())
        if mod is None or (key not in AXES and not (key == TOUCH_KEY and mod == "")):
            return False
        if _typing() or _dialog_open():
            return False
        if t == QEvent.Type.ShortcutOverride:
            ev.accept()  # the key is ours: no tab shortcut takes it
            return True
        if ev.isAutoRepeat():
            return True  # holding is handled by the timers, not by the key repeat
        if key == TOUCH_KEY:
            self._release()
            self.station.touch_here()
            return True
        self._press(key, AXES[key], mod)
        return True

    # ------------------------------------------------------------------ motion
    def _press(self, key: int, d: tuple[int, int, int], mod: str) -> None:
        if self._held is not None:
            self._release()
        step, _ = SPEEDS[mod]
        self._held = (key, d, mod)
        self._moving = False
        self.ctx.bus.post(Jog(d[0] * step, d[1] * step, d[2] * step, TAP_FEED))
        self._hold_timer.start(HOLD_AFTER_MS)

    def _start_moving(self) -> None:
        if self._held is None:
            return
        self._moving = True
        self._send_piece()
        self._tick.start(TICK_MS)

    def _send_piece(self) -> None:
        if self._held is None:
            self._tick.stop()
            return
        _, d, mod = self._held
        feed = SPEEDS[mod][1]
        dist = feed / 60.0 * PIECE_S
        self.station.jog(d[0] * dist, d[1] * dist, d[2] * dist, feed, quiet=True)

    def _release(self) -> None:
        self._hold_timer.stop()
        self._tick.stop()
        moving, self._held, self._moving = self._moving, None, False
        if moving:
            self.ctx.bus.post(JogCancel())  # a tap is left to finish its exact step
