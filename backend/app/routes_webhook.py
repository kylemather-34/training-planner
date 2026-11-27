"""Strava push subscriptions (webhooks): https://developers.strava.com/docs/webhooks/

One subscription per Strava API app (not per user) - created once, out of band, with a
curl command documented in the README, not through an in-app endpoint. Strava verifies
ownership of the callback URL once at subscribe time (the GET handshake below) using a
shared verify_token; after that, event deliveries (POST) are NOT signed or authenticated
in any way. That's a known, documented limitation of Strava's webhook design, not an
oversight here - treat every POST body as untrusted and only ever use it to look up a
user and re-pull *that user's own* data with tokens we already hold for them.

We always respond 200 quickly (Strava expects a response within 2 seconds) and do the
actual sync/adapt work in a background task, using a fresh DB session rather than the
request-scoped one (which may be torn down before a background task runs).
"""

from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select

from app import db as db_module
from app.adaptive import run_adaptive_update
from app.config import settings
from app.db_models import PlannedWorkout, StoredActivity, User
from app.strava import StravaClient, StravaError, get_strava
from app.sync import sync_user

router = APIRouter(prefix="/api/strava", tags=["webhook"])


class WebhookEvent(BaseModel):
    object_type: Literal["activity", "athlete"]
    object_id: int
    aspect_type: Literal["create", "update", "delete"]
    owner_id: int
    subscription_id: int
    event_time: int
    updates: dict[str, str] = {}


def _process_activity_upsert(strava: StravaClient, owner_id: int) -> None:
    with db_module.SessionLocal() as db:
        user = db.scalar(select(User).where(User.strava_athlete_id == owner_id))
        if user is None:
            return
        try:
            sync_user(db, user, strava)
        except StravaError:
            return
        run_adaptive_update(db, user)


def _process_activity_delete(owner_id: int, strava_activity_id: int) -> None:
    with db_module.SessionLocal() as db:
        user = db.scalar(select(User).where(User.strava_athlete_id == owner_id))
        if user is None:
            return
        activity = db.scalar(
            select(StoredActivity).where(
                StoredActivity.user_id == user.id, StoredActivity.strava_id == strava_activity_id
            )
        )
        if activity is None:
            return
        workout = db.scalar(
            select(PlannedWorkout).where(PlannedWorkout.matched_activity_id == activity.id)
        )
        if workout is not None:
            workout.matched_activity_id = None
            workout.status = "planned"
        db.delete(activity)
        db.commit()


def _process_deauthorization(owner_id: int) -> None:
    """The athlete revoked access from Strava's side. Drop the now-invalid token, but
    leave their saved plans/activities alone - that's what DELETE /api/me is for."""
    with db_module.SessionLocal() as db:
        user = db.scalar(select(User).where(User.strava_athlete_id == owner_id))
        if user is None or user.token is None:
            return
        db.delete(user.token)
        db.commit()


@router.get("/webhook")
def verify_webhook_subscription(
    hub_mode: str = Query(alias="hub.mode"),
    hub_challenge: str = Query(alias="hub.challenge"),
    hub_verify_token: str = Query(alias="hub.verify_token"),
) -> dict:
    if hub_mode != "subscribe" or hub_verify_token != settings.strava_webhook_verify_token:
        raise HTTPException(status_code=403, detail="Verification failed")
    return {"hub.challenge": hub_challenge}


@router.post("/webhook")
def receive_webhook_event(
    event: WebhookEvent,
    background_tasks: BackgroundTasks,
    strava: StravaClient = Depends(get_strava),
) -> dict:
    if event.object_type == "athlete" and event.updates.get("authorized") == "false":
        background_tasks.add_task(_process_deauthorization, event.owner_id)
    elif event.object_type == "activity" and event.aspect_type in ("create", "update"):
        background_tasks.add_task(_process_activity_upsert, strava, event.owner_id)
    elif event.object_type == "activity" and event.aspect_type == "delete":
        background_tasks.add_task(_process_activity_delete, event.owner_id, event.object_id)
    return {"status": "ok"}
