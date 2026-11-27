"""Import runs from Strava into our database, and convert them for the plan engine."""

import datetime as dt
import time
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db_models import StoredActivity, StravaToken, User
from app.engine import Activity
from app.engine.fitness import LOOKBACK_DAYS
from app.security import decrypt, encrypt
from app.strava import StravaAuthError, StravaClient

RUN_TYPES = {"Run", "TrailRun", "VirtualRun"}
RESYNC_BUFFER_S = 7 * 86400  # re-fetch a week back to catch late uploads and edits
REFRESH_MARGIN_S = 120
STRAVA_RACE_WORKOUT_TYPE = 1  # for runs, workout_type 1 == "Race"


@dataclass
class SyncResult:
    imported: int
    updated: int
    total: int


def save_tokens(db: Session, user: User, data: dict, scope: str | None = None) -> None:
    token = user.token or StravaToken(user=user, scope=scope or "")
    token.access_token_enc = encrypt(data["access_token"])
    token.refresh_token_enc = encrypt(data["refresh_token"])
    token.expires_at = int(data["expires_at"])
    if scope is not None:
        token.scope = scope
    db.add(token)


def fresh_access_token(db: Session, user: User, strava: StravaClient, now: int) -> str:
    token = user.token
    if token is None:
        raise StravaAuthError("No Strava connection for this user")
    if token.expires_at - REFRESH_MARGIN_S <= now:
        # Strava may rotate the refresh token, so always store what it returns.
        save_tokens(db, user, strava.refresh(decrypt(token.refresh_token_enc)))
        db.commit()
    return decrypt(user.token.access_token_enc)


def sync_user(db: Session, user: User, strava: StravaClient, now: int | None = None) -> SyncResult:
    now = now or int(time.time())
    access = fresh_access_token(db, user, strava, now)
    after = (
        user.last_synced_at - RESYNC_BUFFER_S
        if user.last_synced_at
        else now - LOOKBACK_DAYS * 86400
    )

    runs = [
        a
        for a in strava.activities(access, after)
        if a.get("sport_type", a.get("type")) in RUN_TYPES
        and a.get("distance", 0) > 0
        and a.get("moving_time", 0) > 0
    ]
    ids = [a["id"] for a in runs]
    existing = (
        {
            row.strava_id: row
            for row in db.scalars(
                select(StoredActivity).where(
                    StoredActivity.user_id == user.id, StoredActivity.strava_id.in_(ids)
                )
            )
        }
        if ids
        else {}
    )

    imported = updated = 0
    for a in runs:
        row = existing.get(a["id"])
        if row is None:
            row = StoredActivity(user_id=user.id, strava_id=a["id"])
            db.add(row)
            imported += 1
        else:
            updated += 1
        # start_date_local is the athlete's wall-clock time (its trailing "Z" is not real UTC).
        row.date = dt.date.fromisoformat(a["start_date_local"][:10])
        row.name = a.get("name", "")[:300]
        row.distance_m = float(a["distance"])
        row.moving_time_s = int(a["moving_time"])
        row.sport_type = a.get("sport_type", a.get("type", "Run"))
        row.is_race = a.get("workout_type") == STRAVA_RACE_WORKOUT_TYPE

    user.last_synced_at = now
    db.commit()
    total = db.scalar(
        select(func.count()).select_from(StoredActivity).where(StoredActivity.user_id == user.id)
    )
    return SyncResult(imported, updated, total or 0)


def to_engine_activities(rows: list[StoredActivity]) -> list[Activity]:
    return [Activity(r.date, r.distance_m, r.moving_time_s, r.is_race) for r in rows]
