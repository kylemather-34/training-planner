"""Deterministic training plan generator.

generate_plan() is a pure function: same request in, same plan out. The adaptive
step later simply re-runs it with updated activities and a new `today`.
"""

import datetime as dt
from dataclasses import dataclass

from . import workouts as w
from .fitness import estimate_fitness, pace_zones, predict_time
from .models import (
    GOAL_METERS,
    GoalDistance,
    PaceZones,
    Phase,
    Plan,
    PlanError,
    PlanRequest,
    Week,
    Workout,
)
from .periodization import (
    MAX_WEEKS,
    MIN_WEEKS,
    PEAK_TARGET_KM,
    TAPER_WEEKS,
    phase_layout,
    weekly_volumes,
)
from .units import METERS_PER_MILE

QUALITY_COUNT = {3: 1, 4: 1, 5: 2, 6: 2}

LONG_TARGET_DEFAULT_M = {
    GoalDistance.FIVE_K: 14000,
    GoalDistance.TEN_K: 18000,
    GoalDistance.HALF: 24000,
    GoalDistance.MARATHON: 32000,
}
LONG_TARGET_MIN_M = {
    GoalDistance.FIVE_K: 6000,
    GoalDistance.TEN_K: 8000,
    GoalDistance.HALF: 12000,
    GoalDistance.MARATHON: 16000,
}
LONG_TARGET_MAX_M = {
    GoalDistance.FIVE_K: 16000,
    GoalDistance.TEN_K: 22000,
    GoalDistance.HALF: 30000,
    GoalDistance.MARATHON: 38000,
}
FINISH_CAP_M = {GoalDistance.HALF: 6000, GoalDistance.MARATHON: 10000}
FINISH_MIN_LONG_M = {GoalDistance.HALF: 14000, GoalDistance.MARATHON: 16000}
TEMPO_MAX_MIN = {
    GoalDistance.FIVE_K: 25,
    GoalDistance.TEN_K: 30,
    GoalDistance.HALF: 40,
    GoalDistance.MARATHON: 40,
}
# A tempo run shouldn't approach the athlete's own goal race *duration* - a 25-minute
# tempo is a reasonable stimulus for someone racing a 5K in 18 minutes, but is nearly
# the whole race for someone racing it in 26, which is "essentially doing the race"
# as a midweek workout. Scale the cap by goal time, not just goal distance.
TEMPO_RACE_TIME_FRACTION = 0.65
INTERVAL_LADDER = [(6, 400), (5, 600), (6, 800), (5, 1000), (4, 1200), (3, 1600)]
# Keep every easy run at least 2.5mi regardless of goal distance or units - below
# this a run stops being a meaningful aerobic session, whatever share of weekly
# volume is left over after the long run and quality work.
MIN_EASY_M = 2.5 * METERS_PER_MILE
AMBITIOUS_RATIO = 0.93  # goal this much faster than predicted triggers a warning


@dataclass
class _Ctx:
    req: PlanRequest
    zones: PaceZones
    goal_pace: float
    race_m: float
    peak_km: float
    long_target_m: float


def _quality_indices(n_remaining: int, n_quality: int) -> list[int]:
    """Evenly-spaced indices into a sorted list of non-long-run days."""
    if n_quality <= 0 or n_remaining == 0:
        return []
    step = n_remaining / (n_quality + 1)
    return sorted({min(n_remaining - 1, round(step * (i + 1))) for i in range(n_quality)})


def _quality_types(phase: Phase, days: int, goal: GoalDistance, idx: int) -> list[str]:
    if phase in (Phase.BASE, Phase.TAPER):
        return ["tempo"] if days >= 4 else []
    if days >= 5:
        return ["intervals", "tempo"]
    if goal in (GoalDistance.HALF, GoalDistance.MARATHON):
        return ["intervals"] if idx % 3 == 2 else ["tempo"]
    return ["tempo"] if idx % 2 == 0 else ["intervals"]


