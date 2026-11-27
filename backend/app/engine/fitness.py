"""Fitness model based on Jack Daniels' VDOT equations.

VDOT is a single number summarising current running fitness. From it we derive
race-time predictions and training pace zones. The constants below are
heuristics you can tune; every one is named so tests can pin behaviour.
"""

import datetime as dt
import math
from dataclasses import dataclass, field

from .models import Activity, PaceZones, RaceResult

LOOKBACK_DAYS = 84  # 12 weeks of history considered for fitness
VOLUME_WINDOW_DAYS = 28
LONG_RUN_WINDOW_DAYS = 56
# Training runs are rarely all-out, so the best one understates fitness.
NON_RACE_UPLIFT = 1.08
MIN_VDOT, MAX_VDOT = 25.0, 85.0
DEFAULT_VDOT = 33.0  # conservative beginner fallback when we have no data
MIN_EFFORT_M = 3000.0


def _vo2_at_velocity(v_m_per_min: float) -> float:
    return -4.60 + 0.182258 * v_m_per_min + 0.000104 * v_m_per_min**2


def _fraction_of_vo2max(t_min: float) -> float:
    return 0.8 + 0.1894393 * math.exp(-0.012778 * t_min) + 0.2989558 * math.exp(-0.1932605 * t_min)


def vdot(distance_m: float, time_s: float) -> float:
    t_min = time_s / 60
    return _vo2_at_velocity(distance_m / t_min) / _fraction_of_vo2max(t_min)


def _velocity_at_vo2(vo2: float) -> float:
    a, b, c = 0.000104, 0.182258, -(4.60 + vo2)
    return (-b + math.sqrt(b * b - 4 * a * c)) / (2 * a)


def pace_at_fraction(vdot_value: float, fraction: float) -> float:
    """Pace (sec/km) when running at `fraction` of VO2max."""
    return 60000 / _velocity_at_vo2(vdot_value * fraction)


def predict_time(vdot_value: float, distance_m: float) -> float:
    """Predicted race time in seconds (bisection on the VDOT equation)."""
    lo, hi = 60.0, 20 * 3600.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if vdot(distance_m, mid) > vdot_value:
            lo = mid  # too fast for this fitness -> needs more time
        else:
            hi = mid
    return (lo + hi) / 2


def pace_zones(vdot_value: float) -> PaceZones:
    return PaceZones(
        easy_fast=pace_at_fraction(vdot_value, 0.72),
        easy_slow=pace_at_fraction(vdot_value, 0.62),
        marathon=predict_time(vdot_value, 42195) / 42.195,
        threshold=pace_at_fraction(vdot_value, 0.88),
        interval=pace_at_fraction(vdot_value, 0.975),
        repetition=pace_at_fraction(vdot_value, 1.04),
    )


@dataclass
class FitnessEstimate:
    vdot: float
    source: str  # "race" | "training" | "default"
    baseline_weekly_km: float
    longest_run_km: float
    warnings: list[str] = field(default_factory=list)


def _clamp_vdot(x: float) -> float:
    return max(MIN_VDOT, min(MAX_VDOT, x))


def estimate_fitness(
    activities: list[Activity], recent_race: RaceResult | None, today: dt.date
) -> FitnessEstimate:
    vol_cut = today - dt.timedelta(days=VOLUME_WINDOW_DAYS)
    long_cut = today - dt.timedelta(days=LONG_RUN_WINDOW_DAYS)
    fit_cut = today - dt.timedelta(days=LOOKBACK_DAYS)

    recent = [a for a in activities if vol_cut < a.date <= today]
    baseline = sum(a.distance_m for a in recent) / 1000 / (VOLUME_WINDOW_DAYS / 7)
    longest = (
        max((a.distance_m for a in activities if long_cut < a.date <= today), default=0.0) / 1000
    )

    warnings: list[str] = []
    if recent_race is not None:
        v, source = _clamp_vdot(vdot(recent_race.distance_m, recent_race.time_s)), "race"
    else:
        best = 0.0
        for a in activities:
            if not (fit_cut < a.date <= today) or a.distance_m < MIN_EFFORT_M:
                continue
            pace = a.moving_time_s / (a.distance_m / 1000)
            if not (150 <= pace <= 720):  # filter GPS glitches / walks
                continue
            score = vdot(a.distance_m, a.moving_time_s) * (1.0 if a.is_race else NON_RACE_UPLIFT)
            best = max(best, score)
        if best > 0:
            v, source = _clamp_vdot(best), "training"
            warnings.append(
                "Fitness was estimated from training runs only. Add a recent race or "
                "time-trial result for more accurate paces."
            )
        else:
            v, source = DEFAULT_VDOT, "default"
            warnings.append(
                "No usable run history found; using conservative default paces. "
                "Add a recent race result or connect Strava."
            )
    return FitnessEstimate(v, source, baseline, longest, warnings)
