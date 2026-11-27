from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.db_models import Plan as PlanRow
from app.db_models import PlannedWorkout, User
from app.deps import current_user
from app.garmin_client import Connected, GarminAuthError, MfaRequired, begin_connect, complete_mfa
from app.garmin_client import disconnect as garmin_disconnect
from app.garmin_sync import push_workouts

router = APIRouter(prefix="/api/garmin", tags=["garmin"])


class ConnectRequest(BaseModel):
    email: str
    password: str


class MfaRequest(BaseModel):
    state_token: str
    mfa_code: str


class ConnectResult(BaseModel):
    status: str  # "connected" | "mfa_required"
    state_token: str | None = None


class PushResult(BaseModel):
    pushed: int
    failed: int
    errors: list[str]


def _to_connect_result(outcome: Connected | MfaRequired) -> ConnectResult:
    if isinstance(outcome, MfaRequired):
        return ConnectResult(status="mfa_required", state_token=outcome.state_token)
    return ConnectResult(status="connected")


@router.post("/connect")
def connect(
    body: ConnectRequest, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> ConnectResult:
    # 401 is reserved for "your RunPlanner session expired" (see the frontend's global
    # interceptor), so a rejected Garmin password - a different kind of auth failure -
    # has to be a different status code, or the frontend would sign the user out of
    # RunPlanner itself over a typo'd Garmin password.
    try:
        outcome = begin_connect(db, user, body.email, body.password)
    except GarminAuthError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    return _to_connect_result(outcome)


@router.post("/connect/mfa")
def connect_mfa(
    body: MfaRequest, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> ConnectResult:
    try:
        outcome = complete_mfa(db, user, body.state_token, body.mfa_code)
    except GarminAuthError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    return _to_connect_result(outcome)


@router.delete("", status_code=204)
def disconnect(user: User = Depends(current_user), db: Session = Depends(get_db)) -> None:
    garmin_disconnect(db, user)


@router.post("/sync-plan")
def sync_plan(user: User = Depends(current_user), db: Session = Depends(get_db)) -> PushResult:
    plan = db.scalar(
        select(PlanRow).where(PlanRow.user_id == user.id, PlanRow.status == "active")
    )
    if plan is None:
        raise HTTPException(status_code=404, detail="No active plan")
    workouts = list(
        db.scalars(select(PlannedWorkout).where(PlannedWorkout.plan_id == plan.id))
    )
    result = push_workouts(db, user, workouts)
    return PushResult(pushed=result.pushed, failed=result.failed, errors=result.errors)