def _clamp_long_target(goal: GoalDistance, requested_m: float | None) -> float:
    target = requested_m if requested_m else LONG_TARGET_DEFAULT_M[goal]
    return max(LONG_TARGET_MIN_M[goal], min(target, LONG_TARGET_MAX_M[goal]))


def _validate(req: PlanRequest) -> None:
    days = sorted(set(req.run_days))
    if len(days) != len(req.run_days):
        raise PlanError("run_days must not contain duplicates")
    if not 3 <= len(days) <= 6:
        raise PlanError("Pick between 3 and 6 running days")
    if any(not 0 <= d <= 6 for d in days):
        raise PlanError("run_days must be 0 (Monday) to 6 (Sunday)")
    if req.race_date <= req.today:
        raise PlanError("Race date must be in the future")


def _regular_week(
    ctx: _Ctx,
    week_start: dt.date,
    phase: Phase,
    vol_km: float,
    scale: float,
    progress: float,
    idx: int,
) -> list[Workout]:
    req, z, goal = ctx.req, ctx.zones, ctx.req.goal
    slots = sorted(req.run_days)
    days = len(slots)

    def on(slot: int) -> dt.date:
        return week_start + dt.timedelta(days=slot)

    # The long run ramps toward the user's target as this week's volume approaches the
    # plan's peak volume - down weeks and taper (both already reflected in vol_km) ease
    # it back automatically, rather than tying it to a fixed fraction of goal distance.
    long_m = max(5000.0, w.round_to(ctx.long_target_m * min(1.0, vol_km / ctx.peak_km)))
    finish_m = 0.0
    if phase == Phase.PEAK and goal in FINISH_CAP_M and long_m >= FINISH_MIN_LONG_M[goal]:
        finish_m = w.round_to(min(FINISH_CAP_M[goal], 0.35 * long_m))
    out = [w.long_run(on(slots[-1]), long_m, z, ctx.goal_pace, finish_m)]

    qtypes = _quality_types(phase, days, goal, idx)
    remaining = slots[:-1]
    q_indices = _quality_indices(len(remaining), len(qtypes))
    for qt, slot_i in zip(qtypes, q_indices, strict=True):
        day = on(remaining[slot_i])
        if qt == "tempo":
            goal_minutes = ctx.goal_pace * ctx.race_m / 1000 / 60
            hi = min(TEMPO_MAX_MIN[goal], TEMPO_RACE_TIME_FRACTION * goal_minutes)
            lo = min(15.0, hi)
            floor = min(10.0, hi)
            minutes = max(floor, w.round_to((lo + (hi - lo) * progress) * scale, 5))
            out.append(w.tempo_run(day, minutes, z))
        else:
            reps, rep_m = INTERVAL_LADDER[min(int(progress * len(INTERVAL_LADDER)), 5)]
            out.append(w.interval_session(day, max(2, round(reps * scale)), rep_m, z))

    easy_slots = [i for i in range(len(remaining)) if i not in q_indices]
    q_total = sum(x.distance_m for x in out[1:])
    easy_total = max(vol_km * 1000 - long_m - q_total, len(easy_slots) * MIN_EASY_M)
    each = max(MIN_EASY_M, w.round_to(easy_total / len(easy_slots))) if easy_slots else 0.0
    out.extend(w.easy_run(on(remaining[i]), each, z) for i in easy_slots)
    return out


def _race_week(ctx: _Ctx, week_start: dt.date, peak_km: float) -> list[Workout]:
    req, z = ctx.req, ctx.zones
    race_idx = req.race_date.weekday()

    def on(slot: int) -> dt.date:
        return week_start + dt.timedelta(days=slot)

    out: list[Workout] = []
    if len(req.run_days) >= 4 and race_idx - 4 >= 0:
        out.append(w.sharpener(on(race_idx - 4), ctx.goal_pace, z))
    if race_idx - 2 >= 0:
        m = min(7000.0, max(MIN_EASY_M, 120.0 * peak_km))
        out.append(w.easy_run(on(race_idx - 2), w.round_to(m), z))
    if race_idx - 1 >= 0:
        out.append(w.easy_run(on(race_idx - 1), 3000, z, "Shakeout run"))
    out.append(w.race(req.race_date, ctx.race_m, ctx.goal_pace))
    return out


