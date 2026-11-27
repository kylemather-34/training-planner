import datetime as dt

from fastapi.encoders import jsonable_encoder
from sqlalchemy import select

from app.adaptive import run_adaptive_update
from app.db_models import GarminCredential, PlannedWorkout, User
from app.db_models import Plan as PlanRow
from app.engine import PlanRequest, generate_plan
from app.engine.models import GoalDistance
from app.garmin_sync import push_workouts
from app.plans import build_workout_rows
from tests.conftest import FakeGarminAccount, auth_header, sign_in

FIXED_TODAY = dt.date(2027, 1, 4)  # a Monday


def _plan_body(**overrides):
    body = {"goal": "10k", "race_date": "2027-06-01", "days_per_week": 4, "long_run_day": 6}
    body.update(overrides)
    return body


def _connect(client, fake_garmin, email="kyle@example.com", password="hunter2", require_mfa=False):
    fake_garmin.accounts[email] = FakeGarminAccount(email, password, require_mfa=require_mfa)
    h = auth_header(sign_in(client))
    r = client.post("/api/garmin/connect", json={"email": email, "password": password}, headers=h)
    return h, r


def test_connect_without_mfa_succeeds(client, fake, fake_garmin):
    h, r = _connect(client, fake_garmin)
    assert r.status_code == 200
    assert r.json() == {"status": "connected", "state_token": None}
    assert client.get("/api/me", headers=h).json()["garmin_connected"] is True


def test_connect_with_wrong_password_is_400(client, fake, fake_garmin):
    fake_garmin.accounts["kyle@example.com"] = FakeGarminAccount("kyle@example.com", "correct")
    h = auth_header(sign_in(client))
    r = client.post(
        "/api/garmin/connect",
        json={"email": "kyle@example.com", "password": "wrong"},
        headers=h,
    )
    # not 401: that's reserved for "your RunPlanner session expired", which would wrongly
    # sign the user out of RunPlanner itself over a rejected Garmin password
    assert r.status_code == 400


def test_connect_with_mfa_requires_a_second_step(client, fake, fake_garmin):
    h, r = _connect(client, fake_garmin, require_mfa=True)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "mfa_required"
    assert body["state_token"]
    assert client.get("/api/me", headers=h).json()["garmin_connected"] is False

    bad = client.post(
        "/api/garmin/connect/mfa",
        json={"state_token": body["state_token"], "mfa_code": "000000"},
        headers=h,
    )
    assert bad.status_code == 400

    good = client.post(
        "/api/garmin/connect/mfa",
        json={"state_token": body["state_token"], "mfa_code": "123456"},
        headers=h,
    )
    assert good.status_code == 200
    assert good.json()["status"] == "connected"
    assert client.get("/api/me", headers=h).json()["garmin_connected"] is True


def test_disconnect_removes_the_credential(client, fake, fake_garmin, db_session):
    h, _ = _connect(client, fake_garmin)
    user = db_session.scalar(select(User))
    assert db_session.get(GarminCredential, user.id) is not None

    r = client.delete("/api/garmin", headers=h)
    assert r.status_code == 204
    db_session.expire_all()  # a real request would get a fresh session; this fixture shares one
    assert db_session.get(GarminCredential, user.id) is None
    assert client.get("/api/me", headers=h).json()["garmin_connected"] is False


def test_sync_plan_without_an_active_plan_is_404(client, fake, fake_garmin):
    h, _ = _connect(client, fake_garmin)
    assert client.post("/api/garmin/sync-plan", headers=h).status_code == 404


def test_creating_a_plan_auto_pushes_future_workouts_to_garmin(client, fake, fake_garmin):
    h, _ = _connect(client, fake_garmin)
    r = client.post("/api/plans", json=_plan_body(), headers=h)
    assert r.status_code == 200
    body = r.json()

    account = fake_garmin.accounts["kyle@example.com"]
    assert body["garmin_push"]["failed"] == 0
    assert body["garmin_push"]["pushed"] == len(account.workouts)
    assert body["garmin_push"]["pushed"] > 0
    assert len(account.schedules) == body["garmin_push"]["pushed"]


def test_resyncing_updates_in_place_instead_of_duplicating(client, fake, fake_garmin, db_session):
    h, _ = _connect(client, fake_garmin)
    client.post("/api/plans", json=_plan_body(), headers=h)
    account = fake_garmin.accounts["kyle@example.com"]
    workout_count_before = len(account.workouts)
    schedule_count_before = len(account.schedules)

    r = client.post("/api/garmin/sync-plan", headers=h)
    assert r.status_code == 200
    assert r.json()["failed"] == 0
    assert len(account.workouts) == workout_count_before
    assert len(account.schedules) == schedule_count_before

    workouts = list(db_session.scalars(select(PlannedWorkout)))
    assert all(w.garmin_workout_id for w in workouts)
    assert all(w.garmin_schedule_id for w in workouts)


def _build_plan(db_session, user, weeks_out=10):
    req = PlanRequest(
        goal=GoalDistance.TEN_K,
        race_date=FIXED_TODAY + dt.timedelta(weeks=weeks_out),
        today=FIXED_TODAY,
        days_per_week=4,
        long_run_day=6,
    )
    engine_plan = generate_plan(req)
    row = PlanRow(
        user_id=user.id,
        goal=engine_plan.goal.value,
        race_date=engine_plan.race_date,
        start_date=engine_plan.start_date,
        days_per_week=req.days_per_week,
        long_run_day=req.long_run_day,
        goal_time_s=req.goal_time_s,
        recent_race=None,
        vdot=engine_plan.vdot,
        vdot_source=engine_plan.vdot_source,
        paces=jsonable_encoder(engine_plan.paces),
        predicted_race_time_s=engine_plan.predicted_race_time_s,
        warnings=engine_plan.warnings,
        status="active",
    )
    db_session.add(row)
    db_session.flush()
    for workout_row in build_workout_rows(row.id, engine_plan.weeks):
        db_session.add(workout_row)
    db_session.commit()
    db_session.refresh(row)
    return row


def test_regeneration_unschedules_old_garmin_workouts_and_pushes_new_ones(
    client, fake, fake_garmin, db_session
):
    h, _ = _connect(client, fake_garmin)
    user = db_session.scalar(select(User))
    plan = _build_plan(db_session, user, weeks_out=10)
    today = FIXED_TODAY + dt.timedelta(weeks=4)
    pivot = today - dt.timedelta(days=today.weekday()) + dt.timedelta(weeks=1)

    future_before = list(
        db_session.scalars(
            select(PlannedWorkout).where(
                PlannedWorkout.plan_id == plan.id, PlannedWorkout.date >= pivot
            )
        )
    )
    push_workouts(db_session, user, future_before)
    account = fake_garmin.accounts["kyle@example.com"]
    old_schedule_ids = {w.garmin_schedule_id for w in future_before if w.garmin_schedule_id}
    assert old_schedule_ids and old_schedule_ids <= account.schedules.keys()

    result = run_adaptive_update(db_session, user, today=today)
    assert result.regenerated is True

    # the old schedules were removed, and the newly regenerated future workouts got new ones
    assert old_schedule_ids.isdisjoint(account.schedules.keys())
    new_future = list(
        db_session.scalars(
            select(PlannedWorkout).where(
                PlannedWorkout.plan_id == plan.id, PlannedWorkout.date >= pivot
            )
        )
    )
    assert all(w.garmin_schedule_id for w in new_future)
