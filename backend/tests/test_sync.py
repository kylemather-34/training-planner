import time

from sqlalchemy import select

from app import strava as strava_mod
from app.db_models import StoredActivity, StravaToken
from app.sync import to_engine_activities
from tests.conftest import auth_header, run, sign_in


def _setup(client, fake, activities):
    fake.activities = activities
    return auth_header(sign_in(client))


def test_sync_imports_only_runs_and_flags_races(client, fake, db_session):
    h = _setup(
        client,
        fake,
        [
            run(1, "2026-11-20", 10, 50),
            run(2, "2026-11-15", 5, 22, workout_type=1),
            run(3, "2026-11-18", 40, 90, sport_type="Ride"),
            run(4, "2026-11-19", 8, 45, sport_type="TrailRun"),
            run(5, "2026-11-19", 0, 0),  # no distance: skipped
        ],
    )
    r = client.post("/api/strava/sync", headers=h)
    assert r.json() == {"imported": 3, "updated": 0, "total": 3, "plan_update": None}

    rows = {a.strava_id: a for a in db_session.scalars(select(StoredActivity))}
    assert set(rows) == {1, 2, 4}
    assert rows[2].is_race and not rows[1].is_race
    assert str(rows[1].date) == "2026-11-20"  # local date, not shifted by the fake "Z"


def test_sync_is_idempotent_and_picks_up_edits(client, fake, db_session):
    h = _setup(client, fake, [run(1, "2026-11-20", 10, 50)])
    client.post("/api/strava/sync", headers=h)
    fake.activities = [run(1, "2026-11-20", 10, 48), run(2, "2026-11-22", 6, 30)]
    r = client.post("/api/strava/sync", headers=h)
    assert r.json() == {"imported": 1, "updated": 1, "total": 2, "plan_update": None}
    assert (
        db_session.scalar(select(StoredActivity).where(StoredActivity.strava_id == 1)).moving_time_s
        == 2880
    )


def test_sync_pages_through_results(client, fake, monkeypatch):
    monkeypatch.setattr(strava_mod, "PER_PAGE", 2)
    h = _setup(client, fake, [run(i, "2026-11-20", 5, 25) for i in range(1, 6)])
    assert client.post("/api/strava/sync", headers=h).json()["total"] == 5


def test_first_sync_looks_back_12_weeks_then_incremental(client, fake):
    h = _setup(client, fake, [])
    client.post("/api/strava/sync", headers=h)
    client.post("/api/strava/sync", headers=h)
    afters = [int(p["after"]) for path, p in fake.calls if path.endswith("/activities")]
    now = time.time()
    assert abs(afters[0] - (now - 84 * 86400)) < 60
    assert abs(afters[1] - (now - 7 * 86400)) < 60  # last sync minus the 7-day buffer


def test_expired_token_is_refreshed_and_rotated(client, fake, db_session):
    h = _setup(client, fake, [])
    token = db_session.scalar(select(StravaToken))
    token.expires_at = int(time.time()) - 10
    db_session.commit()
    assert client.post("/api/strava/sync", headers=h).status_code == 200
    refreshes = [
        p for path, p in fake.calls if path == "/oauth/token" and p["grant_type"] == "refresh_token"
    ]
    assert len(refreshes) == 1 and refreshes[0]["refresh_token"] == "RT1"
    activity_call = [p for path, p in fake.calls if path.endswith("/activities")][-1]
    assert activity_call  # fetched after refreshing
    db_session.refresh(token)
    from app.security import decrypt

    assert decrypt(token.refresh_token_enc) == "RT2"  # rotated token was saved


def test_revoked_access_returns_401_with_reconnect_message(client, fake, db_session):
    h = _setup(client, fake, [])
    token = db_session.scalar(select(StravaToken))
    token.expires_at = 0
    db_session.commit()
    fake.reject_refresh = True
    r = client.post("/api/strava/sync", headers=h)
    assert r.status_code == 401 and "sign in with Strava again" in r.json()["detail"]


def test_activities_endpoint_filters_by_days_and_converts_for_engine(client, fake, db_session):
    import datetime as dt

    recent = (dt.date.today() - dt.timedelta(days=3)).isoformat()
    old = (dt.date.today() - dt.timedelta(days=200)).isoformat()
    # The fake ignores `after`, so both runs get stored; the endpoint must still filter.
    h = _setup(client, fake, [run(1, recent, 10, 50), run(2, old, 10, 50)])
    assert client.post("/api/strava/sync", headers=h).json()["total"] == 2

    assert [a["strava_id"] for a in client.get("/api/activities", headers=h).json()] == [1]
    assert len(client.get("/api/activities?days=365", headers=h).json()) == 2

    engine_acts = to_engine_activities(list(db_session.scalars(select(StoredActivity))))
    assert sorted(a.distance_m for a in engine_acts) == [10000.0, 10000.0]
    assert all(a.moving_time_s == 3000 for a in engine_acts)


def test_update_units(client, fake):
    h = _setup(client, fake, [])
    assert client.patch("/api/me", json={"units": "mi"}, headers=h).json()["units"] == "mi"
    assert client.patch("/api/me", json={"units": "furlongs"}, headers=h).status_code == 422


def test_delete_me_deauthorizes_and_erases_data(client, fake, db_session):
    h = _setup(client, fake, [run(1, "2026-11-20", 10, 50)])
    client.post("/api/strava/sync", headers=h)
    assert client.delete("/api/me", headers=h).status_code == 204
    assert any(path == "/oauth/deauthorize" for path, _ in fake.calls)
    from app.db_models import User

    assert db_session.scalars(select(User)).all() == []
    assert db_session.scalars(select(StoredActivity)).all() == []
    assert db_session.scalars(select(StravaToken)).all() == []
    assert client.get("/api/me", headers=h).status_code == 401


def test_delete_me_with_a_saved_plan_does_not_violate_foreign_keys(client, fake, db_session):
    """Regression: Plan/PlannedWorkout rows reference the user, but had no cascade path
    from User, so Postgres rejected the delete for anyone who'd ever made a plan."""
    from app.db_models import Plan, PlannedWorkout, User

    h = _setup(client, fake, [run(1, "2026-11-20", 10, 50)])
    plan = client.post(
        "/api/plans",
        json={"goal": "10k", "race_date": "2027-06-01", "days_per_week": 4, "long_run_day": 6},
        headers=h,
    ).json()
    assert plan["id"]  # sanity check the plan was actually created

    assert client.delete("/api/me", headers=h).status_code == 204
    assert db_session.scalars(select(User)).all() == []
    assert db_session.scalars(select(Plan)).all() == []
    assert db_session.scalars(select(PlannedWorkout)).all() == []
