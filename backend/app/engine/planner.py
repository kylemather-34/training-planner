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

# Run days relative to a Sunday long run (Mon=0 ... Sun=6). Last slot is the long run.
DAY_TEMPLATES = {3: [1, 3, 6], 4: [0, 2, 4, 6], 5: [0, 1, 3, 4, 6], 6: [0, 1, 3, 4, 5, 6]}
QUALITY_SLOTS = {3: [0], 4: [1], 5: [1, 2], 6: [1, 2]}

LONG_FRAC = {
    GoalDistance.FIVE_K: 0.28,
    GoalDistance.TEN_K: 0.30,
    GoalDistance.HALF: 0.32,
    GoalDistance.MARATHON: 0.35,
}
LONG_CAP_M = {
    GoalDistance.FIVE_K: 14000,
    GoalDistance.TEN_K: 18000,
    GoalDistance.HALF: 24000,
    GoalDistance.MARATHON: 32000,
}
FINISH_CAP_M = {GoalDistance.HALF: 6000, GoalDistance.MARATHON: 10000}
FINISH_MIN_LONG_M = {GoalDistance.HALF: 14000, GoalDistance.MARATHON: 16000}
TEMPO_MAX_MIN = {
    GoalDistance.FIVE_K: 25,
    GoalDistance.TEN_K: 30,
    GoalDistance.HALF: 40,
    GoalDistance.MARATHON: 40,
}
INTERVAL_LADDER = [(6, 400), (5, 600), (6, 800), (5, 1000), (4, 1200), (3, 1600)]
MIN_EASY_M = 3000.0
AMBITIOUS_RATIO = 0.93  # goal this much faster than predicted triggers a warning


@dataclass
class _Ctx:
    req: PlanRequest
    zones: PaceZones
    goal_pace: float
    race_m: float


def _slots(days: int, long_run_day: int) -> list[int]:
    shift = long_run_day - 6
    return [(d + shift) % 7 for d in DAY_TEMPLATES[days]]


def _quality_types(phase: Phase, days: int, goal: GoalDistance, idx: int) -> list[str]:
    if phase in (Phase.BASE, Phase.TAPER):
        return ["tempo"] if days >= 4 else []
    if days >= 5:
        return ["intervals", "tempo"]
    if goal in (GoalDistance.HALF, GoalDistance.MARATHON):
        return ["intervals"] if idx % 3 == 2 else ["tempo"]
    return ["tempo"] if idx % 2 == 0 else ["intervals"]


def _validate(req: PlanRequest) -> None:
    if req.days_per_week not in DAY_TEMPLATES:
        raise PlanError("days_per_week must be between 3 and 6")
    if not 0 <= req.long_run_day <= 6:
        raise PlanError("long_run_day must be 0 (Monday) to 6 (Sunday)")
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
    days = req.days_per_week
    slots = _slots(days, req.long_run_day)

    def on(slot: int) -> dt.date:
        return week_start + dt.timedelta(days=slot)

    frac = LONG_FRAC[goal] + (0.07 if days == 3 else 0.0)
    long_m = max(5000.0, w.round_to(min(LONG_CAP_M[goal], frac * vol_km * 1000)))
    finish_m = 0.0
    if phase == Phase.PEAK and goal in FINISH_CAP_M and long_m >= FINISH_MIN_LONG_M[goal]:
        finish_m = w.round_to(min(FINISH_CAP_M[goal], 0.35 * long_m))
    out = [w.long_run(on(slots[-1]), long_m, z, ctx.goal_pace, finish_m)]

    qtypes = _quality_types(phase, days, goal, idx)
    q_slots = QUALITY_SLOTS[days][: len(qtypes)]
    for qt, slot_i in zip(qtypes, q_slots, strict=True):
        day = on(slots[slot_i])
        if qt == "tempo":
            lo, hi = 15, TEMPO_MAX_MIN[goal]
            minutes = max(10, w.round_to((lo + (hi - lo) * progress) * scale, 5))
            out.append(w.tempo_run(day, minutes, z))
        else:
            reps, rep_m = INTERVAL_LADDER[min(int(progress * len(INTERVAL_LADDER)), 5)]
            out.append(w.interval_session(day, max(2, round(reps * scale)), rep_m, z))

    easy_slots = [i for i in range(days - 1) if i not in q_slots]
    q_total = sum(x.distance_m for x in out[1:])
    easy_total = max(vol_km * 1000 - long_m - q_total, len(easy_slots) * MIN_EASY_M)
    each = max(MIN_EASY_M, w.round_to(easy_total / len(easy_slots)))
    out.extend(w.easy_run(on(slots[i]), each, z) for i in easy_slots)
    return out


def _race_week(ctx: _Ctx, week_start: dt.date, peak_km: float) -> list[Workout]:
    req, z = ctx.req, ctx.zones
    race_idx = req.race_date.weekday()

    def on(slot: int) -> dt.date:
        return week_start + dt.timedelta(days=slot)

    out: list[Workout] = []
    if req.days_per_week >= 4 and race_idx - 4 >= 0:
        out.append(w.sharpener(on(race_idx - 4), ctx.goal_pace, z))
    if race_idx - 2 >= 0:
        km = min(7.0, max(3.0, 0.12 * peak_km))
        out.append(w.easy_run(on(race_idx - 2), w.round_to(km * 1000), z))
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
    start_km = max(fit.baseline_weekly_km, req.days_per_week * 4.0)
    vols = weekly_volumes(phases, start_km, max(PEAK_TARGET_KM[goal], start_km), goal)
    first_build = next((i for i, p in enumerate(phases) if p in (Phase.BUILD, Phase.PEAK)), 0)
    last_hard = n - TAPER_WEEKS[goal] - 1
    peak_km = max(v for (v, _), p in zip(vols, phases, strict=True) if p != Phase.TAPER)

    ctx = _Ctx(req, zones, goal_pace, race_m)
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
