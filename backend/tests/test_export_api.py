import zipfile
from io import BytesIO

from fit_tool.fit_file import FitFile
from fit_tool.profile.messages.workout_step_message import WorkoutStepMessage

from app.db_models import PlannedWorkout, User
from app.routes_auth import SESSION_TTL_S
from app.security import create_token
from tests.conftest import auth_header, sign_in


def _plan_body(**overrides):
    body = {"goal": "10k", "race_date": "2027-03-01", "days_per_week": 4, "long_run_day": 6}
    body.update(overrides)
    return body


def _create_plan(client, fake):
    h = auth_header(sign_in(client))
    return h, client.post("/api/plans", json=_plan_body(), headers=h).json()


def test_export_workout_fit_round_trips(client, fake):
    h, plan = _create_plan(client, fake)
    workout_id = plan["weeks"][0]["workouts"][0]["id"]

    r = client.get(f"/api/workouts/{workout_id}/export.fit", headers=h)
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/vnd.ant.fit"
    assert "attachment" in r.headers["content-disposition"]

    steps = [
        rec.message
        for rec in FitFile.from_bytes(r.content).records
        if isinstance(rec.message, WorkoutStepMessage)
    ]
    assert len(steps) > 0


def test_export_workout_tcx(client, fake):
    h, plan = _create_plan(client, fake)
    workout_id = plan["weeks"][0]["workouts"][0]["id"]

    r = client.get(f"/api/workouts/{workout_id}/export.tcx", headers=h)
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/vnd.garmin.tcx+xml"
    assert b"<Workout " in r.content


def test_export_plan_zip_has_one_file_per_workout(client, fake, db_session):
    h, plan = _create_plan(client, fake)
    expected = db_session.query(PlannedWorkout).filter_by(plan_id=plan["id"]).count()

    r = client.get(f"/api/plans/{plan['id']}/export.zip", headers=h)
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/zip"

    with zipfile.ZipFile(BytesIO(r.content)) as zf:
        assert len(zf.namelist()) == expected
        assert all(name.endswith(".fit") for name in zf.namelist())


def test_export_workout_for_another_user_is_404(client, fake, db_session):
    _, plan = _create_plan(client, fake)
    workout_id = plan["weeks"][0]["workouts"][0]["id"]

    other = User(strava_athlete_id=99)
    db_session.add(other)
    db_session.commit()
    token = create_token("session", SESSION_TTL_S, sub=str(other.id))
    h2 = {"Authorization": f"Bearer {token}"}

    assert client.get(f"/api/workouts/{workout_id}/export.fit", headers=h2).status_code == 404
    assert client.get(f"/api/workouts/{workout_id}/export.tcx", headers=h2).status_code == 404
    assert client.get(f"/api/plans/{plan['id']}/export.zip", headers=h2).status_code == 404
