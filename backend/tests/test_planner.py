import datetime as dt

import pytest

from app.engine import Activity, GoalDistance, PlanError, PlanRequest, RaceResult, generate_plan
from app.engine.models import GOAL_METERS, Phase, WorkoutType
from app.engine.units import METERS_PER_MILE

TODAY = dt.date(2026, 11, 27)  # a Friday


def history():
    # ~32 km/week over 4 runs for 8 weeks
    runs = []
    for wk in range(8):
        for d, km in ((1, 6), (3, 6), (5, 8), (6, 12)):
            runs.append(Activity(TODAY - dt.timedelta(days=wk * 7 + d), km * 1000, km * 330))
    return runs


def make(goal=GoalDistance.MARATHON, race=dt.date(2027, 3, 28), **kw):
    defaults = dict(goal=goal, race_date=race, today=TODAY, activities=history())
    defaults.update(kw)
    return generate_plan(PlanRequest(**defaults))


def test_plan_ends_on_race_day_with_race_workout():
    plan = make()
    last = plan.weeks[-1].workouts[-1]
    assert last.type == WorkoutType.RACE and last.date == plan.race_date
    assert last.distance_m == pytest.approx(GOAL_METERS[GoalDistance.MARATHON])
    assert all(x.date <= plan.race_date for wk in plan.weeks for x in wk.workouts)


def test_weeks_start_on_monday_and_count_matches_calendar():
    plan = make()
    assert plan.start_date.weekday() == 0
    race_monday = plan.race_date - dt.timedelta(days=plan.race_date.weekday())
    assert len(plan.weeks) == (race_monday - plan.start_date).days // 7 + 1
    assert all(wk.start_date.weekday() == 0 for wk in plan.weeks)


@pytest.mark.parametrize("days", [3, 4, 5, 6])
@pytest.mark.parametrize("long_day", [5, 6])
def test_run_count_and_long_run_day(days, long_day):
    run_days = list(range(long_day))[: days - 1] + [long_day]
    plan = make(run_days=run_days)
    for wk in plan.weeks[:-1]:
        assert len(wk.workouts) == days
        longs = [x for x in wk.workouts if x.type == WorkoutType.LONG]
        assert len(longs) == 1 and longs[0].date.weekday() == long_day
        assert len({x.date for x in wk.workouts}) == days  # no double days


def test_volume_ramps_gradually_outside_down_and_taper_weeks():
    plan = make()
    for prev, cur in zip(plan.weeks, plan.weeks[1:], strict=False):
        if prev.is_down_week or cur.is_down_week or cur.phase == Phase.TAPER:
            continue
        assert cur.distance_m <= prev.distance_m * 1.15


def test_down_weeks_and_taper_reduce_volume():
    plan = make()
    peak = max(wk.distance_m for wk in plan.weeks if wk.phase != Phase.TAPER)
    taper = [wk for wk in plan.weeks if wk.phase == Phase.TAPER]
    assert len(taper) == 3
    assert all(wk.distance_m < peak for wk in taper)
    # Race week's training load (excluding the race itself) is below the first taper week
    pre_race = sum(x.distance_m for x in plan.weeks[-1].workouts if x.type != WorkoutType.RACE)
    assert pre_race < taper[0].distance_m / 2
    downs = [wk.index for wk in plan.weeks if wk.is_down_week]
    assert downs and all(i % 4 == 0 for i in downs)


def test_marathon_long_runs_respect_cap_and_peak_has_goal_pace_finish():
    plan = make()
    longs = [x for wk in plan.weeks for x in wk.workouts if x.type == WorkoutType.LONG]
    assert max(x.distance_m for x in longs) <= 32000
    peak_longs = [
        x
        for wk in plan.weeks
        if wk.phase == Phase.PEAK
        for x in wk.workouts
        if x.type == WorkoutType.LONG
    ]
    assert any(len(x.steps) == 2 for x in peak_longs)


def test_5k_plan_has_short_taper_and_runs():
    plan = make(GoalDistance.FIVE_K, race=dt.date(2027, 1, 24))
    assert sum(wk.phase == Phase.TAPER for wk in plan.weeks) == 1
    assert plan.weeks[-1].workouts[-1].distance_m == 5000


def test_too_short_runway_raises():
    with pytest.raises(PlanError):
        make(GoalDistance.MARATHON, race=dt.date(2027, 1, 24))


def test_past_race_raises():
    with pytest.raises(PlanError):
        make(race=TODAY)


