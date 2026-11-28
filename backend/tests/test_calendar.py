from tests.conftest import auth_header, run, sign_in


def _plan_body(**overrides):
    body = {"goal": "10k", "race_date": "2027-03-01", "run_days": [0, 2, 4, 6]}
    body.update(overrides)
    return body


def test_issuing_a_calendar_token_returns_a_feed_url(client, fake):
    h = auth_header(sign_in(client))
    r = client.post("/api/me/calendar-token", headers=h)
    assert r.status_code == 200
    feed_url = r.json()["feed_url"]
    assert "/api/calendar/" in feed_url and feed_url.endswith(".ics")


def test_calendar_feed_returns_ics_with_workout_events(client, fake):
    h = auth_header(sign_in(client))
    client.post("/api/plans", json=_plan_body(), headers=h)
    token = client.post("/api/me/calendar-token", headers=h).json()["feed_url"].split("/")[-1][
        : -len(".ics")
    ]

    r = client.get(f"/api/calendar/{token}.ics")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/calendar")
    body = r.text
    assert body.startswith("BEGIN:VCALENDAR")
    assert "BEGIN:VEVENT" in body
    assert "SUMMARY:" in body


def test_calendar_feed_with_unknown_token_is_404(client):
    assert client.get("/api/calendar/not-a-real-token.ics").status_code == 404


def test_rotating_the_token_invalidates_the_old_one(client, fake):
    h = auth_header(sign_in(client))
    first = client.post("/api/me/calendar-token", headers=h).json()["feed_url"]
    first_token = first.split("/")[-1][: -len(".ics")]
    second = client.post("/api/me/calendar-token", headers=h).json()["feed_url"]
    assert first != second

    assert client.get(f"/api/calendar/{first_token}.ics").status_code == 404


def test_get_calendar_token_returns_none_before_one_is_issued(client, fake):
    h = auth_header(sign_in(client))
    r = client.get("/api/me/calendar-token", headers=h)
    assert r.status_code == 200
    assert r.json() is None


def test_fitness_snapshot_reflects_synced_history(client, fake):
    h = auth_header(sign_in(client))
    fake.activities = [run(i, f"2026-11-{i:02d}", 10, 50) for i in range(1, 5)]
    client.post("/api/strava/sync", headers=h)

    r = client.get("/api/me/fitness", headers=h)
    assert r.status_code == 200
    body = r.json()
    assert body["baseline_weekly_km"] > 0
    assert body["vdot"] > 0
    assert body["vdot_source"] in ("training", "default", "race")
