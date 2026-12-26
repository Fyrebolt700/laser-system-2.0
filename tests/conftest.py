import gc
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


@pytest.fixture(autouse=True, scope="session")
def _no_background_gc():
    """Collect garbage on the main thread only (after each test).

    Tests make many windows and Qt services in one process. When Python's garbage collector freed the old ones
    at a random moment, creating the next window crashed the whole run (access violation in Qt) now and then."""
    gc.disable()
    yield
    gc.enable()


@pytest.fixture(autouse=True)
def _collect_after_test(_no_background_gc):
    yield
    gc.collect()
