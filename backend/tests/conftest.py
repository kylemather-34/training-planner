import json
import time
from urllib.parse import parse_qsl

import httpx
import pytest
from fastapi.testclient import TestClient
from garminconnect import GarminConnectAuthenticationError
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import (
    db_models,  # noqa: F401
    garmin_client,
)
from app.config import settings
from app.db import Base, get_db
from app.main import app
from app.strava import StravaClient, get_strava


class FakeStrava:
    """Stands in for strava.com via httpx.MockTransport and records what it was asked."""

    def __init__(self) -> None:
        self.activities: list[dict] = []
        self.calls: list[tuple[str, dict]] = []
        self.reject_refresh = False

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        form = dict(parse_qsl(request.content.decode())) if request.content else {}
        self.calls.append((path, {**form, **dict(request.url.params)}))
        now = int(time.time())
        if path == "/oauth/token":
            if form["grant_type"] == "authorization_code":
                if form["code"] == "bad":
                    return httpx.Response(400, json={"message": "Bad Request"})
                return httpx.Response(
                    200,
                    json={
                        "access_token": "AT1",
                        "refresh_token": "RT1",
                        "expires_at": now + 3600,
                        "athlete": {"id": 42, "firstname": "Kyle", "lastname": "M"},
                    },
                )
            if self.reject_refresh:
                return httpx.Response(400, json={})
            return httpx.Response(
                200, json={"access_token": "AT2", "refresh_token": "RT2", "expires_at": now + 3600}
            )
        if path == "/api/v3/athlete/activities":
            page, per = int(request.url.params["page"]), int(request.url.params["per_page"])
            return httpx.Response(200, json=self.activities[(page - 1) * per : page * per])
        if path == "/oauth/deauthorize":
            return httpx.Response(200, json={})
        return httpx.Response(404)


class FakeGarminAccount:
    """A simulated Garmin Connect account, keyed by email in FakeGarminClient.accounts."""

    def __init__(self, email: str, password: str, require_mfa: bool = False):
        self.email = email
        self.password = password
        self.require_mfa = require_mfa
        self.mfa_code = "123456"
        self.workouts: dict[str, dict] = {}
        self.schedules: dict[str, tuple[str, str]] = {}
        self._next_workout_id = 1
        self._next_schedule_id = 1


class FakeGarminClient:
    """Stands in for garminconnect.Garmin - no mock transport exists for the real
    library's curl_cffi-based HTTP layer, so we fake at the class level instead."""

    accounts: dict[str, FakeGarminAccount] = {}

    def __init__(self, email=None, password=None, return_on_mfa=False, **kw):
        self.email = email
        self.password = password
        self.account: FakeGarminAccount | None = None
        self.client = self  # mirrors the real Garmin().client.dumps() path

    def login(self, tokenstore: str | None = None):
        if tokenstore:
            account = self.accounts.get(json.loads(tokenstore)["email"])
            if account is None:
                raise GarminConnectAuthenticationError("unknown session")
            self.account = account
            return None, None
        account = self.accounts.get(self.email)
        if account is None or account.password != self.password:
            raise GarminConnectAuthenticationError("bad credentials")
        if account.require_mfa:
            return "needs_mfa", {"email": self.email}
        self.account = account
        return None, None

    def resume_login(self, client_state: dict, mfa_code: str):
        account = self.accounts.get(client_state["email"])
        if account is None or mfa_code != account.mfa_code:
            raise GarminConnectAuthenticationError("bad mfa code")
        self.account = account
        return None, None

    def dumps(self) -> str:
        return json.dumps({"email": self.account.email})

    def upload_workout(self, workout_json: dict) -> dict:
        workout_id = str(self.account._next_workout_id)
        self.account._next_workout_id += 1
        self.account.workouts[workout_id] = workout_json
        return {"workoutId": int(workout_id)}

    def update_workout(self, workout_id, workout_json: dict) -> dict:
        self.account.workouts[str(workout_id)] = workout_json
        return {"workoutId": int(workout_id)}

    def schedule_workout(self, workout_id, date_str: str) -> dict:
        schedule_id = str(self.account._next_schedule_id)
        self.account._next_schedule_id += 1
        self.account.schedules[schedule_id] = (str(workout_id), date_str)
        return {"workoutScheduleId": int(schedule_id)}

    def unschedule_workout(self, scheduled_workout_id) -> None:
        self.account.schedules.pop(str(scheduled_workout_id), None)

    def delete_workout(self, workout_id) -> None:
        self.account.workouts.pop(str(workout_id), None)


@pytest.fixture
def fake_garmin(monkeypatch):
    FakeGarminClient.accounts = {}
    monkeypatch.setattr(garmin_client, "_garmin_class", FakeGarminClient)
    return FakeGarminClient


def run(id_, date, km, minutes, **kw):
    return {
        "id": id_,
        "name": f"Run {id_}",
        "sport_type": "Run",
        "distance": km * 1000,
        "moving_time": minutes * 60,
        "start_date_local": f"{date}T07:00:00Z",
        **kw,
    }


@pytest.fixture
def fake():
    return FakeStrava()


@pytest.fixture
def db_session(monkeypatch):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    # SQLite ignores foreign keys unless told otherwise, unlike Postgres in production -
    # without this, a missing cascade (e.g. a model with no path back to User) looks fine
    # in tests and then fails for real users once deployed.
    event.listen(engine, "connect", lambda conn, _: conn.execute("PRAGMA foreign_keys=ON"))
    Base.metadata.create_all(engine)
    maker = sessionmaker(engine, expire_on_commit=False)
    # Code that opens its own session (e.g. webhook background tasks) can't use the
    # get_db override below, since that only applies to FastAPI's request DI. Point the
    # app's session factory at this same in-memory engine so it sees the same data.
    monkeypatch.setattr("app.db.SessionLocal", maker)
    with maker() as s:
        yield s


@pytest.fixture
def client(fake, db_session, monkeypatch):
    monkeypatch.setattr(settings, "strava_client_id", "123")
    monkeypatch.setattr(settings, "strava_client_secret", "shh")
    monkeypatch.setattr(settings, "secret_key", "test-secret-key-that-is-at-least-32-bytes")
    monkeypatch.setattr(settings, "frontend_url", "http://app.test")
    monkeypatch.setattr(settings, "backend_url", "http://api.test")
    strava = StravaClient(httpx.Client(transport=httpx.MockTransport(fake.handler)))
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_strava] = lambda: strava
    yield TestClient(app, base_url="http://api.test")
    app.dependency_overrides.clear()


def sign_in(client: TestClient, scope: str = "read,activity:read_all", code: str = "good"):
    """Run the whole login flow; returns the callback response."""
    login = client.get("/api/auth/strava/login", follow_redirects=False)
    state = dict(parse_qsl(httpx.URL(login.headers["location"]).query.decode()))["state"]
    return client.get(
        "/api/auth/strava/callback",
        params={"code": code, "state": state, "scope": scope},
        follow_redirects=False,
    )


def auth_header(callback_response) -> dict:
    token = callback_response.headers["location"].split("#token=")[1]
    return {"Authorization": f"Bearer {token}"}
