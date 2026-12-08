import json

import pytest

from laser_dashboard.application.command_bus import CommandBus
from laser_dashboard.core.models import Hold, Home, Jog


def _events(session):
    return [json.loads(l) for l in (session.path / "events.jsonl").read_text().splitlines()]


def test_unhandled_command_returns_false_but_is_logged(session):
    bus = CommandBus(session.events)
    assert bus.post(Hold()) is False
    ev = _events(session)[-1]
    assert ev["kind"] == "command" and ev["data"]["type"] == "Hold"
    assert ev["data"]["delivered"] is False and ev["data"]["realtime"] is True


def test_registered_handler_receives_command(session):
    bus, got = CommandBus(session.events), []
    bus.register(Jog, got.append)
    cmd = Jog(1.0, 0.0, 0.0, 300.0)
    assert bus.post(cmd) is True and got == [cmd]
    ev = _events(session)[-1]
    assert ev["data"]["delivered"] is True and ev["data"]["args"]["dx"] == 1.0
    assert bus.post(Home()) is False  # other types unaffected


def test_duplicate_registration_rejected(session):
    bus = CommandBus(session.events)
    bus.register(Hold, lambda c: None)
    with pytest.raises(ValueError):
        bus.register(Hold, lambda c: None)
