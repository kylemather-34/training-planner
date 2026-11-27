import datetime as dt

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.db_models import Plan as PlanRow
from app.db_models import StoredActivity, User
from app.deps import current_user
from app.engine import PlanError, PlanRequest, RaceResult, generate_plan
from app.engine.models import Units
from app.garmin_sync import push_workouts
from app.plans import get_owned_plan, plan_to_display, save_plan
from app.schemas import PlanCreateRequest
from app.sync import to_engine_activities

router = APIRouter(prefix="/api/plans", tags=["plans"])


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
        days_per_week=body.days_per_week,
        long_run_day=body.long_run_day,
        goal_time_s=body.goal_time_s,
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
    db.delete(plan)
    db.commit()
