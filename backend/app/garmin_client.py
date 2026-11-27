"""Session handling for the unofficial `garminconnect` library.

Garmin has no OAuth program for third-party apps, unlike Strava - this logs in with the
user's own Garmin username/password (optionally completing an MFA step) and persists only
the resulting session (never the password), encrypted at rest the same way Strava tokens
are (see app/security.py). The library itself emulates Garmin's mobile app traffic.
"""

import json
from dataclasses import dataclass

import jwt
from garminconnect import Garmin, GarminConnectAuthenticationError
from sqlalchemy.orm import Session

from app.db_models import GarminCredential, User
from app.security import create_token, decode_token, decrypt, encrypt

MFA_STATE_TTL_S = 600


class GarminAuthError(Exception):
    """Garmin rejected the credentials/code, or a stored session has expired."""


@dataclass
class MfaRequired:
    state_token: str  # opaque, short-lived, signed - hand back with the mfa code


@dataclass
class Connected:
    pass


_garmin_class: type[Garmin] = Garmin


def get_garmin_class() -> type[Garmin]:
    """Indirection point so tests can substitute a fake with the same interface -
    the real class makes live network calls there's no mock transport for."""
    return _garmin_class


def _save_session(db: Session, user: User, client: Garmin) -> None:
    cred = user.garmin or GarminCredential(user_id=user.id)
    cred.session_enc = encrypt(client.client.dumps())
    user.garmin = cred
    db.add(cred)


def begin_connect(db: Session, user: User, email: str, password: str) -> MfaRequired | Connected:
    garmin_cls = get_garmin_class()
    client = garmin_cls(email=email, password=password, return_on_mfa=True)
    try:
        status, state = client.login()
    except GarminConnectAuthenticationError as e:
        raise GarminAuthError("Garmin rejected that email or password.") from e

    if status == "needs_mfa":
        token = create_token("garmin_mfa_state", MFA_STATE_TTL_S, state=json.dumps(state))
        return MfaRequired(state_token=token)

    _save_session(db, user, client)
    db.commit()
    return Connected()


def complete_mfa(db: Session, user: User, state_token: str, mfa_code: str) -> Connected:
    try:
        payload = decode_token(state_token, "garmin_mfa_state")
        client_state = json.loads(payload["state"])
    except (jwt.InvalidTokenError, KeyError, json.JSONDecodeError) as e:
        raise GarminAuthError("Your Garmin sign-in expired. Please start again.") from e

    garmin_cls = get_garmin_class()
    client = garmin_cls(return_on_mfa=True)
    try:
        client.resume_login(client_state, mfa_code)
    except GarminConnectAuthenticationError as e:
        raise GarminAuthError("That code didn't work. Please try again.") from e

    _save_session(db, user, client)
    db.commit()
    return Connected()


def get_client_for_user(db: Session, user: User) -> Garmin:
    """Returns an authenticated client for `user`, re-saving its session afterward in
    case it rotated/refreshed during login."""
    if user.garmin is None:
        raise GarminAuthError("Garmin is not connected for this user.")

    garmin_cls = get_garmin_class()
    client = garmin_cls()
    try:
        client.login(tokenstore=decrypt(user.garmin.session_enc))
    except GarminConnectAuthenticationError as e:
        raise GarminAuthError("Your Garmin session expired. Please reconnect.") from e

    _save_session(db, user, client)
    db.commit()
    return client


def disconnect(db: Session, user: User) -> None:
    if user.garmin is not None:
        db.delete(user.garmin)
        db.commit()
