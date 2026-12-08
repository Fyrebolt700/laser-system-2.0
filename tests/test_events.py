import json
import threading

import pytest

from laser_dashboard.application.events import EventKind, EventLog


def _lines(path):
    return [json.loads(l) for l in path.read_text().splitlines()]


def test_append_is_flushed_per_line_and_valid_json(tmp_path):
    log = EventLog(tmp_path / "events.jsonl")
    log.append(EventKind.NOTE, text="hello")
    # readable before close => flushed
    rec = _lines(tmp_path / "events.jsonl")
    assert len(rec) == 1 and rec[0]["kind"] == "note" and rec[0]["data"] == {"text": "hello"}
    assert {"seq", "t", "wall"} <= rec[0].keys()
    log.close()


def test_seq_and_monotonic_time_increase(tmp_path):
    log = EventLog(tmp_path / "e.jsonl")
    for i in range(5):
        log.append("custom", i=i)
    log.close()
    recs = _lines(tmp_path / "e.jsonl")
    assert [r["seq"] for r in recs] == [1, 2, 3, 4, 5]
    assert [r["t"] for r in recs] == sorted(r["t"] for r in recs)


def test_non_json_values_do_not_break_logging(tmp_path):
    log = EventLog(tmp_path / "e.jsonl")
    log.append(EventKind.NOTE, path=tmp_path, obj=object())
    log.close()
    assert len(_lines(tmp_path / "e.jsonl")) == 1


def test_thread_safety(tmp_path):
    log = EventLog(tmp_path / "e.jsonl")

    def work():
        for _ in range(100):
            log.append(EventKind.NOTE, x=1)

    threads = [threading.Thread(target=work) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    log.close()
    recs = _lines(tmp_path / "e.jsonl")
    assert len(recs) == 800 and sorted(r["seq"] for r in recs) == list(range(1, 801))


def test_append_after_close_raises_and_close_is_idempotent(tmp_path):
    log = EventLog(tmp_path / "e.jsonl")
    log.close()
    log.close()
    assert log.closed
    with pytest.raises(ValueError):
        log.append(EventKind.NOTE)
