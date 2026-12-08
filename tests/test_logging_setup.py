import logging

from laser_dashboard.app.logging_setup import LOG_FILE_NAME, LOGGER_NAME, setup_logging


def test_logging_writes_file_and_is_idempotent(tmp_path):
    setup_logging(tmp_path / "logs")
    log = setup_logging(tmp_path / "logs")
    assert len(log.handlers) == 2  # console + file, not duplicated
    logging.getLogger(LOGGER_NAME + ".test").info("hello world")
    for h in log.handlers:
        h.flush()
    assert "hello world" in (tmp_path / "logs" / LOG_FILE_NAME).read_text()
    setup_logging(tmp_path / "logs2")  # release first file handler
