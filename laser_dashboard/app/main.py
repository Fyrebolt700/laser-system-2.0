"""Entry point: load settings, start logging, create the session and the station, show the main window."""

from __future__ import annotations

import argparse
import logging
import sys
import threading
from typing import Optional, Sequence

from laser_dashboard import __version__
from laser_dashboard.app.logging_setup import LOGGER_NAME, setup_logging
from laser_dashboard.config.settings import SettingsError, find_config_path, load_settings, project_root, resolve_dir


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="laser_dashboard", description="Laser Dashboard 3.0")
    parser.add_argument("--config", help="settings JSON merged over the defaults (also $LASER_DASHBOARD_CONFIG or ./settings.json)")
    parser.add_argument("--sim", action="store_true", help="simulated CNC, load cell and microscope (no hardware)")
    parser.add_argument("--smoke-test", action="store_true", help="start, show the window briefly, then exit")
    args = parser.parse_args(argv)

    try:
        config_path = find_config_path(args.config)
        settings = load_settings(config_path)
    except SettingsError as exc:
        print(f"Settings error: {exc}", file=sys.stderr)
        return 2

    base = project_root()
    log = setup_logging(resolve_dir(settings.paths.log_dir, base))
    log.info("Laser Dashboard %s starting (settings: %s%s)", __version__, config_path or "defaults", ", SIMULATOR" if args.sim else "")

    # Qt and the session are imported/created only after settings and logging are known.
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from laser_dashboard.app.main_window import MainWindow
    from laser_dashboard.application.app_state import AppState
    from laser_dashboard.application.command_bus import CommandBus
    from laser_dashboard.application.context import AppContext
    from laser_dashboard.application.session import Session
    from laser_dashboard.application.station import Station
    from laser_dashboard.ui.theme import stylesheet

    try:
        session = Session.start(resolve_dir(settings.paths.sessions_dir, base), settings)
    except OSError as exc:
        log.error("Cannot create the session folder: %s", exc)
        print(f"Cannot create the session folder: {exc}", file=sys.stderr)
        return 1
    log.info("Session %s at %s", session.session_id, session.path)

    app = QApplication(sys.argv[:1])
    app.setStyleSheet(stylesheet())
    ctx = AppContext(settings=settings, session=session, state=AppState(), bus=CommandBus(session.events))
    station = Station(ctx, sim=args.sim)

    def crash_hook(exc_type, exc, tb):
        """Unhandled exception: log it, stop motion, keep the session record, then report."""
        logging.getLogger(LOGGER_NAME).critical("Unhandled exception", exc_info=(exc_type, exc, tb))
        try:
            station.motion.hold()
            ctx.session.events.append("fault", code="unhandled", text=f"{exc_type.__name__}: {exc}")
            ctx.state.update(last_message=f"INTERNAL ERROR: {exc_type.__name__}: {exc}. Motion held. See the log.")
        except Exception:  # noqa: BLE001 - never raise from the hook
            pass

    sys.excepthook = crash_hook
    threading.excepthook = lambda a: crash_hook(a.exc_type, a.exc_value, a.exc_traceback)

    window = MainWindow(ctx, station)
    window.show()
    if args.smoke_test:
        window.force_close = True
        QTimer.singleShot(600, window.close)
    try:
        return app.exec()
    finally:
        station.shutdown()
        session.close()
        logging.getLogger(LOGGER_NAME).info("Session closed")
