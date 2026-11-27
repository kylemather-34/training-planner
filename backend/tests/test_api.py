from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_preview_returns_plan_and_display_in_miles():
    r = client.post(
        "/api/plans/preview",
        json={
            "goal": "half",
            "race_date": "2027-03-28",
            "today": "2026-11-27",
            "units": "mi",
            "recent_race": {"distance_m": 10000, "time_s": 3000},
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["display"]["units"] == "mi"
    assert body["display"]["paces"]["threshold"].endswith("/mi")
    assert body["plan"]["weeks"][-1]["workouts"][-1]["type"] == "race"


def test_preview_validation_error_is_422():
    r = client.post(
        "/api/plans/preview",
        json={"goal": "marathon", "race_date": "2026-12-20", "today": "2026-11-27"},
    )
    assert r.status_code == 422
