"""What every tab and widget is given, so later phases add behaviour without changing constructors."""

from __future__ import annotations

from dataclasses import dataclass

from laser_dashboard.application.app_state import AppState
from laser_dashboard.application.command_bus import CommandBus
from laser_dashboard.application.session import Session
from laser_dashboard.config.settings import Settings


@dataclass(frozen=True)
class AppContext:
    settings: Settings
    session: Session
    state: AppState
    bus: CommandBus
