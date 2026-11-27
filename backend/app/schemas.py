import datetime as dt

from pydantic import BaseModel, Field

from app.engine.models import GoalDistance, Units


class ActivityIn(BaseModel):
    date: dt.date
    distance_m: float = Field(gt=0)
    moving_time_s: float = Field(gt=0)
    is_race: bool = False


class RaceResultIn(BaseModel):
    distance_m: float = Field(gt=0)
    time_s: float = Field(gt=0)


class PlanPreviewRequest(BaseModel):
    goal: GoalDistance
    race_date: dt.date
    days_per_week: int = Field(4, ge=3, le=6)
    long_run_day: int = Field(6, ge=0, le=6, description="0=Monday ... 6=Sunday")
    goal_time_s: float | None = Field(None, gt=0)
    units: Units = Units.KM
    today: dt.date | None = None
    recent_race: RaceResultIn | None = None
    activities: list[ActivityIn] = []


class PlanCreateRequest(BaseModel):
    goal: GoalDistance
    race_date: dt.date
    days_per_week: int = Field(4, ge=3, le=6)
    long_run_day: int = Field(6, ge=0, le=6, description="0=Monday ... 6=Sunday")
    goal_time_s: float | None = Field(None, gt=0)
    recent_race: RaceResultIn | None = None
