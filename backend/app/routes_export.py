"""Export saved plans/workouts as watch-importable files (.fit, .tcx, and a plan-wide .zip)."""

import datetime as dt

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.db_models import PlannedWorkout, User
from app.deps import current_user
from app.export import build_fit, build_plan_zip, build_tcx, workout_filename
from app.plans import get_owned_plan, get_owned_workout

router = APIRouter(prefix="/api", tags=["export"])


@router.get("/workouts/{workout_id}/export.fit")
def export_workout_fit(
    workout_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> Response:
    workout = get_owned_workout(db, user, workout_id)
    data = build_fit(workout.title, workout.steps, dt.datetime.combine(workout.date, dt.time()))
    name = workout_filename(workout.week_index, workout.date, workout.title, "fit")
    return Response(
        content=data,
        media_type="application/vnd.ant.fit",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.get("/workouts/{workout_id}/export.tcx")
def export_workout_tcx(
    workout_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> Response:
    workout = get_owned_workout(db, user, workout_id)
    data = build_tcx(workout.title, workout.steps, workout.date)
    name = workout_filename(workout.week_index, workout.date, workout.title, "tcx")
    return Response(
        content=data,
        media_type="application/vnd.garmin.tcx+xml",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.get("/plans/{plan_id}/export.zip")
def export_plan_zip(
    plan_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> Response:
    plan = get_owned_plan(db, user, plan_id)
    workouts = db.scalars(
        select(PlannedWorkout)
        .where(PlannedWorkout.plan_id == plan.id)
        .order_by(PlannedWorkout.date)
    )
    data = build_plan_zip([(w.week_index, w.date, w.title, w.steps) for w in workouts])
    return Response(
        content=data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{plan.goal}-training-plan.zip"'},
    )
