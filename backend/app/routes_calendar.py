"""Calendar sync via a subscribable .ics feed - works with Apple Calendar, Google
Calendar, or any app with "subscribe by URL", with no OAuth app registered with either
platform. The feed URL itself (an unguessable token, not a session Bearer token calendar
apps have no way to send) is what gates access, so it's revocable by rotating the token.
"""

import secrets

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.calendar_feed import build_ics
from app.config import settings
from app.db import get_db
from app.db_models import Plan as PlanRow
from app.db_models import PlannedWorkout, User
from app.deps import current_user

router = APIRouter(tags=["calendar"])


class CalendarFeedOut(BaseModel):
    feed_url: str


def _feed_url(token: str) -> str:
    return f"{settings.backend_url}/api/calendar/{token}.ics"


@router.post("/api/me/calendar-token")
def issue_calendar_token(
    user: User = Depends(current_user), db: Session = Depends(get_db)
) -> CalendarFeedOut:
    """Creates (or rotates, invalidating any previous link) the user's feed URL."""
    user.calendar_token = secrets.token_urlsafe(24)
    db.commit()
    return CalendarFeedOut(feed_url=_feed_url(user.calendar_token))


@router.get("/api/me/calendar-token")
def get_calendar_token(
    user: User = Depends(current_user), db: Session = Depends(get_db)
) -> CalendarFeedOut | None:
    if user.calendar_token is None:
        return None
    return CalendarFeedOut(feed_url=_feed_url(user.calendar_token))


@router.get("/api/calendar/{token}.ics")
def calendar_feed(token: str, db: Session = Depends(get_db)) -> Response:
    user = db.scalar(select(User).where(User.calendar_token == token))
    if user is None:
        raise HTTPException(status_code=404, detail="Not found")

    plan = db.scalar(
        select(PlanRow).where(PlanRow.user_id == user.id, PlanRow.status == "active")
    )
    workouts: list[PlannedWorkout] = []
    if plan is not None:
        workouts = list(
            db.scalars(select(PlannedWorkout).where(PlannedWorkout.plan_id == plan.id))
        )
    return Response(content=build_ics(workouts), media_type="text/calendar; charset=utf-8")
