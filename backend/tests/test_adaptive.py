import datetime as dt

from fastapi.encoders import jsonable_encoder
from sqlalchemy import select

from app.adaptive import run_adaptive_update
from app.db_models import Plan as PlanRow
from app.db_models import PlannedWorkout, StoredActivity, User
from app.engine import PlanRequest, generate_plan
from app.engine.models import GoalDistance
from app.plans import build_workout_rows

FIXED_TODAY = dt.date(2027, 1, 4)  # a Monday


def _build_plan(db_session, user, weeks_out=10, vdot=33.0, vdot_source="default"):
    req = PlanRequest(
        goal=GoalDistance.TEN_K,
        race_date=FIXED_TODAY + dt.timedelta(weeks=weeks_out),
        today=FIXED_TODAY,
    )
    engine_plan = generate_plan(req)
    row = PlanRow(
        user_id=user.id,
        goal=engine_plan.goal.value,
        race_date=engine_plan.race_date,
        start_date=engine_plan.start_date,
        run_days=list(req.run_days),
        goal_time_s=req.goal_time_s,
        recent_race=None,
        vdot=vdot,
        vdot_source=vdot_source,
        paces=jsonable_encoder(engine_plan.paces),
        predicted_race_time_s=engine_plan.predicted_race_time_s,
        warnings=engine_plan.warnings,
        status="active",
    )
    db_session.add(row)
    db_session.flush()
    for workout_row in build_workout_rows(row.id, engine_plan.weeks):
        db_session.add(workout_row)
    db_session.commit()
    db_session.refresh(row)
    return row


def _make_user(db_session, strava_athlete_id=1):
    user = User(strava_athlete_id=strava_athlete_id)
    db_session.add(user)
    db_session.commit()
    return user


def _workouts(db_session, plan_id):
    return list(
        db_session.scalars(
            select(PlannedWorkout)
            .where(PlannedWorkout.plan_id == plan_id)
            .order_by(PlannedWorkout.date)
        )
    )


def test_no_active_plan_returns_none(db_session):
    user = _make_user(db_session)
    assert run_adaptive_update(db_session, user, today=FIXED_TODAY) is None


def test_matches_activity_to_past_workout(db_session):
    user = _make_user(db_session)
    plan = _build_plan(db_session, user)
    today = FIXED_TODAY + dt.timedelta(weeks=1)
    workouts = _workouts(db_session, plan.id)
    target = next(w for w in workouts if w.date < today)

    db_session.add(
        StoredActivity(
            user_id=user.id,
            strava_id=1,
            date=target.date,
            distance_m=target.distance_m,
            moving_time_s=int(target.duration_s),
        )
    )
    db_session.commit()

    result = run_adaptive_update(db_session, user, today=today)
    db_session.refresh(target)
    assert result.matched == 1
    assert target.status == "completed"
    assert target.matched_activity_id is not None


def test_unmatched_workout_becomes_missed_once_window_closes(db_session):
    user = _make_user(db_session)
    plan = _build_plan(db_session, user)
    today = FIXED_TODAY + dt.timedelta(weeks=1)
    workouts = _workouts(db_session, plan.id)
    # pick a workout whose +/-1 day match window has fully closed by `today`
    target = next(w for w in workouts if w.date + dt.timedelta(days=1) < today)

    result = run_adaptive_update(db_session, user, today=today)
    db_session.refresh(target)
    assert result.missed >= 1
    assert target.status == "missed"


def test_workout_within_match_window_stays_planned(db_session):
    user = _make_user(db_session)
    plan = _build_plan(db_session, user)
    workouts = _workouts(db_session, plan.id)
    first = workouts[0]
    today = first.date + dt.timedelta(days=1)  # window (date+1 < today) hasn't closed yet

    run_adaptive_update(db_session, user, today=today)
    db_session.refresh(first)
    assert first.status == "planned"


def test_low_completion_regenerates_future_weeks_without_touching_the_past(db_session):
    user = _make_user(db_session)
    plan = _build_plan(db_session, user, weeks_out=10)
    today = FIXED_TODAY + dt.timedelta(weeks=4)
    # matches the pivot _regenerate_future_weeks splits on: next Monday after `today`'s week
    pivot = today - dt.timedelta(days=today.weekday()) + dt.timedelta(weeks=1)

    workouts_before = _workouts(db_session, plan.id)
    past_before = [w for w in workouts_before if w.date < pivot]
    future_before = [w for w in workouts_before if w.date >= pivot]
    past_ids_before = {w.id for w in past_before}
    # content signature, not id: SQLite reuses rowids after delete, so ids alone can't
    # prove replacement happened - the actual (date, distance) pairing can.
    future_signature_before = {(w.date, round(w.distance_m)) for w in future_before}
    assert past_before and future_before

    # no matching Strava activities at all -> every past workout ends up "missed"
    result = run_adaptive_update(db_session, user, today=today)

    assert result.completion_rate is not None
    assert result.completion_rate < 0.6
    assert result.regenerated is True
    assert any("eased back" in r for r in result.reasons)

    db_session.refresh(plan)
    workouts_after = _workouts(db_session, plan.id)
    past_after = [w for w in workouts_after if w.date < pivot]
    future_after = [w for w in workouts_after if w.date >= pivot]
    future_signature_after = {(w.date, round(w.distance_m)) for w in future_after}

    assert {w.id for w in past_after} == past_ids_before  # past rows untouched
    assert not any(w.status == "completed" for w in past_after)  # none were matched
    # regenerating from a much lower post-break volume changes the future workouts
    assert future_signature_after != future_signature_before


