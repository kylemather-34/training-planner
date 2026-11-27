import time
from urllib.parse import parse_qsl

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import db_models  # noqa: F401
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
def db_session():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    maker = sessionmaker(engine, expire_on_commit=False)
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
