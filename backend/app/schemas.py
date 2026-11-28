import datetime as dt

from pydantic import BaseModel, Field, field_validator

from app.engine.models import DEFAULT_RUN_DAYS, GoalDistance, Units


class ActivityIn(BaseModel):
    date: dt.date
    distance_m: float = Field(gt=0)
    moving_time_s: float = Field(gt=0)
    is_race: bool = False


class RaceResultIn(BaseModel):
    distance_m: float = Field(gt=0)
    time_s: float = Field(gt=0)


def _validate_run_days(days: list[int]) -> list[int]:
    if len(set(days)) != len(days):
        raise ValueError("run_days must not contain duplicates")
    if any(not 0 <= d <= 6 for d in days):
        raise ValueError("run_days must be 0 (Monday) to 6 (Sunday)")
    return sorted(days)


class PlanPreviewRequest(BaseModel):
    goal: GoalDistance
    race_date: dt.date
    run_days: list[int] = Field(
        default_factory=lambda: list(DEFAULT_RUN_DAYS),
        min_length=3,
        max_length=6,
        description="0=Monday ... 6=Sunday; the latest day becomes the long run",
    )
    goal_time_s: float | None = Field(None, gt=0)
    long_run_target_m: float | None = Field(None, gt=0)
    units: Units = Units.KM
    today: dt.date | None = None
    recent_race: RaceResultIn | None = None
    activities: list[ActivityIn] = []

    _validate_days = field_validator("run_days")(_validate_run_days)


class PlanCreateRequest(BaseModel):
    goal: GoalDistance
    race_date: dt.date
    run_days: list[int] = Field(
        default_factory=lambda: list(DEFAULT_RUN_DAYS),
        min_length=3,
        max_length=6,
        description="0=Monday ... 6=Sunday; the latest day becomes the long run",
    )
    goal_time_s: float | None = Field(None, gt=0)
    long_run_target_m: float | None = Field(None, gt=0)
    recent_race: RaceResultIn | None = None

    _validate_days = field_validator("run_days")(_validate_run_days)


class TimeTrialIn(BaseModel):
    """A time trial or race logged mid-plan; treated as a real race effort for fitness."""

    distance_m: float = Field(gt=0)
    time_s: float = Field(gt=0)
    date: dt.date | None = None  # defaults to today


class WorkoutRescheduleIn(BaseModel):
    date: dt.date
