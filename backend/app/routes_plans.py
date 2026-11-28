import datetime as dt
from dataclasses import asdict
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adaptive import AdaptationResult, run_adaptive_update
from app.db import get_db
from app.db_models import Plan as PlanRow
from app.db_models import PlannedWorkout, StoredActivity, User
from app.deps import current_user
from app.engine import PlanError, PlanRequest, RaceResult, generate_plan
from app.engine.models import Units
from app.garmin_sync import clear_schedule, push_workouts, unschedule_workouts
from app.plans import (
    get_owned_plan,
    get_owned_workout,
    plan_to_display,
    save_plan,
    workout_to_display,
)
from app.schemas import PlanCreateRequest, TimeTrialIn, WorkoutRescheduleIn
from app.sync import to_engine_activities

router = APIRouter(prefix="/api/plans", tags=["plans"])
workout_router = APIRouter(prefix="/api/workouts", tags=["plans"])


class WorkoutStatusUpdate(BaseModel):
    status: Literal["planned", "completed", "missed"]


def _adaptation_result_dict(adaptation: AdaptationResult | None) -> dict:
    if adaptation is None:
        return {
            "matched": 0,
            "missed": 0,
            "regenerated": False,
            "reasons": [],
            "completion_rate": None,
        }
    return asdict(adaptation)


@workout_router.patch("/{workout_id}")
def update_workout_status(
    workout_id: int,
    body: WorkoutStatusUpdate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Manually mark a workout done (or undo that) - for runs not tracked on Strava at
    all, or just to fix a bad auto-match. Clears any auto-matched activity link, since
    a manual status change should win over whatever the matcher decided."""
    workout = get_owned_workout(db, user, workout_id)
    workout.status = body.status
    workout.matched_activity_id = None
    db.commit()
    return workout_to_display(workout, Units(user.units))


@workout_router.patch("/{workout_id}/date")
def reschedule_workout(
    workout_id: int,
    body: WorkoutRescheduleIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Moves a not-yet-done run to a different day within its own week - e.g. a
    schedule conflict came up. Swaps with whatever's already on that day so no day
    ends up doubled or empty; the week's structure and periodization are untouched."""
    workout = get_owned_workout(db, user, workout_id)
    if workout.status != "planned":
        raise HTTPException(
            status_code=422, detail="Only a run that hasn't happened yet can be moved."
        )
    new_date = body.date
    if new_date < dt.date.today():
        raise HTTPException(status_code=422, detail="Can't move a run into the past.")
    week_start = workout.date - dt.timedelta(days=workout.date.weekday())
    week_end = week_start + dt.timedelta(days=6)
    if not (week_start <= new_date <= week_end):
        raise HTTPException(
            status_code=422, detail="Can only move a run within its current week."
        )
    if new_date == workout.date:
        return workout_to_display(workout, Units(user.units))

    swapped = db.scalar(
        select(PlannedWorkout).where(
            PlannedWorkout.plan_id == workout.plan_id, PlannedWorkout.date == new_date
        )
    )
    if swapped is not None and swapped.status != "planned":
        raise HTTPException(
            status_code=422, detail="That day already has a completed or missed run."
        )

    old_date = workout.date
    workout.date = new_date
    moved = [workout]
    if swapped is not None:
        swapped.date = old_date
        moved.append(swapped)
    db.commit()

    if user.garmin is not None:
        clear_schedule(db, user, moved)
        db.commit()
        push_workouts(db, user, moved)

    return workout_to_display(workout, Units(user.units))


@router.post("")
def create_plan(
    body: PlanCreateRequest, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict:
    activities = to_engine_activities(
        list(db.scalars(select(StoredActivity).where(StoredActivity.user_id == user.id)))
    )
    req = PlanRequest(
        goal=body.goal,
        race_date=body.race_date,
        today=dt.date.today(),
        run_days=tuple(body.run_days),
        goal_time_s=body.goal_time_s,
        long_run_target_m=body.long_run_target_m,
        recent_race=RaceResult(**body.recent_race.model_dump()) if body.recent_race else None,
        activities=activities,
    )
    try:
        plan = generate_plan(req)
    except PlanError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e

    row = save_plan(db, user, plan, req)
    display = plan_to_display(db, row, Units(user.units))
    if user.garmin is not None:
        push = push_workouts(db, user, row.workouts)
        display["garmin_push"] = {
            "pushed": push.pushed,
            "failed": push.failed,
            "errors": push.errors,
        }
    return display


@router.get("/active")
def get_active_plan(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    plan = db.scalar(
        select(PlanRow).where(PlanRow.user_id == user.id, PlanRow.status == "active")
    )
    if plan is None:
        raise HTTPException(status_code=404, detail="No active plan")
    return plan_to_display(db, plan, Units(user.units))


@router.get("/{plan_id}")
def get_plan(
    plan_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict:
    plan = get_owned_plan(db, user, plan_id)
    return plan_to_display(db, plan, Units(user.units))


@router.delete("/{plan_id}", status_code=204)
def delete_plan(
    plan_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> None:
    plan = get_owned_plan(db, user, plan_id)
    if user.garmin is not None:
        unschedule_workouts(db, user, plan.workouts)
    db.delete(plan)
    db.commit()


@router.post("/time-trial")
def log_time_trial(
    body: TimeTrialIn, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict:
    """Records a mid-plan time trial/race as a real race effort - it feeds the same
    fitness estimate as a Strava race would, and can trigger the usual adaptation."""
    db.add(
        StoredActivity(
            user_id=user.id,
            source="manual",
            date=body.date or dt.date.today(),
            name="Time trial",
            distance_m=body.distance_m,
            moving_time_s=round(body.time_s),
            is_race=True,
        )
    )
    db.commit()
    return _adaptation_result_dict(run_adaptive_update(db, user))


@router.post("/regenerate")
def regenerate_plan(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Rebuilds future weeks with the current planning logic right now, instead of
    waiting for the usual completion/VDOT-drop triggers - e.g. after a planning fix
    ships. Past weeks are never touched."""
    adaptation = run_adaptive_update(db, user, force=True)
    if adaptation is None:
        raise HTTPException(status_code=404, detail="No active plan")
    return _adaptation_result_dict(adaptation)
