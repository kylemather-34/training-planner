import datetime as dt

from sqlalchemy import select

from app.db_models import PlannedWorkout
from tests.conftest import auth_header, run, sign_in


def test_sync_response_includes_plan_update_when_activity_matches_a_past_workout(
    client, fake, db_session
):
    h = auth_header(sign_in(client))
    plan = client.post(
        "/api/plans",
        json={"goal": "10k", "race_date": "2027-06-01", "days_per_week": 4, "long_run_day": 6},
        headers=h,
    ).json()

    workout_row = db_session.scalar(
        select(PlannedWorkout)
        .where(PlannedWorkout.plan_id == plan["id"])
        .order_by(PlannedWorkout.date)
    )
    yesterday = dt.date.today() - dt.timedelta(days=1)
    workout_row.date = yesterday
    db_session.commit()

    fake.activities = [
        run(1, yesterday.isoformat(), workout_row.distance_m / 1000, workout_row.duration_s / 60)
    ]
    r = client.post("/api/strava/sync", headers=h)

    assert r.status_code == 200
    plan_update = r.json()["plan_update"]
    assert plan_update is not None
    assert plan_update["matched"] == 1

    db_session.refresh(workout_row)
    assert workout_row.status == "completed"
    assert workout_row.matched_activity_id is not None


def test_sync_response_has_no_plan_update_without_an_active_plan(client, fake):
    h = auth_header(sign_in(client))
    r = client.post("/api/strava/sync", headers=h)
    assert r.json()["plan_update"] is None
