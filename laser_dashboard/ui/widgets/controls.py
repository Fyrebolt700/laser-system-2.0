"""Small reusable widgets: force plot, pulse track, jog pad, side column, and the label/button/row helpers."""

from __future__ import annotations

import collections
import time
from typing import Optional

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QKeyEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QBoxLayout, QCheckBox, QComboBox, QDoubleSpinBox, QFrame, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from laser_dashboard.ui.theme import COLORS, OUTCOME, font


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
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.fillRect(self.rect(), QColor(COLORS["well"]))
        now = time.monotonic()
        pts = [(t, g) for t, g in self.data if now - t <= self.window_s]
        w, h = self.width(), self.height()
        p.setFont(font("display", 12))
        p.setPen(QColor(COLORS["text_dim"]))
        if len(pts) < 2:
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "No load-cell data. Connect the load cell on this tab")
            return
        gs = [g for _, g in pts]
        lo, hi = min(gs), max(gs)
        if self.reference is not None:
            lo, hi = min(lo, self.reference), max(hi, self.reference)
        pad = max(0.5, (hi - lo) * 0.15)
        lo, hi = lo - pad, hi + pad

        def P(t: float, g: float) -> QPointF:
            return QPointF(w * (1 - (now - t) / self.window_s), h * (1 - (g - lo) / (hi - lo)))

        if lo < 0 < hi:  # zero line: where the tare put the load
            p.setPen(QPen(QColor(COLORS["border"]), 1))
            y0 = P(now, 0.0).y()
            p.drawLine(QPointF(0, y0), QPointF(w, y0))
        if self.reference is not None:
            p.setPen(QPen(QColor(COLORS["warn"]), 1, Qt.PenStyle.DashLine))
            y = P(now, self.reference).y()
            p.drawLine(QPointF(0, y), QPointF(w, y))
        p.setPen(QPen(QColor(COLORS["optic_ink"]), 1.5))
        for a, b in zip(pts, pts[1:]):
            p.drawLine(P(*a), P(*b))
        p.setPen(QColor(COLORS["text_dim"]))
        p.drawText(6, 15, f"{hi:.2f} g")
        p.drawText(6, h - 6, f"{lo:.2f} g")
        p.drawText(QRectF(0, h - 20, w - 6, 16), Qt.AlignmentFlag.AlignRight, f"last {self.window_s:.0f} s   now {pts[-1][1]:+.2f} g")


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
        stop.setToolTip("Stop the jog (Space with Keyboard jog on)")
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
        self.keyboard = QCheckBox("Keyboard jog")
        self.keyboard.setToolTip("W/S = Y+/Y-, A/D = X-/X+, R/F = Z+/Z-; [ and ] change the step; Space stops")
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
        self.setTitle("Jog (machine coordinates)" + (": keyboard jog on" if on else ""))
        if on:
            self.setFocus()

    def event(self, ev) -> bool:
        # With keyboard jog on, the pad's keys must reach the pad and not a tab's shortcut: on the Treat tab
        # Space is "Next (fired)", but here it means "stop the jog". Esc stays the window-wide HOLD.
        if ev.type() == QEvent.Type.ShortcutOverride and self.keyboard.isChecked() and not (
                ev.modifiers() & ~Qt.KeyboardModifier.KeypadModifier):
            if ev.key() in self.KEYS or ev.key() in (Qt.Key.Key_Space, Qt.Key.Key_BracketLeft, Qt.Key.Key_BracketRight):
                ev.accept()
                return True
        return super().event(ev)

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


class PulseTrack(QWidget):
    """One segment per pulse, in firing order: done, skipped, pending; the current pulse is outlined.

    Shows the whole run at a glance (where you are, what was skipped) without reading the table.
    """

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.outcomes: list[str] = []
        self.current: Optional[int] = None  # index into outcomes
        self.setMinimumHeight(18)
        self.setMaximumHeight(18)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_run(self, outcomes: list[str], current: Optional[int]) -> None:
        self.outcomes, self.current = outcomes, current
        done = outcomes.count("done")
        skipped = outcomes.count("skipped")
        self.setToolTip(f"{done} done, {skipped} skipped, {len(outcomes) - done - skipped} pending")
        self.update()

    def paintEvent(self, ev: QPaintEvent) -> None:
        n = len(self.outcomes)
        if n == 0:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        gap = 2.0 if w / n >= 6 else 0.0
        seg = (w - gap * (n - 1)) / n
        for i, oc in enumerate(self.outcomes):
            x = i * (seg + gap)
            r = QRectF(x, 4, max(seg, 1.0), h - 8)
            col = QColor(OUTCOME[oc]) if oc != "pending" else QColor(COLORS["raised_hi"])
            p.fillRect(r, col)
            if i == self.current:
                p.setPen(QPen(QColor(COLORS["optic_ink"]), 2))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRect(QRectF(x - 1, 1, max(seg, 1.0) + 2, h - 2))


def side_column(outer: QBoxLayout, width: int = 430) -> QVBoxLayout:
    """A fixed-width, vertically scrolling column for a tab's controls; returns its layout.

    Controls keep their natural size (nothing is squeezed or clipped on a small laptop screen); the
    image beside the column takes the rest of the width.
    """
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setFixedWidth(width)
    inner = QWidget()
    inner.setObjectName("Column")
    lay = QVBoxLayout(inner)
    lay.setContentsMargins(0, 0, 12, 0)
    lay.setSpacing(10)
    area.setWidget(inner)
    outer.addWidget(area, 0)
    return lay


def group(title: str, *widgets: QWidget, horizontal: bool = False) -> QGroupBox:
    box = QGroupBox(title)
    lay = QHBoxLayout(box) if horizontal else QVBoxLayout(box)
    lay.setContentsMargins(12, 10, 12, 12)
    lay.setSpacing(8)
    for w in widgets:
        lay.addWidget(w)
    return box


def row(*widgets: QWidget, stretch: bool = True) -> QWidget:
    w = QWidget()
    w.setObjectName("Column")
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(8)
    for x in widgets:
        lay.addWidget(x)
    if stretch:
        lay.addStretch(1)
    return w


def tab_layout(widget: QWidget) -> QHBoxLayout:
    """The outer layout of a tab: controls column on the left, images on the right."""
    lay = QHBoxLayout(widget)
    lay.setContentsMargins(12, 12, 12, 12)
    lay.setSpacing(14)
    return lay


def label(text: str = "", wrap: bool = True, name: str = "") -> QLabel:
    lb = QLabel(text)
    lb.setWordWrap(wrap)
    lb.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    if name:
        lb.setObjectName(name)
    return lb


def button(text: str, slot=None, tip: str = "", kind: str = "") -> QPushButton:
    """kind: "" (normal), "Primary" (the one main action of a screen), "Quiet" (secondary tools),
    "Sim" (simulator-only helpers, dashed so they are never mistaken for a real control)."""
    b = QPushButton(text)
    if kind:
        b.setObjectName(kind)
    if slot is not None:
        b.clicked.connect(lambda _=False: slot())
    if tip:
        b.setToolTip(tip)
    return b
