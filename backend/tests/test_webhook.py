import datetime as dt

from sqlalchemy import select

from app.config import settings
from app.db_models import Plan, PlannedWorkout, StoredActivity, StravaToken, User
from tests.conftest import auth_header, run, sign_in


def _event(**overrides):
    event = {
        "object_type": "activity",
        "object_id": 1,
        "aspect_type": "create",
        "owner_id": 42,
        "subscription_id": 1,
        "event_time": 1700000000,
        "updates": {},
    }
    event.update(overrides)
    return event


def test_verify_handshake_echoes_challenge_when_token_matches(client, monkeypatch):
    monkeypatch.setattr(settings, "strava_webhook_verify_token", "shared-secret")
    r = client.get(
        "/api/strava/webhook",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "shared-secret",
            "hub.challenge": "abc123",
        },
    )
    assert r.status_code == 200
    assert r.json() == {"hub.challenge": "abc123"}


def test_verify_handshake_rejects_wrong_token(client, monkeypatch):
    monkeypatch.setattr(settings, "strava_webhook_verify_token", "shared-secret")
    r = client.get(
        "/api/strava/webhook",
        params={"hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "abc123"},
    )
    assert r.status_code == 403


def test_activity_create_event_syncs_and_adapts_for_the_matching_user(client, fake, db_session):
    sign_in(client)  # athlete id 42, per the fake
    fake.activities = [run(1, "2026-11-20", 10, 50)]

    r = client.post("/api/strava/webhook", json=_event())
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}

    user = db_session.scalar(select(User).where(User.strava_athlete_id == 42))
    assert user.last_synced_at is not None
    assert db_session.scalar(select(StoredActivity).where(StoredActivity.user_id == user.id))


def test_activity_event_for_unknown_athlete_is_a_quiet_no_op(client):
    r = client.post("/api/strava/webhook", json=_event(owner_id=999999))
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_activity_delete_event_removes_activity_and_unlinks_workout(client, fake, db_session):
    fake.activities = [run(1, "2026-11-20", 10, 50)]
    client.post("/api/strava/sync", headers=auth_header(sign_in(client)))

    user = db_session.scalar(select(User).where(User.strava_athlete_id == 42))
    activity = db_session.scalar(select(StoredActivity).where(StoredActivity.user_id == user.id))
    plan = Plan(
        user_id=user.id,
        goal="10k",
        race_date=dt.date(2027, 1, 1),
        start_date=dt.date(2026, 11, 1),
        days_per_week=4,
        long_run_day=6,
        vdot=40.0,
        vdot_source="default",
        paces={},
        predicted_race_time_s=2500,
        status="active",
    )
    db_session.add(plan)
    db_session.flush()
    # pretend a planned workout had already been matched to this activity
    workout = PlannedWorkout(
        plan_id=plan.id,
        date=activity.date,
        week_index=1,
        phase="base",
        type="easy",
        title="Easy run",
        description="",
        steps=[],
        distance_m=10000,
        duration_s=3000,
        status="completed",
        matched_activity_id=activity.id,
    )
    db_session.add(workout)
    db_session.commit()

    r = client.post(
        "/api/strava/webhook",
        json=_event(aspect_type="delete", object_id=1, object_type="activity"),
    )
    assert r.status_code == 200

    assert db_session.scalar(select(StoredActivity).where(StoredActivity.strava_id == 1)) is None
    db_session.refresh(workout)
    assert workout.status == "planned"
    assert workout.matched_activity_id is None


def test_athlete_deauthorization_event_drops_the_token_but_keeps_the_user(client, db_session):
    sign_in(client)
    user = db_session.scalar(select(User).where(User.strava_athlete_id == 42))
    assert db_session.scalar(select(StravaToken).where(StravaToken.user_id == user.id))

    r = client.post(
        "/api/strava/webhook",
        json=_event(object_type="athlete", object_id=42, updates={"authorized": "false"}),
    )
    assert r.status_code == 200

    assert db_session.scalar(select(StravaToken).where(StravaToken.user_id == user.id)) is None
    assert db_session.get(User, user.id) is not None
