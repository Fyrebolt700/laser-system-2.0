"""Small reusable widgets: force plot, jog pad, labelled value rows."""

from __future__ import annotations

import collections
import time
from typing import Optional

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QKeyEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout,
    QWidget,
)


class ForcePlot(QWidget):
    """Load-cell grams over the last `window_s` seconds. Drawn with QPainter (no plotting library)."""

    def __init__(self, window_s: float = 20.0, parent: QWidget | None = None):
        super().__init__(parent)
        self.window_s = window_s
        self.data: collections.deque[tuple[float, float]] = collections.deque(maxlen=4000)
        self.reference: Optional[float] = None
        self.setMinimumHeight(120)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

    def add(self, t: float, grams: Optional[float]) -> None:
        if grams is None:
            return
        self.data.append((t, grams))
        self.update()

    def paintEvent(self, ev: QPaintEvent) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#0d1117"))
        now = time.monotonic()
        pts = [(t, g) for t, g in self.data if now - t <= self.window_s]
        w, h = self.width(), self.height()
        p.setPen(QColor("#8b949e"))
        if len(pts) < 2:
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "no load-cell data")
            return
        gs = [g for _, g in pts]
        lo, hi = min(gs), max(gs)
        if self.reference is not None:
            lo, hi = min(lo, self.reference), max(hi, self.reference)
        pad = max(0.5, (hi - lo) * 0.15)
        lo, hi = lo - pad, hi + pad

        def P(t: float, g: float) -> QPointF:
            return QPointF(w * (1 - (now - t) / self.window_s), h * (1 - (g - lo) / (hi - lo)))

        p.drawText(4, 12, f"{hi:.2f} g")
        p.drawText(4, h - 4, f"{lo:.2f} g")
        if self.reference is not None:
            p.setPen(QPen(QColor("#d29922"), 1, Qt.PenStyle.DashLine))
            y = P(now, self.reference).y()
            p.drawLine(0, int(y), w, int(y))
        p.setPen(QPen(QColor("#58a6ff"), 1.5))
        for a, b in zip(pts, pts[1:]):
            p.drawLine(P(*a), P(*b))


