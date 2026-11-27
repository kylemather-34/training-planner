"""Matches synced activities to planned workouts (pure: plain dataclasses, no DB).

A workout matches an activity on the same date (or within MAX_DAY_DRIFT days) whose
distance is within a generous ratio of the planned distance - generous because GPS
drift, warmup/cooldown variance, and cut-short runs are all normal. When several
candidates could match, the closest pair (by date, then distance) wins, and each
activity is used for at most one workout.
"""

import datetime as dt
from dataclasses import dataclass

MAX_DAY_DRIFT = 1
MIN_DISTANCE_RATIO = 0.5
MAX_DISTANCE_RATIO = 1.8


@dataclass
class MatchableWorkout:
    id: int
    date: dt.date
    distance_m: float


@dataclass
class MatchableActivity:
    id: int
    date: dt.date
    distance_m: float


def match_workouts(
    workouts: list[MatchableWorkout], activities: list[MatchableActivity]
) -> dict[int, int]:
    """Returns {workout.id: activity.id} for the best pairing found."""
    candidates: list[tuple[float, int, int]] = []
    for w in workouts:
        if w.distance_m <= 0:
            continue
        for a in activities:
            day_diff = abs((a.date - w.date).days)
            if day_diff > MAX_DAY_DRIFT:
                continue
            ratio = a.distance_m / w.distance_m
            if not (MIN_DISTANCE_RATIO <= ratio <= MAX_DISTANCE_RATIO):
                continue
            score = day_diff + abs(1 - ratio)
            candidates.append((score, w.id, a.id))
    candidates.sort(key=lambda c: c[0])

    matched: dict[int, int] = {}
    used_activities: set[int] = set()
    for _, workout_id, activity_id in candidates:
        if workout_id in matched or activity_id in used_activities:
            continue
        matched[workout_id] = activity_id
        used_activities.add(activity_id)
    return matched