def generate_plan(req: PlanRequest) -> Plan:
    _validate(req)
    goal = req.goal
    fit = estimate_fitness(req.activities, req.recent_race, req.today)
    zones = pace_zones(fit.vdot)
    race_m = GOAL_METERS[goal]
    predicted_s = predict_time(fit.vdot, race_m)
    goal_s = req.goal_time_s or predicted_s
    goal_pace = goal_s / (race_m / 1000)
    warnings = list(fit.warnings)
    if req.goal_time_s and req.goal_time_s < predicted_s * AMBITIOUS_RATIO:
        pct = (1 - req.goal_time_s / predicted_s) * 100
        warnings.append(
            f"Your goal time is about {pct:.0f}% faster than your current fitness suggests. "
            "Training paces use your current fitness; the plan will adapt as you improve."
        )

    # ----- calendar -----
    start = req.today + dt.timedelta(days=(7 - req.today.weekday()) % 7)
    race_monday = req.race_date - dt.timedelta(days=req.race_date.weekday())
    if race_monday < start:
        raise PlanError("Race date is too close to build a plan.")
    n = (race_monday - start).days // 7 + 1
    if n < MIN_WEEKS[goal]:
        raise PlanError(
            f"A {goal.value} plan needs at least {MIN_WEEKS[goal]} weeks; only {n} available."
        )
    if n > MAX_WEEKS:
        start = race_monday - dt.timedelta(weeks=MAX_WEEKS - 1)
        n = MAX_WEEKS
        warnings.append(
            f"Race is far away, so the plan starts {start.isoformat()}. "
            "Keep up easy base mileage until then."
        )

    # ----- phases and volume -----
    phases = phase_layout(n, goal)
    start_km = max(fit.baseline_weekly_km, len(req.run_days) * 4.0)
    vols = weekly_volumes(phases, start_km, max(PEAK_TARGET_KM[goal], start_km), goal)
    first_build = next((i for i, p in enumerate(phases) if p in (Phase.BUILD, Phase.PEAK)), 0)
    last_hard = n - TAPER_WEEKS[goal] - 1
    peak_km = max(v for (v, _), p in zip(vols, phases, strict=True) if p != Phase.TAPER)
    long_target_m = _clamp_long_target(goal, req.long_run_target_m)

    ctx = _Ctx(req, zones, goal_pace, race_m, peak_km, long_target_m)
    weeks: list[Week] = []
    for i, (phase, (vol, down)) in enumerate(zip(phases, vols, strict=True)):
        wk_start = start + dt.timedelta(weeks=i)
        if i == n - 1:
            ws = _race_week(ctx, wk_start, peak_km)
        else:
            span = max(1, last_hard - first_build)
            progress = 0.0 if i < first_build else min(1.0, (i - first_build) / span)
            scale = max(0.5, vol / peak_km) if phase == Phase.TAPER else 1.0
            ws = _regular_week(ctx, wk_start, phase, vol, scale, progress, i)
        ws.sort(key=lambda x: x.date)
        weeks.append(Week(i + 1, wk_start, phase, down, ws, sum(x.distance_m for x in ws)))

    return Plan(
        goal=goal,
        race_date=req.race_date,
        start_date=start,
        vdot=round(fit.vdot, 1),
        vdot_source=fit.source,
        paces=zones,
        predicted_race_time_s=round(predicted_s),
        goal_time_s=round(goal_s),
        weeks=weeks,
        warnings=warnings,
    )
