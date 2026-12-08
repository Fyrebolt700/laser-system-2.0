"""Routes typed commands from the UI/application layer to the service that handles them.

Every posted command is written to the event log, handled or not. In phase 0 no service
is registered, so `post` returns False and the caller must show that nothing happened
(a failed or undelivered command never looks like a successful one). Services register
their handlers in later phases; real-time commands (Hold, Resume, SoftReset) are delivered
directly and are expected to bypass the service queue.
"""

from __future__ import annotations

import dataclasses
from typing import Callable

from laser_dashboard.application.events import EventKind, EventLog
from laser_dashboard.core.models import Command


class CommandBus:
    def __init__(self, events: EventLog):
        self._events = events
        self._handlers: dict[type, Callable[[Command], None]] = {}

    def register(self, command_type: type, handler: Callable[[Command], None]) -> None:
        if command_type in self._handlers:
            raise ValueError(f"A handler for {command_type.__name__} is already registered")
        self._handlers[command_type] = handler

    def post(self, command: Command) -> bool:
        """Log and deliver a command. Returns True if a service handler received it."""
        handler = self._handlers.get(type(command))
        self._events.append(
            EventKind.COMMAND,
            type=type(command).__name__,
            command_id=command.id,
            realtime=command.realtime,
            delivered=handler is not None,
            args={f.name: getattr(command, f.name) for f in dataclasses.fields(command) if f.name != "id"},
        )
        if handler is None:
            return False
        handler(command)
        return True
