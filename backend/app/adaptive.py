"""Runs after each Strava sync: matches activities to the active plan's workouts and,
when warranted, regenerates future weeks.

The decision logic is pure and lives in app/engine/ (matching.py, adaptation.py); this
module is the I/O boundary that loads/saves rows and calls generate_plan() again.
"""

import datetime as dt
from dataclasses import dataclass

from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db_models import Plan as PlanRow
from app.db_models import PlannedWorkout, StoredActivity, User
from app.engine import Activity as EngineActivity
from app.engine import PlanError, PlanRequest, generate_plan
from app.engine.adaptation import WorkoutOutcome, decide_adaptation
from app.engine.fitness import estimate_fitness
from app.engine.matching import MatchableActivity, MatchableWorkout, match_workouts
from app.engine.models import GoalDistance
from app.garmin_sync import push_workouts, unschedule_workouts
from app.plans import build_workout_rows
from app.sync import to_engine_activities

MATCH_WINDOW_DAYS = 1


@dataclass
class AdaptationResult:
    matched: int
    missed: int
    regenerated: bool
    reasons: list[str]
    completion_rate: float | None


def _match_and_update_statuses(
    workouts: list[PlannedWorkout], activities: list[StoredActivity], today: dt.date
) -> tuple[int, int]:
    """Mutates `workouts` in place; returns (newly matched, newly missed) counts."""
    past_due = [w for w in workouts if w.date <= today and w.status == "planned"]
    if not past_due:
        return 0, 0

    matches = match_workouts(
        [MatchableWorkout(w.id, w.date, w.distance_m) for w in past_due],
        [MatchableActivity(a.id, a.date, a.distance_m) for a in activities],
    )

    matched_count = missed_count = 0
    for w in past_due:
        activity_id = matches.get(w.id)
        if activity_id is not None:
            w.status = "completed"
            w.matched_activity_id = activity_id
            matched_count += 1
        elif w.date + dt.timedelta(days=MATCH_WINDOW_DAYS) < today:
            w.status = "missed"
            missed_count += 1
        # else: the +/-1 day match window hasn't fully closed yet; leave it "planned"
    return matched_count, missed_count


def _regenerate_future_weeks(
    db: Session,
    user: User,
    plan: PlanRow,
    workouts: list[PlannedWorkout],
    activities: list[EngineActivity],
    today: dt.date,
) -> bool:
    """Replaces this week's-worth-and-later PlannedWorkout rows with a freshly generated
    plan from `today`'s real fitness/volume. Never touches rows before the pivot week."""
    this_monday = today - dt.timedelta(days=today.weekday())
    pivot = this_monday + dt.timedelta(weeks=1)
    if pivot >= plan.race_date:
        return False  # race is imminent; leave the taper/race week alone

    keep = [w for w in workouts if w.date < pivot]
    future = [w for w in workouts if w.date >= pivot]
    keep_weeks = max((w.week_index for w in keep), default=0)

    req = PlanRequest(
        goal=GoalDistance(plan.goal),
        race_date=plan.race_date,
        today=pivot,
        run_days=tuple(plan.run_days),
        long_run_target_m=plan.long_run_target_m,
        goal_time_s=plan.goal_time_s,
        recent_race=None,  # let current training/race history drive fitness, not a stale input
        activities=activities,
    )
    try:
        new_plan = generate_plan(req)
    except PlanError:
        return False  # too close to the race to restructure further

    if user.garmin is not None:
        unschedule_workouts(db, user, future)  # best-effort; local rows are deleted regardless
    for w in future:
        db.delete(w)
    db.flush()

    new_rows = build_workout_rows(plan.id, new_plan.weeks, week_index_offset=keep_weeks)
    for row in new_rows:
        db.add(row)
    db.flush()

    plan.vdot = round(new_plan.vdot, 1)
    plan.vdot_source = new_plan.vdot_source
    plan.paces = jsonable_encoder(new_plan.paces)
    plan.predicted_race_time_s = new_plan.predicted_race_time_s
    plan.warnings = new_plan.warnings

    if user.garmin is not None:
        push_workouts(db, user, new_rows)
    return True


def run_adaptive_update(
    db: Session, user: User, today: dt.date | None = None, force: bool = False
) -> AdaptationResult | None:
    """Call after a Strava sync. Returns None if the user has no active plan.

    `force` regenerates future weeks with the current planning logic regardless of the
    usual completion/VDOT triggers - for a user-requested refresh (e.g. after a planning
    bug fix ships) rather than an automatic adaptation. Past weeks are still never
    touched either way."""
    today = today or dt.date.today()
    plan = db.scalar(
        select(PlanRow).where(PlanRow.user_id == user.id, PlanRow.status == "active")
    )
    if plan is None:
        return None

    workouts = list(
        db.scalars(
            select(PlannedWorkout)
            .where(PlannedWorkout.plan_id == plan.id)
            .order_by(PlannedWorkout.date)
        )
    )
    activity_rows = list(
        db.scalars(select(StoredActivity).where(StoredActivity.user_id == user.id))
    )

    matched, missed = _match_and_update_statuses(workouts, activity_rows, today)

    history = [WorkoutOutcome(w.date, w.status) for w in workouts if w.date < today]
    engine_activities = to_engine_activities(activity_rows)
    new_vdot = estimate_fitness(engine_activities, None, today).vdot
    decision = decide_adaptation(history, today, plan.vdot, new_vdot)

    regenerated = False
    if decision.should_regenerate or force:
        regenerated = _regenerate_future_weeks(db, user, plan, workouts, engine_activities, today)

    db.commit()
    reasons = decision.reasons
    if force:
        reasons = [
            *reasons,
            "Future weeks rebuilt with the latest planning logic."
            if regenerated
            else "Too close to the race to rebuild further - the taper/race week is unchanged.",
        ]
    return AdaptationResult(
        matched=matched,
        missed=missed,
        regenerated=regenerated,
        reasons=reasons,
        completion_rate=decision.completion_rate,
    )
