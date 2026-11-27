"""Sign in with Strava (OAuth2 authorization-code flow).

Flow: the PWA sends the browser to GET /login -> Strava -> GET /callback -> back to the
PWA at {FRONTEND_URL}/auth/callback#token=<session JWT>. The token travels in the URL
fragment so it never reaches server logs. A signed `state` plus a matching httpOnly
cookie ties the callback to the browser that started the login (CSRF protection).
"""

import hmac
import secrets

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.db_models import User
from app.security import create_token, decode_token
from app.strava import ACTIVITY_SCOPES, StravaClient, StravaError, get_strava
from app.sync import save_tokens

router = APIRouter(prefix="/api/auth/strava", tags=["auth"])

NONCE_COOKIE = "rp_oauth_nonce"
STATE_TTL_S = 600
SESSION_TTL_S = 30 * 86400


def _redirect_uri() -> str:
    return f"{settings.backend_url}/api/auth/strava/callback"


@router.get("/login")
def login(strava: StravaClient = Depends(get_strava)) -> RedirectResponse:
    if not settings.strava_client_id or not settings.strava_client_secret:
        raise HTTPException(status_code=503, detail="Strava is not configured on the server")
    nonce = secrets.token_urlsafe(16)
    state = create_token("oauth_state", STATE_TTL_S, nonce=nonce)
    resp = RedirectResponse(strava.authorize_url(_redirect_uri(), state), status_code=302)
    resp.set_cookie(
        NONCE_COOKIE,
        nonce,
        max_age=STATE_TTL_S,
        httponly=True,
        samesite="lax",
        secure=settings.backend_url.startswith("https"),
    )
    return resp


@router.get("/callback")
def callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    scope: str | None = None,
    error: str | None = None,
    db: Session = Depends(get_db),
    strava: StravaClient = Depends(get_strava),
) -> RedirectResponse:
    def fail(reason: str) -> RedirectResponse:
        resp = RedirectResponse(f"{settings.frontend_url}/login?error={reason}", status_code=302)
        resp.delete_cookie(NONCE_COOKIE)
        return resp

    if error:
        return fail("access_denied")
    try:
        nonce = decode_token(state or "", "oauth_state")["nonce"]
    except (jwt.InvalidTokenError, KeyError):
        return fail("invalid_state")
    cookie = request.cookies.get(NONCE_COOKIE)
    if not cookie or not hmac.compare_digest(cookie, nonce):
        return fail("invalid_state")
    granted = set((scope or "").split(","))
    if not code or not granted & ACTIVITY_SCOPES:
        return fail("missing_scope")  # user unticked "view your activities"

    try:
        data = strava.exchange_code(code)
    except StravaError:
        return fail("strava_unavailable")

    athlete = data["athlete"]
    user = db.scalar(select(User).where(User.strava_athlete_id == athlete["id"]))
    if user is None:
        user = User(strava_athlete_id=athlete["id"])
        db.add(user)
    user.first_name = athlete.get("firstname") or ""
    user.last_name = athlete.get("lastname") or ""
    db.flush()
    save_tokens(db, user, data, scope=scope)
    db.commit()

    session = create_token("session", SESSION_TTL_S, sub=str(user.id))
    resp = RedirectResponse(
        f"{settings.frontend_url}/auth/callback#token={session}", status_code=302
    )
    resp.delete_cookie(NONCE_COOKIE)
    return resp
