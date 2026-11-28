import datetime as dt
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.middleware.cors import CORSMiddleware

from app.config import DEFAULT_SECRET, settings
from app.engine import Activity, PlanError, PlanRequest, RaceResult, generate_plan
from app.engine.units import format_duration, format_pace
from app.routes_auth import router as auth_router
from app.routes_calendar import router as calendar_router
from app.routes_export import router as export_router
from app.routes_garmin import router as garmin_router
from app.routes_me import router as me_router
from app.routes_plans import router as plans_router
from app.routes_plans import workout_router
from app.routes_webhook import router as webhook_router
from app.schemas import PlanPreviewRequest


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    if settings.app_env != "dev" and settings.secret_key == DEFAULT_SECRET:
        raise RuntimeError("Set SECRET_KEY before running with APP_ENV != dev")
    # Schema is managed by Alembic: run `alembic upgrade head` before starting the app.
    yield


app = FastAPI(title="RunPlanner API", version="0.2.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(auth_router)
app.include_router(me_router)
app.include_router(plans_router)
app.include_router(workout_router)
app.include_router(export_router)
app.include_router(webhook_router)
app.include_router(calendar_router)
app.include_router(garmin_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/plans/preview")
def preview_plan(body: PlanPreviewRequest) -> dict:
    """Generate a plan without saving it. Handy for testing the engine."""
    req = PlanRequest(
        goal=body.goal,
        race_date=body.race_date,
        today=body.today or dt.date.today(),
        run_days=tuple(body.run_days),
        goal_time_s=body.goal_time_s,
        long_run_target_m=body.long_run_target_m,
        recent_race=RaceResult(**body.recent_race.model_dump()) if body.recent_race else None,
        activities=[Activity(**a.model_dump()) for a in body.activities],
    )
    try:
        plan = generate_plan(req)
    except PlanError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e

    z, u = plan.paces, body.units
    display = {
        "units": u.value,
        "paces": {
            "easy": f"{format_pace(z.easy_fast, u)} to {format_pace(z.easy_slow, u)}",
            "marathon": format_pace(z.marathon, u),
            "threshold": format_pace(z.threshold, u),
            "interval": format_pace(z.interval, u),
            "repetition": format_pace(z.repetition, u),
        },
        "predicted_race_time": format_duration(plan.predicted_race_time_s),
        "goal_time": format_duration(plan.goal_time_s),
    }
    return {"plan": jsonable_encoder(plan), "display": display}
