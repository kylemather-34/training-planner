"""Thin Strava API client. Docs: https://developers.strava.com/docs/"""

from collections.abc import Iterator
from urllib.parse import urlencode

import httpx

from app.config import settings

BASE = "https://www.strava.com"
SCOPES = "read,activity:read_all"
ACTIVITY_SCOPES = {"activity:read", "activity:read_all"}
PER_PAGE = 200
MAX_PAGES = 20


class StravaError(Exception):
    """Strava was unreachable or returned an unexpected error."""


class StravaAuthError(StravaError):
    """The token or authorization code was rejected (e.g. the user revoked access)."""


class StravaRateLimited(StravaError):
    """Strava's rate limit (100 requests / 15 min) was hit."""


def _check(resp: httpx.Response) -> None:
    if resp.status_code == 429:
        raise StravaRateLimited("Strava rate limit reached")
    if resp.status_code in (400, 401, 403):
        raise StravaAuthError(f"Strava rejected the request ({resp.status_code})")
    if resp.status_code >= 400:
        raise StravaError(f"Strava returned {resp.status_code}")


class StravaClient:
    def __init__(self, http: httpx.Client | None = None) -> None:
        self.http = http or httpx.Client(timeout=20)

    def authorize_url(self, redirect_uri: str, state: str) -> str:
        query = urlencode(
            {
                "client_id": settings.strava_client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "approval_prompt": "auto",
                "scope": SCOPES,
                "state": state,
            }
        )
        return f"{BASE}/oauth/authorize?{query}"

    def _token_request(self, data: dict[str, str]) -> dict:
        try:
            resp = self.http.post(
                f"{BASE}/oauth/token",
                data={
                    "client_id": settings.strava_client_id,
                    "client_secret": settings.strava_client_secret,
                    **data,
                },
            )
            _check(resp)
            return resp.json()
        except httpx.HTTPError as e:
            raise StravaError("Could not reach Strava") from e

    def exchange_code(self, code: str) -> dict:
        return self._token_request({"code": code, "grant_type": "authorization_code"})

    def refresh(self, refresh_token: str) -> dict:
        return self._token_request({"refresh_token": refresh_token, "grant_type": "refresh_token"})

    def deauthorize(self, access_token: str) -> None:
        try:
            _check(self.http.post(f"{BASE}/oauth/deauthorize", data={"access_token": access_token}))
        except httpx.HTTPError as e:
            raise StravaError("Could not reach Strava") from e

    def activities(self, access_token: str, after: int) -> Iterator[dict]:
        """Yield the athlete's activities that started after `after` (epoch seconds)."""
        for page in range(1, MAX_PAGES + 1):
            try:
                resp = self.http.get(
                    f"{BASE}/api/v3/athlete/activities",
                    headers={"Authorization": f"Bearer {access_token}"},
                    params={"after": after, "page": page, "per_page": PER_PAGE},
                )
                _check(resp)
            except httpx.HTTPError as e:
                raise StravaError("Could not reach Strava") from e
            items = resp.json()
            yield from items
            if len(items) < PER_PAGE:
                return


_default_client: StravaClient | None = None


def get_strava() -> StravaClient:
    """FastAPI dependency; tests override it with a client on a mock transport."""
    global _default_client
    if _default_client is None:
        _default_client = StravaClient()
    return _default_client
