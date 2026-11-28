import datetime as dt
import time

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.adaptive import run_adaptive_update
from app.db import get_db
from app.db_models import StoredActivity, User
from app.deps import current_user
from app.engine.fitness import estimate_fitness
from app.engine.models import Units
from app.strava import StravaAuthError, StravaClient, StravaError, StravaRateLimited, get_strava
from app.sync import fresh_access_token, sync_user, to_engine_activities

router = APIRouter(prefix="/api", tags=["me"])


class MeOut(BaseModel):
    id: int
    first_name: str
    last_name: str
    units: Units
    last_synced_at: int | None
    activity_count: int
    garmin_connected: bool


class MeUpdate(BaseModel):
    units: Units


class ActivityOut(BaseModel):
    strava_id: int | None
    source: str
    date: dt.date
    name: str
    distance_m: float
    moving_time_s: int
    is_race: bool


class FitnessOut(BaseModel):
    baseline_weekly_km: float
    longest_run_km: float
    vdot: float
    vdot_source: str
    warnings: list[str]


class PlanUpdateOut(BaseModel):
    matched: int
    missed: int
    regenerated: bool
    reasons: list[str]
    completion_rate: float | None


class SyncOut(BaseModel):
    imported: int
    updated: int
    total: int
    plan_update: PlanUpdateOut | None = None


def _me(db: Session, user: User) -> MeOut:
    count = db.scalar(
        select(func.count()).select_from(StoredActivity).where(StoredActivity.user_id == user.id)
    )
    return MeOut(
        id=user.id,
        first_name=user.first_name,
        last_name=user.last_name,
        units=Units(user.units),
        last_synced_at=user.last_synced_at,
        activity_count=count or 0,
        garmin_connected=user.garmin is not None,
    )


@router.get("/me")
def get_me(user: User = Depends(current_user), db: Session = Depends(get_db)) -> MeOut:
    return _me(db, user)


@router.patch("/me")
def update_me(
    body: MeUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> MeOut:
    user.units = body.units.value
    db.commit()
    return _me(db, user)


@router.delete("/me", status_code=204)
def delete_me(
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    strava: StravaClient = Depends(get_strava),
) -> Response:
    """Disconnect from Strava and delete all of this user's data."""
    try:  # best effort: revoke at Strava, but always delete our copy
        strava.deauthorize(fresh_access_token(db, user, strava, int(time.time())))
    except StravaError:
        pass
    db.delete(user)
    db.commit()
    return Response(status_code=204)


@router.post("/strava/sync")
def sync(
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    strava: StravaClient = Depends(get_strava),
) -> SyncOut:
    try:
        result = sync_user(db, user, strava)
    except StravaAuthError:
        raise HTTPException(
            401, "Strava connection expired. Please sign in with Strava again."
        ) from None
    except StravaRateLimited:
        raise HTTPException(429, "Strava rate limit reached. Try again in a few minutes.") from None
    except StravaError:
        raise HTTPException(502, "Could not reach Strava. Try again shortly.") from None

    adaptation = run_adaptive_update(db, user)
    return SyncOut(
        imported=result.imported,
        updated=result.updated,
        total=result.total,
        plan_update=PlanUpdateOut(**vars(adaptation)) if adaptation else None,
    )


@router.get("/activities")
def list_activities(
    days: int = Query(84, ge=1, le=730),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[ActivityOut]:
    since = dt.date.today() - dt.timedelta(days=days)
    rows = db.scalars(
        select(StoredActivity)
        .where(StoredActivity.user_id == user.id, StoredActivity.date >= since)
        .order_by(StoredActivity.date.desc())
    )
    return [
        ActivityOut(
            strava_id=r.strava_id,
            source=r.source,
            date=r.date,
            name=r.name,
            distance_m=r.distance_m,
            moving_time_s=r.moving_time_s,
            is_race=r.is_race,
        )
        for r in rows
    ]


@router.get("/me/fitness")
def get_fitness(user: User = Depends(current_user), db: Session = Depends(get_db)) -> FitnessOut:
    """Current fitness snapshot from synced history - shown on the plan builder so
    someone can see what their training actually looks like before setting a goal."""
    activities = to_engine_activities(
        list(db.scalars(select(StoredActivity).where(StoredActivity.user_id == user.id)))
    )
    fit = estimate_fitness(activities, None, dt.date.today())
    return FitnessOut(
        baseline_weekly_km=round(fit.baseline_weekly_km, 1),
        longest_run_km=round(fit.longest_run_km, 1),
        vdot=round(fit.vdot, 1),
        vdot_source=fit.source,
        warnings=fit.warnings,
    )
