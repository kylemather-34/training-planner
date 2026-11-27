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
    body = {"goal": "10k", "race_date": "2027-03-01", "days_per_week": 4, "long_run_day": 6}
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