def test_strong_recent_race_raises_vdot_and_triggers_regeneration(db_session):
    user = _make_user(db_session)
    plan = _build_plan(db_session, user, weeks_out=10, vdot=33.0, vdot_source="default")
    today = FIXED_TODAY + dt.timedelta(weeks=4)

    workouts = _workouts(db_session, plan.id)
    # mark everything completed so the completion-rate trigger doesn't also fire
    for w in workouts:
        if w.date < today:
            w.status = "completed"
    db_session.commit()

    db_session.add(
        StoredActivity(
            user_id=user.id,
            strava_id=99,
            date=today - dt.timedelta(days=2),
            distance_m=5000,
            moving_time_s=25 * 60,  # a solid, unremarkable-but-real 5k race effort
            is_race=True,
        )
    )
    db_session.commit()

    result = run_adaptive_update(db_session, user, today=today)
    assert result.regenerated is True
    assert any("VDOT" in r for r in result.reasons)
    db_session.refresh(plan)
    assert plan.vdot > 33.0


def test_no_changes_needed_when_on_track_and_fitness_stable(db_session):
    user = _make_user(db_session)
    plan = _build_plan(db_session, user, weeks_out=10, vdot=33.0, vdot_source="default")
    today = FIXED_TODAY + dt.timedelta(weeks=4)

    workouts = _workouts(db_session, plan.id)
    for w in workouts:
        if w.date < today:
            w.status = "completed"
    db_session.commit()

    future_ids_before = {w.id for w in workouts if w.date >= today}
    result = run_adaptive_update(db_session, user, today=today)

    assert result.regenerated is False
    assert result.reasons == []
    db_session.refresh(plan)
    assert plan.vdot == 33.0
    future_ids_after = {w.id for w in _workouts(db_session, plan.id) if w.date >= today}
    assert future_ids_after == future_ids_before


def test_force_regenerates_even_when_nothing_would_normally_trigger_it(db_session):
    """force=True is for a user-requested refresh (e.g. after a planning fix ships),
    not just the automatic completion/VDOT triggers."""
    user = _make_user(db_session)
    plan = _build_plan(db_session, user, weeks_out=10, vdot=33.0, vdot_source="default")
    today = FIXED_TODAY + dt.timedelta(weeks=4)
    pivot = today - dt.timedelta(days=today.weekday()) + dt.timedelta(weeks=1)

    workouts = _workouts(db_session, plan.id)
    for w in workouts:
        if w.date < today:
            w.status = "completed"
    db_session.commit()
    past_ids_before = {w.id for w in workouts if w.date < pivot}

    # with everything on track and fitness stable, nothing would normally regenerate
    unforced = run_adaptive_update(db_session, user, today=today)
    assert unforced.regenerated is False

    result = run_adaptive_update(db_session, user, today=today, force=True)

    assert result.regenerated is True
    assert any("latest planning logic" in r for r in result.reasons)
    past_ids_after = {w.id for w in _workouts(db_session, plan.id) if w.date < pivot}
    assert past_ids_after == past_ids_before  # past weeks are never touched, forced or not


def test_force_near_race_day_still_leaves_the_taper_alone(db_session):
    user = _make_user(db_session)
    plan = _build_plan(db_session, user, weeks_out=10)
    today = plan.race_date - dt.timedelta(days=2)

    result = run_adaptive_update(db_session, user, today=today, force=True)
    assert result.regenerated is False
    assert any("Too close to the race" in r for r in result.reasons)


def test_regeneration_is_skipped_when_race_is_imminent(db_session):
    user = _make_user(db_session)
    plan = _build_plan(db_session, user, weeks_out=10)
    # pivot (next Monday after `today`) would land on/after race day
    today = plan.race_date - dt.timedelta(days=2)

    result = run_adaptive_update(db_session, user, today=today)
    if result is not None and result.reasons:
        assert result.regenerated is False
