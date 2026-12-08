from laser_dashboard.core.run import Outcome, PulseRun
from laser_dashboard.core.touch import Baseline, StepDecision, TouchRules, replay


def test_next_previous_skip_goto():
    run = PulseRun.create([3, 1, 2, 4])
    assert run.start() == 1
    assert run.complete_and_next() == 2
    assert run.skip_and_next() == 3
    assert run.previous() == 2  # previous goes to the skipped one
    assert run.previous() == 1  # and to a done one (confirmed by the user)
    assert run.records[1].revisits == 1
    assert run.complete_and_next(fired_again=True) == 3  # 2 is skipped, so the next pending is 3
    assert run.records[1].fired_again == 1


def test_next_skips_finished_pulses_and_wraps():
    run = PulseRun.create(range(1, 6))
    run.start()
    run.goto(4)
    assert run.complete_and_next() == 5
    assert run.complete_and_next() == 1  # wraps to the first pending
    for _ in range(3):
        run.complete_and_next()
    assert run.finished and run.current is None
    assert run.counts() == {"pending": 0, "done": 5, "skipped": 0}


def test_unskip_and_resume_round_trip():
    run = PulseRun.create([1, 2, 3])
    run.start()
    run.skip_and_next()
    run.unskip(1)
    assert run.records[1].outcome is Outcome.PENDING
    again = PulseRun.from_dict(run.to_dict(), [1, 2, 3])
    assert again.current == run.current and again.records[1].visits == run.records[1].visits


def test_touch_rules_replay_traces():
    rules = TouchRules(drop_threshold_g=1.0, abort_rise_g=3.0, contact_min_g=0.3)
    assert replay([0.0, -0.2, -0.4, -1.1], 0.0, rules) == (StepDecision.TOUCH, 3)
    assert replay([0.0, 0.5, 3.2], 0.0, rules) == (StepDecision.RISE, 2)
    assert replay([0.1, -0.3, 0.2], 0.0, rules) == (StepDecision.CONTINUE, 3)


def test_backoff_check():
    rules = TouchRules(contact_min_g=0.3)
    assert rules.backoff_ok(0.0, -1.5, -0.6) == (True, "")
    assert rules.backoff_ok(0.0, -1.5, -0.1)[0] is False  # contact lost
    assert rules.backoff_ok(0.0, -1.5, -1.6)[0] is False  # not relaxed


def test_baseline_stability():
    assert Baseline([1.0, 1.1, 0.9], 0.5).stable
    assert not Baseline([1.0, 2.0], 0.5).stable
