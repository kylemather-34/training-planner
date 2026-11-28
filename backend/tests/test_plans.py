from app.db_models import Plan as PlanRow
from app.db_models import User
from app.routes_auth import SESSION_TTL_S
from app.security import create_token
from tests.conftest import auth_header, run, sign_in


def _signed_in(client, fake, activities=None):
    fake.activities = activities or []
    h = auth_header(sign_in(client))
    if activities:
        client.post("/api/strava/sync", headers=h)
    return h


def _body(**overrides):
    body = {"goal": "10k", "race_date": "2027-03-01", "run_days": [0, 2, 4, 6]}
    body.update(overrides)
    return body


def test_create_plan_saves_and_returns_display(client, fake):
    h = _signed_in(client, fake, [run(i, f"2026-10-{i:02d}", 10, 50) for i in range(1, 6)])
    r = client.post("/api/plans", json=_body(), headers=h)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "active"
    assert body["units"] == "km"
    assert body["weeks"][-1]["workouts"][-1]["type"] == "race"
    assert body["paces"]["threshold"].endswith("/km")
    step = body["weeks"][0]["workouts"][0]["steps"][0]
    assert "pace" in step


def test_create_plan_uses_miles_for_user_units(client, fake):
    h = _signed_in(client, fake)
    client.patch("/api/me", json={"units": "mi"}, headers=h)
    r = client.post("/api/plans", json=_body(), headers=h)
    assert r.status_code == 200
    assert r.json()["units"] == "mi"
    assert r.json()["paces"]["threshold"].endswith("/mi")


def test_create_plan_validation_error_is_422(client, fake):
    h = _signed_in(client, fake)
    r = client.post("/api/plans", json=_body(race_date="2026-12-01"), headers=h)
    assert r.status_code == 422


def test_get_active_plan(client, fake):
    h = _signed_in(client, fake)
    created = client.post("/api/plans", json=_body(), headers=h).json()
    r = client.get("/api/plans/active", headers=h)
    assert r.status_code == 200
    assert r.json()["id"] == created["id"]


def test_no_active_plan_is_404(client, fake):
    h = _signed_in(client, fake)
    assert client.get("/api/plans/active", headers=h).status_code == 404


def test_creating_a_new_plan_archives_the_old_one(client, fake, db_session):
    h = _signed_in(client, fake)
    first = client.post("/api/plans", json=_body(), headers=h).json()
    second_body = _body(goal="5k", race_date="2027-02-01")
    second = client.post("/api/plans", json=second_body, headers=h).json()

    assert client.get("/api/plans/active", headers=h).json()["id"] == second["id"]
    assert db_session.get(PlanRow, first["id"]).status == "archived"
    # the old plan is still fetchable directly by id
    assert client.get(f"/api/plans/{first['id']}", headers=h).status_code == 200


def test_get_or_delete_another_users_plan_is_404(client, fake, db_session):
    h1 = _signed_in(client, fake)
    plan = client.post("/api/plans", json=_body(), headers=h1).json()

    other = User(strava_athlete_id=99)
    db_session.add(other)
    db_session.commit()
    token = create_token("session", SESSION_TTL_S, sub=str(other.id))
    h2 = {"Authorization": f"Bearer {token}"}

    assert client.get(f"/api/plans/{plan['id']}", headers=h2).status_code == 404
    assert client.delete(f"/api/plans/{plan['id']}", headers=h2).status_code == 404


def test_delete_plan(client, fake, db_session):
    h = _signed_in(client, fake)
    plan = client.post("/api/plans", json=_body(), headers=h).json()
    assert client.delete(f"/api/plans/{plan['id']}", headers=h).status_code == 204
    assert client.get(f"/api/plans/{plan['id']}", headers=h).status_code == 404
    assert db_session.get(PlanRow, plan["id"]) is None


def test_time_trial_is_recorded_as_a_race_and_can_raise_vdot(client, fake, db_session):
    h = _signed_in(client, fake)
    plan = client.post("/api/plans", json=_body(), headers=h).json()
    old_vdot = plan["vdot"]

    r = client.post(
        "/api/plans/time-trial",
        json={"distance_m": 5000, "time_s": 25 * 60, "date": "2026-11-20"},
        headers=h,
    )
    assert r.status_code == 200
    body = r.json()
    assert "reasons" in body and "regenerated" in body

    activities = client.get("/api/activities?days=365", headers=h).json()
    assert any(a["is_race"] and a["source"] == "manual" for a in activities)
    if body["regenerated"]:
        new_plan = client.get("/api/plans/active", headers=h).json()
        assert new_plan["vdot"] != old_vdot


def test_mark_workout_completed_manually(client, fake):
    h = _signed_in(client, fake)
    plan = client.post("/api/plans", json=_body(), headers=h).json()
    workout_id = plan["weeks"][0]["workouts"][0]["id"]

    r = client.patch(f"/api/workouts/{workout_id}", json={"status": "completed"}, headers=h)
    assert r.status_code == 200
    assert r.json()["status"] == "completed"

    refreshed = client.get("/api/plans/active", headers=h).json()
    workout = next(
        w for wk in refreshed["weeks"] for w in wk["workouts"] if w["id"] == workout_id
    )
    assert workout["status"] == "completed"


def test_mark_workout_for_another_user_is_404(client, fake, db_session):
    h1 = _signed_in(client, fake)
    plan = client.post("/api/plans", json=_body(), headers=h1).json()
    workout_id = plan["weeks"][0]["workouts"][0]["id"]

    other = User(strava_athlete_id=99)
    db_session.add(other)
    db_session.commit()
    token = create_token("session", SESSION_TTL_S, sub=str(other.id))
    h2 = {"Authorization": f"Bearer {token}"}

    r = client.patch(f"/api/workouts/{workout_id}", json={"status": "completed"}, headers=h2)
    assert r.status_code == 404


def test_regenerate_without_an_active_plan_is_404(client, fake):
    h = _signed_in(client, fake)
    assert client.post("/api/plans/regenerate", headers=h).status_code == 404


def test_regenerate_rebuilds_future_weeks_on_demand(client, fake, db_session):
    h = _signed_in(client, fake)
    plan = client.post("/api/plans", json=_body(race_date="2027-09-01"), headers=h).json()
    assert len(plan["weeks"]) > 1  # sanity: there's at least one future week to rebuild

    r = client.post("/api/plans/regenerate", headers=h)
    assert r.status_code == 200
    body = r.json()
    assert body["regenerated"] is True
    assert any("latest planning logic" in reason for reason in body["reasons"])
    assert db_session.get(PlanRow, plan["id"]) is not None  # the plan itself is untouched
