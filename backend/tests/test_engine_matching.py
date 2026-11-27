import datetime as dt

from app.engine.matching import MatchableActivity, MatchableWorkout, match_workouts


def test_matches_same_date_similar_distance():
    workouts = [MatchableWorkout(1, dt.date(2027, 1, 5), 10000)]
    activities = [MatchableActivity(100, dt.date(2027, 1, 5), 10200)]
    assert match_workouts(workouts, activities) == {1: 100}


def test_matches_within_one_day_drift():
    workouts = [MatchableWorkout(1, dt.date(2027, 1, 5), 10000)]
    activities = [MatchableActivity(100, dt.date(2027, 1, 6), 9800)]
    assert match_workouts(workouts, activities) == {1: 100}


def test_no_match_beyond_one_day_drift():
    workouts = [MatchableWorkout(1, dt.date(2027, 1, 5), 10000)]
    activities = [MatchableActivity(100, dt.date(2027, 1, 7), 10000)]
    assert match_workouts(workouts, activities) == {}


def test_no_match_when_distance_is_wildly_off():
    workouts = [MatchableWorkout(1, dt.date(2027, 1, 5), 10000)]
    activities = [MatchableActivity(100, dt.date(2027, 1, 5), 1000)]
    assert match_workouts(workouts, activities) == {}


def test_tolerates_cut_short_or_extended_runs():
    workouts = [MatchableWorkout(1, dt.date(2027, 1, 5), 10000)]
    # ran half the distance - still generous enough to count as an attempt
    activities = [MatchableActivity(100, dt.date(2027, 1, 5), 5100)]
    assert match_workouts(workouts, activities) == {1: 100}


def test_picks_closest_candidate_when_several_qualify():
    workout = MatchableWorkout(1, dt.date(2027, 1, 5), 10000)
    close = MatchableActivity(100, dt.date(2027, 1, 5), 10050)
    far = MatchableActivity(200, dt.date(2027, 1, 6), 9000)
    assert match_workouts([workout], [close, far]) == {1: 100}


def test_each_activity_used_for_at_most_one_workout():
    workouts = [
        MatchableWorkout(1, dt.date(2027, 1, 5), 10000),
        MatchableWorkout(2, dt.date(2027, 1, 5), 10000),
    ]
    activities = [MatchableActivity(100, dt.date(2027, 1, 5), 10000)]
    matched = match_workouts(workouts, activities)
    assert len(matched) == 1
    assert set(matched.values()) == {100}


def test_each_workout_matches_at_most_one_activity():
    workout = MatchableWorkout(1, dt.date(2027, 1, 5), 10000)
    activities = [
        MatchableActivity(100, dt.date(2027, 1, 5), 10000),
        MatchableActivity(200, dt.date(2027, 1, 5), 10000),
    ]
    matched = match_workouts([workout], activities)
    assert len(matched) == 1


def test_zero_distance_workout_is_never_matched():
    workouts = [MatchableWorkout(1, dt.date(2027, 1, 5), 0)]
    activities = [MatchableActivity(100, dt.date(2027, 1, 5), 500)]
    assert match_workouts(workouts, activities) == {}
