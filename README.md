# RunPlanner

A free, open-source running training planner. Sign in with Strava, pick a race distance
and date, and get a personalised week-by-week plan built from your real training
history - paces, long runs, and weekly volume all derived from an estimated VDOT, not a
generic template. The plan keeps adapting as you train: it matches synced runs against
what was planned, eases back after a rough stretch, and raises paces after a strong
effort, all on its own.

It installs like a native app on your phone (PWA, no App Store), pushes workouts
straight to a Garmin watch or exports `.fit`/`.tcx` files for any other device, and
syncs to Apple/Google Calendar via a subscribable feed.

## Features

- **Strava sign-in** (OAuth) with real-time sync via Strava's webhooks - a finished run
  shows up without opening the app - plus a manual "Sync runs now" fallback.
- **Rule-based, deterministic plan engine** (`backend/app/engine`, no LLM): periodized
  base/build/peak/taper phases, a VDOT fitness model for paces, a configurable long-run
  target that ramps toward your goal independent of overall volume, and tempo/interval
  sessions scaled to your actual goal time (not a fixed distance-based template).
- **Choose your own running days** - pick any 3-6 days of the week; the long run lands
  on the latest one.
- **Adaptive re-planning**: after each sync, completed/missed workouts are matched
  automatically, and future weeks regenerate (with the reasons shown to you) when
  completion drops or fitness shifts - from a Strava race, a manually logged time trial,
  or just consistent training.
- **Installable PWA** with an iOS "Add to Home Screen" prompt (Safari has no native
  install banner, so the app has to ask).
- **Watch export**: `.fit`/`.tcx` download per workout or the whole plan as a zip, or
  connect Garmin to push upcoming workouts automatically (unofficial integration - see
  `app/garmin_client.py` for why there's no official alternative).
- **Calendar sync**: a per-user `.ics` feed, subscribable from Apple Calendar, Google
  Calendar, or anything else that supports "subscribe by URL".
- Manual controls when you need them: mark a workout done by hand, log a time trial
  mid-plan, or cancel a plan outright.

## Stack

- **Backend**: Python, FastAPI, SQLAlchemy 2.0 (sync) + Alembic migrations, Postgres
  (Neon/Supabase in production, Postgres in Docker for local dev), Pydantic.
- **Frontend**: React + TypeScript + Vite, `vite-plugin-pwa` for the installable PWA.
- **Integrations**: Strava OAuth + webhooks for sync; `fit-tool` for `.fit` generation
  and hand-written iCalendar/TCX for the rest; `garminconnect` (unofficial) for Garmin
  push; Fernet (via `cryptography`) for encrypting stored tokens/credentials at rest.
- **Deploy**: Render (API, Docker), Vercel or Cloudflare Pages (PWA), Neon or Supabase
  (Postgres) - see "Deploy to production" below. No LLM calls anywhere in the app.

## Run the backend locally

1. **Register a Strava API app** at <https://www.strava.com/settings/api>
   - Website: `http://localhost:5173`
   - Authorization Callback Domain: `localhost`
2. `cp .env.example .env`, then fill in `STRAVA_CLIENT_SECRET` and `SECRET_KEY`
   (the file shows how to generate one).
3. Start it, either way:
   ```bash
   # a) Docker (API + Postgres; runs migrations automatically)
   docker compose up --build

   # b) Without Docker (needs a Postgres reachable at DATABASE_URL)
   cd backend && python3 -m venv .venv && source .venv/bin/activate
   pip install -e ".[dev]"
   alembic upgrade head
   uvicorn app.main:app --reload
   ```
4. Open <http://localhost:8000/docs> for the interactive API docs.

## Run the frontend locally

```bash
cd frontend
cp .env.example .env.local   # defaults to VITE_API_URL=http://localhost:8000
npm install
npm run dev
```
Open <http://localhost:5173>, then "Sign in with Strava" to start the login flow (the backend
must be running too). Installable as a PWA from the browser's "Install" / "Add to Home Screen"
prompt.

## Tests

```bash
cd backend && pytest -q && ruff check .
cd frontend && npm run typecheck && npm run lint && npm run test:run && npm run build
```
Strava is faked in the backend tests, so no credentials are needed.

## Deploy to production

Everything below runs on free tiers: Render for the API, Neon or Supabase for Postgres, and
Vercel or Cloudflare Pages for the PWA. Free-tier cold starts (the API container spinning back
up after idling) are expected and the PWA shows a reassuring message if a request is slow.

### 1. Database: Neon or Supabase

