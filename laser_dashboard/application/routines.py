"""RoutineRunner (design section 7): linear routines on one worker thread, with a cancel token.

A routine is a plain function `fn(token, progress) -> result`. It calls the services'
blocking APIs, checks `token` between steps, and reports progress text. Only one routine
runs at a time: motion is never commanded from two places at once. The result (or the
exception text) is delivered on the UI thread through the `finished` signal.
"""

from __future__ import annotations

import logging
import threading
import traceback
from dataclasses import dataclass
from typing import Any, Callable, Optional

from PySide6.QtCore import QObject, Signal

log = logging.getLogger("laser_dashboard.routines")


class Cancelled(Exception):
    pass


class CancelToken:
    def __init__(self) -> None:
        self._ev = threading.Event()

    def cancel(self) -> None:
        self._ev.set()

    @property
    def cancelled(self) -> bool:
        return self._ev.is_set()

    def check(self) -> None:
        if self._ev.is_set():
            raise Cancelled()

    def sleep(self, seconds: float) -> None:
        if self._ev.wait(max(seconds, 0.0)):
            raise Cancelled()


@dataclass
class RoutineOutcome:
    name: str
    ok: bool
    result: Any = None
    error: str = ""
    cancelled: bool = False


Progress = Callable[[str], None]


class RoutineRunner(QObject):
    started = Signal(str)
    progress = Signal(str, str)  # routine name, text
    finished = Signal(object)  # RoutineOutcome

    def __init__(self, on_cancel: Optional[Callable[[], None]] = None, parent: QObject | None = None):
        super().__init__(parent)
        self._thread: Optional[threading.Thread] = None
        self._token: Optional[CancelToken] = None
        self._running = False
        self.name = ""
        self._on_cancel = on_cancel or (lambda: None)
        self._callbacks: dict[int, Callable[[RoutineOutcome], None]] = {}
        self.finished.connect(self._dispatch)

    @property
    def busy(self) -> bool:
        """True from run() until the outcome has been delivered on the UI thread (so callbacks may start the next one)."""
        return self._running

    def run(self, name: str, fn: Callable[[CancelToken, Progress], Any],
            on_done: Optional[Callable[[RoutineOutcome], None]] = None) -> bool:
        """Start a routine. Returns False (and does nothing) if another one is running."""
        if self.busy:
            return False
        token = CancelToken()
        self._token, self.name = token, name
        self._running = True
        key = id(token)
        if on_done is not None:
            self._callbacks[key] = on_done

        def body() -> None:
            outcome: RoutineOutcome
            try:
                result = fn(token, lambda text: self.progress.emit(name, text))
                outcome = RoutineOutcome(name, True, result)
            except Cancelled:
                outcome = RoutineOutcome(name, False, None, "cancelled", True)
            except Exception as exc:  # noqa: BLE001 - reported to the operator
                log.error("Routine %s failed: %s\n%s", name, exc, traceback.format_exc())
                outcome = RoutineOutcome(name, False, None, str(exc) or type(exc).__name__)
            outcome.result = (key, outcome.result)
            self.finished.emit(outcome)

        self._thread = threading.Thread(target=body, name=f"routine-{name}", daemon=True)
        self.started.emit(name)
        self._thread.start()
        return True

    def _dispatch(self, outcome: RoutineOutcome) -> None:
        key, result = outcome.result
        outcome.result = result
        self._running = False
        cb = self._callbacks.pop(key, None)
        if cb is not None:
            cb(outcome)

    def cancel(self) -> None:
        if self._token is not None:
            self._token.cancel()
        self._on_cancel()

    def wait(self, timeout: float = 5.0) -> bool:
        t = self._thread
        if t is None:
            return True
        t.join(timeout)
        return not t.is_alive()
