"""Main window: status strip on top, seven tabs, Hold bar at the bottom. UI only: it reads AppState and posts commands."""

from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCloseEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import QFrame, QMainWindow, QMessageBox, QScrollArea, QTabWidget, QVBoxLayout, QWidget

from laser_dashboard import COMMIT
from laser_dashboard.application.context import AppContext
from laser_dashboard.application.events import EventKind
from laser_dashboard.application.status import build_indicators
from laser_dashboard.core.models import Command, Hold, Resume, SoftReset
from laser_dashboard.ui.tabs import ALL_TABS
from laser_dashboard.ui.widgets.hold_bar import HoldBar
from laser_dashboard.ui.widgets.status_strip import StatusStrip

REFRESH_MS = 250  # keeps sensor age current even when nothing changes


class MainWindow(QMainWindow):
    def __init__(self, ctx: AppContext, station=None):
        super().__init__()
        self.ctx = ctx
        self.station = station
        sim = station is not None and station.bench is not None
        self.setWindowTitle("Laser Dashboard 3.0" + (f"  ({COMMIT})" if COMMIT else "") + ("  [SIMULATOR]" if sim else ""))
        # A 1366 x 768 laptop at 125 % scaling has about 1090 x 610 usable pixels: the window must fit, and
        # every page scrolls (below) instead of squeezing its boxes when the screen is smaller than the page.
        self.setMinimumSize(800, 480)
        avail = self.screen().availableGeometry() if self.screen() is not None else None
        if avail is not None and (avail.width() < 1400 or avail.height() < 860):
            self.resize(min(1400, avail.width()), min(860, avail.height()))
        else:
            self.resize(1400, 860)

        self.strip = StatusStrip()
        self.tabs = QTabWidget()
        self.hold_bar = HoldBar(ctx.session.session_id, str(ctx.session.path))

        self.tabs.setDocumentMode(True)
        self.tabs.tabBar().setDrawBase(False)
        self.tabs.tabBar().setFocusPolicy(Qt.FocusPolicy.NoFocus)  # the arrow keys move between pulses, not tabs
        central = QWidget()
        lay = QVBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)  # strip and hold bar run edge to edge
        lay.setSpacing(0)
        lay.addWidget(self.strip)
        body = QVBoxLayout()
        body.setContentsMargins(12, 6, 12, 0)
        body.addWidget(self.tabs)
        lay.addLayout(body, 1)
        lay.addWidget(self.hold_bar)
        self.setCentralWidget(central)

        self.pages = []  # the tab objects; self.tabs holds them inside scroll areas
        for tab_cls in ALL_TABS:
            page = tab_cls(ctx, station)
            page.setMinimumSize(page.minimumSizeHint())  # never squeezed below what its layout needs
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setWidget(page)
            self.pages.append(page)
            self.tabs.addTab(scroll, tab_cls.title)
        self.tabs.currentChanged.connect(self._on_tab_changed)

        self.hold_bar.holdRequested.connect(lambda: self.post(Hold()))
        self.hold_bar.resumeRequested.connect(lambda: self.post(Resume()))
        self.hold_bar.softResetRequested.connect(lambda: self.post(SoftReset()))

        self.hold_bar.screenshotRequested.connect(self.take_screenshot)
        shot_key = QShortcut(QKeySequence(Qt.Key.Key_F12), self)
        shot_key.setAutoRepeat(False)
        shot_key.activated.connect(self.take_screenshot)
        if station is not None:
            station.overrideRequested.connect(self._ask_override)
            station.tabRequested.connect(self._open_tab)

        # Keyboard: Esc = HOLD from anywhere in the window (only ever stops motion); Ctrl+1..7 = tabs.
        # F12 = screenshot.
        # Nothing that starts motion has a window-wide key (see the Treat tab and the jog pad for theirs).
        hold_key = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        hold_key.setAutoRepeat(False)
        hold_key.activated.connect(lambda: self.post(Hold()))
        self.hold_bar.hold_button.setToolTip("Feed hold (Esc)")
        for i in range(self.tabs.count()):
            QShortcut(QKeySequence(f"Ctrl+{i + 1}"), self).activated.connect(
                lambda i=i: self.tabs.setCurrentIndex(i))
            self.tabs.setTabToolTip(i, f"Ctrl+{i + 1}")

        ctx.state.changed.connect(self.refresh)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self._timer.start(REFRESH_MS)

        if station is None:
            ctx.state.update(last_message="Ready. No devices (started without a station).")
        else:
            ctx.state.update(last_message="Ready. Setup: connect the CNC, load cell and microscope, then Home."
                             + ("  SIMULATOR: press 'Connect SIMULATOR'." if sim else "")
                             + (f"  {station.default_note}" if station.default_note else ""))
        self.refresh()

    def post(self, command: Command) -> bool:
        """Send a command via the bus. If nothing handled it, say so on screen; never look like success."""
        delivered = self.ctx.bus.post(command)
        name = type(command).__name__
        if not delivered:
            self.ctx.state.update(last_message=f"{name} was NOT delivered: no CNC service is connected.")
        elif self.station is not None and not self.station.motion.connected and command.realtime:
            self.ctx.state.update(last_message=f"{name}: the CNC is not connected, nothing was sent.")
        return delivered

    def take_screenshot(self) -> Optional[Path]:
        """Save what the window shows now as a PNG in the session folder (screenshots/)."""
        folder = self.ctx.session.path / "screenshots"
        tab = self.tabs.tabText(self.tabs.currentIndex())
        path = folder / f"{datetime.now():%Y-%m-%d_%H%M%S_%f}_{tab}.png"
        picture = self.grab()
        try:
            folder.mkdir(parents=True, exist_ok=True)
            ok = picture.save(str(path))
        except OSError:
            ok = False
        text = f"Screenshot saved: {path}" if ok else f"Screenshot could NOT be saved in {folder}"
        self.ctx.state.update(last_message=text)
        self.ctx.session.events.append(EventKind.UI, action="screenshot", ok=ok, file=path.name)
        return path if ok else None

    def _ask_override(self, block, override: Callable[[], None]) -> None:
        """A check stopped the operator: say what it is and let them decide."""
        box = QMessageBox(QMessageBox.Icon.Warning, "Check failed: continue anyway?", block.reason, parent=self)
        box.setInformativeText(f"If you override: {block.effect}\n\nThe override is written in the session record.")
        yes = box.addButton("Override and continue", QMessageBox.ButtonRole.AcceptRole)
        no = box.addButton("Stop here", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(no)  # a second press of Space or Enter must not override by accident
        box.setEscapeButton(no)
        box.exec()
        if box.clickedButton() is yes:
            override()

    def refresh(self, *_args) -> None:
        snap = self.ctx.state.snapshot
        self.strip.set_indicators(build_indicators(snap, time.monotonic(), self.ctx.settings.sensor.stale_after_s))
        self.hold_bar.set_message(snap.last_message)

    def _open_tab(self, title: str) -> None:
        """The station finished a step and the next one is on another tab."""
        for i, page in enumerate(self.pages):
            if page.title == title:
                page.open_next_step()
                self.tabs.setCurrentIndex(i)

    def _on_tab_changed(self, index: int) -> None:
        self.ctx.session.events.append(EventKind.UI, action="tab_changed", tab=self.tabs.tabText(index))
        if self.station is not None:
            self.pages[index].on_shown()

    def closeEvent(self, event: QCloseEvent) -> None:
        st = self.station
        if st is not None and st.treat is not None and not st.treat.run.finished and self.isVisible() \
                and not getattr(self, "force_close", False):
            ans = QMessageBox.question(self, "Treatment not finished",
                                       "Pulses are still pending. Close anyway? (The run can be resumed from this session folder.)")
            if ans != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        self._timer.stop()
        kj = getattr(st, "_keyboard_jog", None)
        if kj is not None:
            kj.close()
        if st is not None:
            st.shutdown()
        self.ctx.session.close()
        super().closeEvent(event)