Create a free Postgres project on [Neon](https://neon.tech) or [Supabase](https://supabase.com)
and copy its connection string. Either works as-is: `app/config.py` rewrites a plain
`postgres://`/`postgresql://` URL to the `postgresql+psycopg://` driver SQLAlchemy needs.

### 2. Point the Strava app at production

Strava allows only **one Authorization Callback Domain per app, and one app per account**
(the dashboard at <https://www.strava.com/settings/api> edits a single app - there's no
"create another app" option; a genuinely separate app needs a second Strava account). We
reuse the same app for dev and prod rather than creating a second account, which means:

- Switch **Authorization Callback Domain** from `localhost` to your deployed **backend**
  domain only, no scheme/path (e.g. `runplanner-api.onrender.com`), when you want to test
  prod - and back to `localhost` when you want to run locally again. They can't both work
  at once with a single app.
- `STRAVA_CLIENT_ID`/`STRAVA_CLIENT_SECRET` stay exactly the same values as local dev.

### 3. API on Render

A `render.yaml` Blueprint at the repo root defines the service. In the Render dashboard:
"New +" → "Blueprint" → point it at this repo. Render builds `backend/Dockerfile` (migrations
run via `alembic upgrade head` in the container's start command - see the Dockerfile - rather
than a separate release phase, which the free plan doesn't offer; this is safe because the free
plan only ever runs a single instance, so there's no risk of two containers racing to migrate
at once).

Fill in these env vars in the Render dashboard (`render.yaml` leaves them blank on purpose -
secrets don't belong in a committed file):

| Var | Value |
|---|---|
| `APP_ENV` | `prod` (refuses to boot with the default dev `SECRET_KEY`) |
| `SECRET_KEY` | auto-generated by the Blueprint; rotate it from the dashboard if needed |
| `DATABASE_URL` | the Neon/Supabase connection string from step 1 |
| `BACKEND_URL` | this service's own Render URL, e.g. `https://runplanner-api.onrender.com` |
| `FRONTEND_URL` | your deployed PWA URL, e.g. `https://runplanner.vercel.app` |
| `CORS_ORIGINS` | `["https://runplanner.vercel.app"]` (JSON list, same origin as `FRONTEND_URL`) |
| `STRAVA_CLIENT_ID` / `STRAVA_CLIENT_SECRET` | same values as local dev (see step 2) |
| `STRAVA_WEBHOOK_VERIFY_TOKEN` | auto-generated by the Blueprint; needed for step 3b below |

Check Render's current plan names before deploying - `render.yaml` specifies `plan: free`,
but free-tier naming has changed before and may again.

### 3b. Real-time sync (Strava webhooks)

Once the API is live at a public HTTPS URL, subscribe it to Strava's push events so a
finished run shows up without the user opening the app - Strava calls `POST
/api/strava/webhook` the moment an activity is created, which triggers the same matching/
adaptation logic as a manual sync. This is a **one-time, app-level** setup step (one
subscription per Strava API app, not per user), done with `curl`, not through the UI:

```bash
# Create the subscription (Strava immediately GETs the callback URL to verify it,
# which only succeeds once the API is deployed and STRAVA_WEBHOOK_VERIFY_TOKEN is set)
curl -X POST https://www.strava.com/api/v3/push_subscriptions \
  -F client_id=<production STRAVA_CLIENT_ID> \
  -F client_secret=<production STRAVA_CLIENT_SECRET> \
  -F callback_url=https://runplanner-api.onrender.com/api/strava/webhook \
  -F verify_token=<the STRAVA_WEBHOOK_VERIFY_TOKEN Render generated>

# Check it later
curl -G https://www.strava.com/api/v3/push_subscriptions \
  -d client_id=<...> -d client_secret=<...>

# Remove it (e.g. before changing the callback domain)
curl -X DELETE https://www.strava.com/api/v3/push_subscriptions/<subscription id> \
  -d client_id=<...> -d client_secret=<...>
```

Strava does **not** sign the events it sends to the callback URL - only this one-time
subscribe handshake is authenticated. `routes_webhook.py` treats every event body as
untrusted and only ever uses it to look up a user and re-pull *that user's own* data with
tokens we already hold for them; see the module docstring for more detail. Without this
step, sync still works exactly as it does today - manually, via the "Sync runs now" button.

### 4. PWA on Vercel or Cloudflare Pages

The frontend is a static Vite build (`frontend/dist`), so either host works with no server:

- **Vercel**: import the repo, set the project's root directory to `frontend`. Vercel
  auto-detects the Vite preset (build command `npm run build`, output `dist`).
  `frontend/vercel.json` adds the SPA rewrite so client-side routes like `/workouts/42` don't
  404 on a hard refresh.
- **Cloudflare Pages**: same build command/output, root directory `frontend`.
  `frontend/public/_redirects` (copied into `dist/` by Vite) provides the same SPA fallback.

Either way, set one build-time env var in that project's dashboard:

| Var | Value |
|---|---|
| `VITE_API_URL` | the Render API URL from step 3, e.g. `https://runplanner-api.onrender.com` |

Vite inlines `VITE_API_URL` at build time, so changing it requires a redeploy, not just a
restart.

### 5. Invite friends

- **Request more athlete capacity first.** A new Strava API app is capped at a single
  connected athlete until you request more via the form linked from the app's settings page
  at <https://www.strava.com/settings/api> - do this before sharing the link with anyone.
- **Re-check Strava's API Agreement and Brand Guidelines** before going further than friends
  and family - they cover things like data display and retention, and they do change. This
  app already follows the pattern they expect (`DELETE /api/me` revokes the Strava connection
  and erases that user's data), but verify the current terms yourself at
  <https://www.strava.com/legal/api>.

## Notes
- Strava limits a new API app to a single connected athlete until you request more capacity
  (via the form linked from your app's settings page) - this applies separately to the dev
  and production apps, so request it for whichever one you're about to share.
- Strava tokens are encrypted at rest with a key derived from `SECRET_KEY`. Changing
  `SECRET_KEY` signs everyone out and requires re-connecting Strava.
- `DELETE /api/me` revokes access at Strava and erases all of a user's data.
- Garmin has no public OAuth program for third-party apps, so Garmin push uses
  `garminconnect`, an unofficial library that logs in with the user's actual Garmin
  username/password and emulates their mobile app's traffic. Only the resulting session
  is stored (encrypted, like Strava tokens) - never the password - but it's still a
  materially different trust model than Strava's OAuth, worth knowing before connecting
  an account or extending this further.