def test_long_runway_is_capped_and_warns():
    plan = make(race=dt.date(2028, 3, 26))
    assert len(plan.weeks) == 24
    assert any("starts" in w for w in plan.warnings)


def test_ambitious_goal_warns():
    plan = make(
        GoalDistance.TEN_K,
        race=dt.date(2027, 1, 31),
        goal_time_s=30 * 60,
        recent_race=RaceResult(10000, 50 * 60),
    )
    assert any("faster than your current fitness" in w for w in plan.warnings)


def test_goal_time_sets_race_pace():
    plan = make(
        GoalDistance.TEN_K,
        race=dt.date(2027, 1, 31),
        goal_time_s=50 * 60,
        recent_race=RaceResult(10000, 50 * 60),
    )
    race = plan.weeks[-1].workouts[-1]
    assert race.steps[0].pace_fast < 300 < race.steps[0].pace_slow  # 5:00/km +/- 1%


def test_deterministic():
    assert make() == make()


def test_no_history_still_produces_plan_with_warning():
    plan = make(activities=[])
    assert plan.vdot_source == "default" and plan.warnings
    assert len(plan.weeks) > 0


def test_tempo_duration_scales_with_goal_time_not_just_distance():
    """Regression: a fixed per-distance tempo cap could exceed the athlete's own goal
    race duration for a slower runner - a 25-minute tempo is "essentially the race" for
    someone racing a 5K in 26 minutes, not a reasonable midweek stimulus."""
    plan = make(GoalDistance.FIVE_K, race=dt.date(2027, 1, 24), goal_time_s=26 * 60)
    # WorkoutType.TEMPO also covers the race-week "sharpener", which has no Tempo step
    tempos = [x for wk in plan.weeks for x in wk.workouts if x.title == "Tempo run"]
    assert tempos
    for workout in tempos:
        tempo_step = next(s for s in workout.steps if getattr(s, "label", None) == "Tempo")
        # generous rounding allowance; the point is it's nowhere near the full 26 minutes
        assert tempo_step.duration_s / 60 <= 0.65 * 26 + 5


def test_long_run_target_overrides_default_and_is_reached_at_peak():
    target_m = 19300.0  # ~12 miles
    plan = make(GoalDistance.HALF, race=dt.date(2027, 6, 1), long_run_target_m=target_m)
    longs = [x for wk in plan.weeks for x in wk.workouts if x.type == WorkoutType.LONG]
    peak = max(x.distance_m for x in longs)
    assert target_m * 0.95 <= peak <= target_m * 1.05


def test_half_marathon_default_long_run_reaches_near_target_at_peak():
    """Regression: the long run used to be a fixed fraction of weekly volume, so if
    volume never ramped far (a common case for recreational runners), the peak long run
    fell well short of standard half-marathon norms (~12mi) even though nothing was
    technically capping it that low."""
    plan = make(GoalDistance.HALF, race=dt.date(2027, 6, 1))
    longs = [x for wk in plan.weeks for x in wk.workouts if x.type == WorkoutType.LONG]
    peak = max(x.distance_m for x in longs)
    assert peak >= 20000  # ~12.4mi - not the ~7mi shortfall this fixes


def test_arbitrary_run_days_are_honored_with_long_run_on_the_latest_day():
    plan = make(run_days=[1, 3, 5])  # Tue, Thu, Sat
    for wk in plan.weeks[:-1]:
        weekdays = {x.date.weekday() for x in wk.workouts}
        assert weekdays == {1, 3, 5}
        long = next(x for x in wk.workouts if x.type == WorkoutType.LONG)
        assert long.date.weekday() == 5


def test_run_days_count_outside_3_to_6_is_rejected():
    with pytest.raises(PlanError):
        make(run_days=[0, 1])


def test_duplicate_run_days_are_rejected():
    with pytest.raises(PlanError):
        make(run_days=[0, 0, 2, 4])


def test_easy_runs_never_drop_below_two_and_a_half_miles():
    """The pre-race shakeout jog is deliberately short by design and is exempt -
    every other easy run must hold the floor regardless of goal distance."""
    min_m = 2.5 * METERS_PER_MILE
    for goal in GoalDistance:
        plan = make(goal=goal, race=dt.date(2027, 6, 1))
        easy_runs = [
            x
            for wk in plan.weeks
            for x in wk.workouts
            if x.type == WorkoutType.EASY and "Shakeout" not in x.title
        ]
        assert easy_runs
        assert min(x.distance_m for x in easy_runs) >= min_m - 1
