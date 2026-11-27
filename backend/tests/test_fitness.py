import datetime as dt

import pytest

from app.engine.fitness import estimate_fitness, pace_zones, predict_time, vdot
from app.engine.models import Activity, RaceResult, Units
from app.engine.units import format_pace, pace_to_unit

TODAY = dt.date(2026, 11, 27)


def test_vdot_matches_daniels_table():
    # 20:00 5K is VDOT ~49.8 in Daniels' tables
    assert vdot(5000, 20 * 60) == pytest.approx(49.8, abs=0.3)


def test_predict_time_round_trips():
    v = vdot(10000, 45 * 60)
    assert predict_time(v, 10000) == pytest.approx(45 * 60, abs=1)


def test_marathon_prediction_is_sensible():
    # VDOT ~53.5 is roughly a 3:00 marathon
    assert predict_time(53.5, 42195) == pytest.approx(3 * 3600, abs=300)


@pytest.mark.parametrize("v", [30, 40, 50, 60, 70])
def test_pace_zones_are_ordered(v):
    z = pace_zones(v)
    assert z.easy_slow > z.easy_fast > z.marathon > z.threshold > z.interval > z.repetition


def test_race_result_beats_training_runs():
    runs = [Activity(TODAY - dt.timedelta(days=3), 5000, 30 * 60)]
    est = estimate_fitness(runs, RaceResult(5000, 20 * 60), TODAY)
    assert est.source == "race"
    assert est.vdot == pytest.approx(49.8, abs=0.3)


def test_training_only_estimate_warns():
    runs = [Activity(TODAY - dt.timedelta(days=3), 5000, 25 * 60)]
    est = estimate_fitness(runs, None, TODAY)
    assert est.source == "training"
    assert est.warnings


def test_no_data_uses_default():
    est = estimate_fitness([], None, TODAY)
    assert est.source == "default"
    assert est.baseline_weekly_km == 0


def test_baseline_volume_uses_last_four_weeks():
    runs = [Activity(TODAY - dt.timedelta(days=d), 10000, 3600) for d in (2, 9, 16, 23)]
    runs.append(Activity(TODAY - dt.timedelta(days=60), 50000, 20000))  # outside window
    assert estimate_fitness(runs, None, TODAY).baseline_weekly_km == pytest.approx(10.0)


def test_pace_formatting_in_miles():
    assert pace_to_unit(300, Units.MILES) == pytest.approx(482.8, abs=0.1)
    assert format_pace(300, Units.KM) == "5:00 /km"
    assert format_pace(300, Units.MILES) == "8:03 /mi"
