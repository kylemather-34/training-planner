"""Persist engine-generated plans and render them for the API.

The engine (app/engine) is pure and knows nothing about the database; this module is the
boundary that saves its output and converts stored rows back into display-ready JSON.
"""

from dataclasses import asdict

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db_models import Plan as PlanRow
from app.db_models import PlannedWorkout, User
from app.engine import Plan as EnginePlan
from app.engine import PlanRequest
from app.engine.models import RaceResult, Units, Week
from app.engine.units import format_distance, format_duration, format_pace


def get_owned_plan(db: Session, user: User, plan_id: int) -> PlanRow:
    plan = db.get(PlanRow, plan_id)
    if plan is None or plan.user_id != user.id:
        raise HTTPException(status_code=404, detail="Plan not found")
    return plan


def get_owned_workout(db: Session, user: User, workout_id: int) -> PlannedWorkout:
    workout = db.get(PlannedWorkout, workout_id)
    if workout is None or workout.plan.user_id != user.id:
        raise HTTPException(status_code=404, detail="Workout not found")
    return workout


def build_workout_rows(
    plan_id: int, weeks: list[Week], week_index_offset: int = 0
) -> list[PlannedWorkout]:
    """PlannedWorkout rows for a generated plan's weeks, e.g. for a fresh save or to splice
    in regenerated future weeks (week_index_offset shifts indices to continue an existing plan)."""
    rows = []
    for week in weeks:
        for workout in week.workouts:
            rows.append(
                PlannedWorkout(
                    plan_id=plan_id,
                    date=workout.date,
                    week_index=week.index + week_index_offset,
                    phase=week.phase.value,
                    type=workout.type.value,
                    title=workout.title,
                    description=workout.description,
                    steps=jsonable_encoder(workout.steps),
                    distance_m=workout.distance_m,
                    duration_s=workout.duration_s,
                )
            )
    return rows


def save_plan(db: Session, user: User, plan: EnginePlan, req: PlanRequest) -> PlanRow:
    """Archive the user's current active plan (if any) and save `plan` as the new active one."""
    db.query(PlanRow).filter(PlanRow.user_id == user.id, PlanRow.status == "active").update(
        {"status": "archived"}
    )

    row = PlanRow(
        user_id=user.id,
        goal=plan.goal.value,
        race_date=plan.race_date,
        start_date=plan.start_date,
        run_days=list(req.run_days),
        long_run_target_m=req.long_run_target_m,
        goal_time_s=req.goal_time_s,
        recent_race=asdict(req.recent_race) if req.recent_race else None,
        vdot=plan.vdot,
        vdot_source=plan.vdot_source,
        paces=jsonable_encoder(plan.paces),
        predicted_race_time_s=plan.predicted_race_time_s,
        warnings=plan.warnings,
        status="active",
    )
    db.add(row)
    db.flush()

    for workout_row in build_workout_rows(row.id, plan.weeks):
        db.add(workout_row)
    db.commit()
    db.refresh(row)
    return row


def _step_display(step: dict, units: Units) -> dict:
    if step.get("kind") == "repeat":
        return {**step, "steps": [_step_display(s, units) for s in step["steps"]]}
    pace = f"{format_pace(step['pace_fast'], units)} to {format_pace(step['pace_slow'], units)}"
    out = {**step, "pace": pace}
    if step.get("distance_m") is not None:
        out["distance"] = format_distance(step["distance_m"], units)
    if step.get("duration_s") is not None:
        out["duration"] = format_duration(step["duration_s"])
    return out


def workout_to_display(workout: PlannedWorkout, units: Units) -> dict:
    return {
        "id": workout.id,
        "date": workout.date,
        "week_index": workout.week_index,
        "phase": workout.phase,
        "type": workout.type,
        "title": workout.title,
        "description": workout.description,
        "distance_m": workout.distance_m,
        "distance": format_distance(workout.distance_m, units),
        "duration_s": workout.duration_s,
        "duration": format_duration(workout.duration_s),
        "status": workout.status,
        "matched_activity_id": workout.matched_activity_id,
        "steps": [_step_display(s, units) for s in workout.steps],
    }


def plan_to_display(db: Session, plan: PlanRow, units: Units) -> dict:
    workouts = db.scalars(
        select(PlannedWorkout)
        .where(PlannedWorkout.plan_id == plan.id)
        .order_by(PlannedWorkout.date)
    )
    weeks: dict[int, dict] = {}
    for workout in workouts:
        week = weeks.setdefault(
            workout.week_index,
            {"index": workout.week_index, "phase": workout.phase, "workouts": []},
        )
        week["workouts"].append(workout_to_display(workout, units))

    z = plan.paces
    return {
        "id": plan.id,
        "goal": plan.goal,
        "race_date": plan.race_date,
        "start_date": plan.start_date,
        "run_days": plan.run_days,
        "long_run_target_m": plan.long_run_target_m,
        "goal_time_s": plan.goal_time_s,
        "goal_time": format_duration(plan.goal_time_s) if plan.goal_time_s else None,
        "recent_race": RaceResult(**plan.recent_race) if plan.recent_race else None,
        "vdot": plan.vdot,
        "vdot_source": plan.vdot_source,
        "units": units.value,
        "paces": {
            "easy": f"{format_pace(z['easy_fast'], units)} to {format_pace(z['easy_slow'], units)}",
            "marathon": format_pace(z["marathon"], units),
            "threshold": format_pace(z["threshold"], units),
            "interval": format_pace(z["interval"], units),
            "repetition": format_pace(z["repetition"], units),
        },
        "predicted_race_time_s": plan.predicted_race_time_s,
        "predicted_race_time": format_duration(plan.predicted_race_time_s),
        "warnings": plan.warnings,
        "status": plan.status,
        "created_at": plan.created_at,
        "weeks": [weeks[i] for i in sorted(weeks)],
    }
