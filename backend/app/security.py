"""Token encryption (Strava tokens at rest) and signed JWTs (sessions, OAuth state)."""

import base64
import hashlib
import time

import jwt
from cryptography.fernet import Fernet

from app.config import settings

ALGORITHM = "HS256"


def _fernet() -> Fernet:
    # Derived from SECRET_KEY. Rotating SECRET_KEY invalidates stored Strava tokens,
    # so users would simply sign in with Strava again.
    key = base64.urlsafe_b64encode(hashlib.sha256(settings.secret_key.encode()).digest())
    return Fernet(key)


def encrypt(plain: str) -> str:
    return _fernet().encrypt(plain.encode()).decode()


def decrypt(token: str) -> str:
    return _fernet().decrypt(token.encode()).decode()


def create_token(purpose: str, ttl_s: int, **claims: str) -> str:
    payload = {**claims, "purpose": purpose, "exp": int(time.time()) + ttl_s}
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def decode_token(token: str, purpose: str) -> dict:
    """Raises jwt.InvalidTokenError if invalid, expired, or issued for another purpose."""
    payload = jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
    if payload.get("purpose") != purpose:
        raise jwt.InvalidTokenError("wrong token purpose")
    return payload
