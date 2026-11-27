from urllib.parse import parse_qsl

import httpx
from sqlalchemy import select

from app.db_models import StravaToken, User
from tests.conftest import auth_header, sign_in


def test_login_redirects_to_strava_and_sets_nonce_cookie(client):
    r = client.get("/api/auth/strava/login", follow_redirects=False)
    assert r.status_code == 302
    url = httpx.URL(r.headers["location"])
    q = dict(parse_qsl(url.query.decode()))
    assert url.host == "www.strava.com" and url.path == "/oauth/authorize"
    assert q["client_id"] == "123"
    assert q["redirect_uri"] == "http://api.test/api/auth/strava/callback"
    assert "activity:read_all" in q["scope"]
    assert "rp_oauth_nonce" in r.headers["set-cookie"]
    assert "httponly" in r.headers["set-cookie"].lower()


def test_login_503_when_strava_not_configured(client, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "strava_client_id", "")
    assert client.get("/api/auth/strava/login", follow_redirects=False).status_code == 503


def test_callback_creates_user_stores_encrypted_tokens_and_returns_session(client, db_session):
    r = sign_in(client)
    assert r.status_code == 302
    assert r.headers["location"].startswith("http://app.test/auth/callback#token=")

    user = db_session.scalar(select(User))
    assert (user.strava_athlete_id, user.first_name) == (42, "Kyle")
    token = db_session.scalar(select(StravaToken))
    assert "AT1" not in token.access_token_enc and "RT1" not in token.refresh_token_enc

    me = client.get("/api/me", headers=auth_header(r))
    assert me.status_code == 200 and me.json()["first_name"] == "Kyle"


def test_signing_in_twice_reuses_the_same_user(client, db_session):
    sign_in(client)
    sign_in(client)
    assert len(db_session.scalars(select(User)).all()) == 1


def test_callback_rejects_state_without_matching_cookie(client):
    login = client.get("/api/auth/strava/login", follow_redirects=False)
    state = dict(parse_qsl(httpx.URL(login.headers["location"]).query.decode()))["state"]
    client.cookies.clear()  # a different browser than the one that started the login
    r = client.get(
        "/api/auth/strava/callback",
        params={"code": "good", "state": state, "scope": "read,activity:read"},
        follow_redirects=False,
    )
    assert r.headers["location"].endswith("/login?error=invalid_state")


def test_callback_rejects_forged_state(client):
    r = client.get(
        "/api/auth/strava/callback",
        params={"code": "good", "state": "nope", "scope": "activity:read"},
        follow_redirects=False,
    )
    assert r.headers["location"].endswith("error=invalid_state")


def test_callback_handles_denied_missing_scope_and_strava_failure(client):
    denied = client.get(
        "/api/auth/strava/callback", params={"error": "access_denied"}, follow_redirects=False
    )
    assert denied.headers["location"].endswith("error=access_denied")
    assert sign_in(client, scope="read").headers["location"].endswith("error=missing_scope")
    assert sign_in(client, code="bad").headers["location"].endswith("error=strava_unavailable")


def test_protected_routes_require_a_valid_session(client):
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Bearer junk"}).status_code == 401
    assert client.post("/api/strava/sync").status_code == 401


def test_state_token_cannot_be_used_as_a_session(client):
    login = client.get("/api/auth/strava/login", follow_redirects=False)
    state = dict(parse_qsl(httpx.URL(login.headers["location"]).query.decode()))["state"]
    assert client.get("/api/me", headers={"Authorization": f"Bearer {state}"}).status_code == 401
