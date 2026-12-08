import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from laser_dashboard.application.session import Session
from laser_dashboard.config.settings import load_settings


@pytest.fixture
def settings():
    return load_settings()


@pytest.fixture
def session(tmp_path, settings):
    s = Session.start(tmp_path / "sessions", settings)
    yield s
    s.close()
