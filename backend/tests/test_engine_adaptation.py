import datetime as dt

from app.engine.adaptation import WorkoutOutcome, decide_adaptation

TODAY = dt.date(2027, 2, 1)


def _outcomes(
    statuses: list[str], start: dt.date = TODAY - dt.timedelta(weeks=3)
) -> list[WorkoutOutcome]:
    return [
        WorkoutOutcome(start + dt.timedelta(days=i * 2), status)
        for i, status in enumerate(statuses)
    ]


def test_no_regeneration_when_completion_is_good_and_vdot_stable():
    history = _outcomes(["completed"] * 8 + ["missed"] * 1)
    decision = decide_adaptation(history, TODAY, old_vdot=40.0, new_vdot=40.3)
    assert decision.should_regenerate is False
    assert decision.reasons == []
    assert decision.completion_rate == 8 / 9


def test_low_completion_triggers_regeneration():
    history = _outcomes(["missed"] * 6 + ["completed"] * 2)
    decision = decide_adaptation(history, TODAY, old_vdot=40.0, new_vdot=40.0)
    assert decision.should_regenerate is True
    assert decision.completion_rate == 2 / 8
    assert "eased back" in decision.reasons[0]


def test_insufficient_history_does_not_judge_completion():
    history = _outcomes(["missed", "missed"])  # below MIN_HISTORY_FOR_COMPLETION
    decision = decide_adaptation(history, TODAY, old_vdot=40.0, new_vdot=40.0)
    assert decision.completion_rate is None
    assert decision.should_regenerate is False


def test_large_vdot_increase_triggers_regeneration():
    history = _outcomes(["completed"] * 5)
    decision = decide_adaptation(history, TODAY, old_vdot=38.0, new_vdot=42.0)
    assert decision.should_regenerate is True
    assert "improved" in decision.reasons[0]
    assert "38.0 to 42.0" in decision.reasons[0]


def test_large_vdot_drop_triggers_regeneration():
    history = _outcomes(["completed"] * 5)
    decision = decide_adaptation(history, TODAY, old_vdot=42.0, new_vdot=38.0)
    assert decision.should_regenerate is True
    assert "dropped" in decision.reasons[0]


def test_small_vdot_change_is_noise_and_does_not_trigger():
    history = _outcomes(["completed"] * 5)
    decision = decide_adaptation(history, TODAY, old_vdot=40.0, new_vdot=40.5)
    assert decision.should_regenerate is False


def test_both_triggers_can_fire_together():
    history = _outcomes(["missed"] * 6 + ["completed"] * 2)
    decision = decide_adaptation(history, TODAY, old_vdot=38.0, new_vdot=42.0)
    assert decision.should_regenerate is True
    assert len(decision.reasons) == 2


def test_outcomes_outside_lookback_window_are_ignored():
    old = [WorkoutOutcome(TODAY - dt.timedelta(weeks=10), "missed") for _ in range(5)]
    decision = decide_adaptation(old, TODAY, old_vdot=40.0, new_vdot=40.0)
    assert decision.completion_rate is None


def test_future_and_today_outcomes_are_ignored():
    history = _outcomes(["completed"] * 5)
    history.append(WorkoutOutcome(TODAY, "missed"))  # today itself: not yet "decided"
    decision = decide_adaptation(history, TODAY, old_vdot=40.0, new_vdot=40.0)
    assert decision.completion_rate == 1.0
