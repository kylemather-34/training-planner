"""Pushes upcoming planned workouts into a user's Garmin Connect account, so they sync to
their watch automatically - see app/export/garmin.py for the workout builder and
app/garmin_client.py for the session handling.

Note: the exact response shape of Garmin's (undocumented, unofficial) workout endpoints
isn't verifiable without a live account. `workoutId`/`workoutScheduleId` below are the
conventional Garmin Connect field names, but if a real push ever fails with "couldn't
read back Garmin's workout id", that's the first thing to check against the actual
response.
"""

import datetime as dt
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.db_models import PlannedWorkout, User
from app.export.garmin import build_garmin_workout
from app.garmin_client import GarminAuthError, get_client_for_user


@dataclass
class GarminPushResult:
    pushed: int = 0
    failed: int = 0
    errors: list[str] = field(default_factory=list)


def push_workouts(db: Session, user: User, workouts: list[PlannedWorkout]) -> GarminPushResult:
    """Pushes/schedules each workout that hasn't happened yet. Safe to call repeatedly -
    a previously pushed workout is updated in place rather than duplicated."""
    result = GarminPushResult()
    if user.garmin is None:
        return result
    try:
        client = get_client_for_user(db, user)
    except GarminAuthError as e:
        result.errors.append(str(e))
        return result

    today = dt.date.today()
    for workout in workouts:
        if workout.date < today:
            continue
        try:
            payload = build_garmin_workout(
                workout.title, workout.steps, workout.duration_s
            ).to_dict()
            if workout.garmin_workout_id:
                client.update_workout(workout.garmin_workout_id, payload)
                workout_id = workout.garmin_workout_id
            else:
                created = client.upload_workout(payload)
                workout_id = str(created.get("workoutId") or "")
                if not workout_id:
                    raise ValueError("couldn't read back Garmin's workout id")
                workout.garmin_workout_id = workout_id

            if not workout.garmin_schedule_id:
                scheduled = client.schedule_workout(workout_id, workout.date.isoformat())
                schedule_id = scheduled.get("workoutScheduleId")
                if schedule_id:
                    workout.garmin_schedule_id = str(schedule_id)
            result.pushed += 1
        except Exception as e:
            result.failed += 1
            result.errors.append(f"{workout.title} ({workout.date}): {e}")

    db.commit()
    return result


def clear_schedule(db: Session, user: User, workouts: list[PlannedWorkout]) -> None:
    """Cancels a workout's Garmin calendar entry without deleting the workout itself,
    so a later push_workouts() call reschedules it at its (now updated) date instead
    of leaving it on the old one."""
    if user.garmin is None:
        return
    try:
        client = get_client_for_user(db, user)
    except GarminAuthError:
        return
    for workout in workouts:
        if workout.garmin_schedule_id:
            try:
                client.unschedule_workout(workout.garmin_schedule_id)
            except Exception:
                pass
            workout.garmin_schedule_id = None


def unschedule_workouts(db: Session, user: User, workouts: list[PlannedWorkout]) -> None:
    """Best-effort cleanup for workouts being deleted/replaced (e.g. plan regeneration) -
    the local row is being removed regardless, so failures here are swallowed."""
    if user.garmin is None or not workouts:
        return
    try:
        client = get_client_for_user(db, user)
    except GarminAuthError:
        return
    for workout in workouts:
        try:
            if workout.garmin_schedule_id:
                client.unschedule_workout(workout.garmin_schedule_id)
            if workout.garmin_workout_id:
                client.delete_workout(workout.garmin_workout_id)
        except Exception:
            pass