class JogPad(QGroupBox):
    """Jog buttons plus optional keyboard jog.

    Keyboard jog works only while "Keyboard jog" is ticked and the pad has keyboard focus (ticking it gives it
    focus; it switches itself off when the tab is left). W/S = Y+/Y-, A/D = X-/X+, R/F = Z+/Z-: each key press
    jogs one step of the chosen size and releasing the key cancels the jog, so a large step stops when you let go.
    Holding a key does not repeat. [ and ] change the step size; Space or Esc stops.
    """

    jogRequested = Signal(float, float, float, float)  # dx, dy, dz, feed
    stopRequested = Signal()

    STEPS = ("0.01", "0.05", "0.1", "0.5", "1", "5", "10")
    KEYS = {
        Qt.Key.Key_D: (1, 0, 0), Qt.Key.Key_A: (-1, 0, 0),
        Qt.Key.Key_W: (0, 1, 0), Qt.Key.Key_S: (0, -1, 0),
        Qt.Key.Key_R: (0, 0, 1), Qt.Key.Key_F: (0, 0, -1),
    }

    def __init__(self, parent: QWidget | None = None):
        super().__init__("Jog (machine coordinates)", parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        g = QGridLayout(self)
        self.step = QComboBox()
        self.step.addItems(self.STEPS)
        self.step.setCurrentText("0.1")
        self.feed = QDoubleSpinBox()
        self.feed.setRange(10, 3000)
        self.feed.setValue(800)
        self.feed.setSuffix(" mm/min")
        btn = {}
        for name, (r, c) in {"Y+": (0, 1), "X-": (1, 0), "X+": (1, 2), "Y-": (2, 1), "Z+": (0, 4), "Z-": (2, 4)}.items():
            b = QPushButton(name)
            b.setMinimumWidth(48)
            g.addWidget(b, r, c)
            btn[name] = b
        stop = QPushButton("Stop")
        g.addWidget(stop, 1, 1)
        g.addWidget(QLabel("Step mm"), 3, 0)
        g.addWidget(self.step, 3, 1, 1, 2)
        g.addWidget(self.feed, 3, 3, 1, 2)
        dirs = {"X+": (1, 0, 0), "X-": (-1, 0, 0), "Y+": (0, 1, 0), "Y-": (0, -1, 0), "Z+": (0, 0, 1), "Z-": (0, 0, -1)}
        for name, d in dirs.items():
            btn[name].clicked.connect(lambda _=False, d=d: self._jog(*d))
        stop.clicked.connect(lambda _=False: self.stopRequested.emit())
        keys = {"X+": "D", "X-": "A", "Y+": "W", "Y-": "S", "Z+": "R", "Z-": "F"}
        for name, k in keys.items():
            btn[name].setToolTip(f"Key {k} (with Keyboard jog on)")
        self.keyboard = QCheckBox("Keyboard jog  (W A S D, R F; [ ] step; Space stops)")
        self.keyboard.toggled.connect(self._keyboard_toggled)
        g.addWidget(self.keyboard, 4, 0, 1, 5)
        # Letters must reach the pad, not the step box (which would search its items) or a button.
        for w in (*btn.values(), stop, self.step, self.feed, self.keyboard):
            w.setFocusPolicy(Qt.FocusPolicy.NoFocus if w is not self.feed else Qt.FocusPolicy.ClickFocus)

    def _jog(self, x: int, y: int, z: int) -> None:
        s = float(self.step.currentText())
        self.jogRequested.emit(x * s, y * s, z * s, self.feed.value())

    # ------------------------------------------------------------------ keyboard jog
    def _keyboard_toggled(self, on: bool) -> None:
        self.setTitle("Jog (machine coordinates)" + ("  KEYBOARD JOG ON" if on else ""))
        if on:
            self.setFocus()

    def keyPressEvent(self, ev: QKeyEvent) -> None:
        if not self.keyboard.isChecked() or ev.modifiers() & ~Qt.KeyboardModifier.KeypadModifier:
            return super().keyPressEvent(ev)
        key = ev.key()
        if key in (Qt.Key.Key_Space, Qt.Key.Key_Escape):
            self.stopRequested.emit()
        elif key in self.KEYS:
            if not ev.isAutoRepeat():
                self._jog(*self.KEYS[key])
        elif key in (Qt.Key.Key_BracketLeft, Qt.Key.Key_BracketRight):
            i = self.step.currentIndex() + (1 if key == Qt.Key.Key_BracketRight else -1)
            self.step.setCurrentIndex(max(0, min(self.step.count() - 1, i)))
        else:
            return super().keyPressEvent(ev)
        ev.accept()

    def keyReleaseEvent(self, ev: QKeyEvent) -> None:
        if self.keyboard.isChecked() and ev.key() in self.KEYS and not ev.isAutoRepeat():
            self.stopRequested.emit()  # GRBL ignores a jog cancel when nothing is jogging
            ev.accept()
            return
        super().keyReleaseEvent(ev)

    def focusOutEvent(self, ev) -> None:
        if self.keyboard.isChecked():
            self.stopRequested.emit()  # a held key's release would go elsewhere
        super().focusOutEvent(ev)

    def hideEvent(self, ev) -> None:
        self.keyboard.setChecked(False)
        super().hideEvent(ev)


def group(title: str, *widgets: QWidget, horizontal: bool = False) -> QGroupBox:
    box = QGroupBox(title)
    lay = QHBoxLayout(box) if horizontal else QVBoxLayout(box)
    for w in widgets:
        lay.addWidget(w)
    return box


def row(*widgets: QWidget, stretch: bool = True) -> QWidget:
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    for x in widgets:
        lay.addWidget(x)
    if stretch:
        lay.addStretch(1)
    return w


def label(text: str = "", wrap: bool = True, name: str = "") -> QLabel:
    lb = QLabel(text)
    lb.setWordWrap(wrap)
    lb.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    if name:
        lb.setObjectName(name)
    return lb


def button(text: str, slot=None, tip: str = "") -> QPushButton:
    b = QPushButton(text)
    if slot is not None:
        b.clicked.connect(lambda _=False: slot())
    if tip:
        b.setToolTip(tip)
    return b
