"""Plain data structures used by the plan engine (no I/O, no framework deps)."""

import datetime as dt
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Literal


class PlanError(ValueError):
    """Raised when a plan cannot be built from the given request."""


class Units(StrEnum):
    KM = "km"
    MILES = "mi"


class GoalDistance(StrEnum):
    FIVE_K = "5k"
    TEN_K = "10k"
    HALF = "half"
    MARATHON = "marathon"


GOAL_METERS: dict[GoalDistance, float] = {
    GoalDistance.FIVE_K: 5000.0,
    GoalDistance.TEN_K: 10000.0,
    GoalDistance.HALF: 21097.5,
    GoalDistance.MARATHON: 42195.0,
}


class Phase(StrEnum):
    BASE = "base"
    BUILD = "build"
    PEAK = "peak"
    TAPER = "taper"


class WorkoutType(StrEnum):
    EASY = "easy"
    LONG = "long"
    TEMPO = "tempo"
    INTERVALS = "intervals"
    RACE = "race"


class StepKind(StrEnum):
    WARMUP = "warmup"
    RUN = "run"
    RECOVERY = "recovery"
    COOLDOWN = "cooldown"


# ---------- inputs ----------


@dataclass
class Activity:
    """A completed run (e.g. imported from Strava)."""

    date: dt.date
    distance_m: float
    moving_time_s: float
    is_race: bool = False


@dataclass
class RaceResult:
    """A recent race / time trial supplied by the user."""

    distance_m: float
    time_s: float


DEFAULT_RUN_DAYS = (0, 2, 4, 6)  # Mon/Wed/Fri/Sun


@dataclass
class PlanRequest:
    goal: GoalDistance
    race_date: dt.date
    today: dt.date
    run_days: tuple[int, ...] = DEFAULT_RUN_DAYS  # Monday=0 ... Sunday=6, 3..6 of them
    goal_time_s: float | None = None
    recent_race: RaceResult | None = None
    long_run_target_m: float | None = None  # user's desired peak long run; None = use the default
    activities: list[Activity] = field(default_factory=list)


# ---------- outputs ----------


@dataclass
class PaceZones:
    """All paces in seconds per km."""

    easy_fast: float
    easy_slow: float
    marathon: float
    threshold: float
    interval: float
    repetition: float


@dataclass
class Step:
    """One segment of a workout. Give distance_m or duration_s (or both)."""

    kind: StepKind
    pace_fast: float  # sec/km, fast end of the target range
    pace_slow: float  # sec/km, slow end of the target range
    distance_m: float | None = None
    duration_s: float | None = None
    label: str = ""


@dataclass
class RepeatBlock:
    count: int
    steps: list[Step]
    kind: Literal["repeat"] = "repeat"


@dataclass
class Workout:
    date: dt.date
    type: WorkoutType
    title: str
    description: str
    steps: list[Step | RepeatBlock]
    distance_m: float
    duration_s: float


@dataclass
class Week:
    index: int  # 1-based
    start_date: dt.date  # Monday
    phase: Phase
    is_down_week: bool
    workouts: list[Workout]
    distance_m: float


@dataclass
class Plan:
    goal: GoalDistance
    race_date: dt.date
    start_date: dt.date
    vdot: float
    vdot_source: str  # "race" | "training" | "default"
    paces: PaceZones
    predicted_race_time_s: float
    goal_time_s: float
    weeks: list[Week]
    warnings: list[str]
