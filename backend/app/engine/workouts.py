"""Builders for individual workouts. Titles/descriptions are unit-agnostic;
the UI renders the structured steps in the user's preferred units."""

import datetime as dt

from .models import (
    PaceZones,
    RepeatBlock,
    Step,
    StepKind,
    Workout,
    WorkoutType,
)


def round_to(x: float, step: float = 500.0) -> float:
    return round(x / step) * step


def _band(pace: float, tol: float = 0.03) -> tuple[float, float]:
    return pace * (1 - tol), pace * (1 + tol)


def _mid(s: Step) -> float:
    return (s.pace_fast + s.pace_slow) / 2


def step_metrics(s: Step) -> tuple[float, float]:
    """(distance_m, duration_s) for a step, deriving whichever is missing from pace."""
    if s.distance_m is not None:
        dist = s.distance_m
        dur = s.duration_s if s.duration_s is not None else dist / 1000 * _mid(s)
    else:
        assert s.duration_s is not None, "step needs distance or duration"
        dur = s.duration_s
        dist = dur / _mid(s) * 1000
    return dist, dur


def _totals(steps: list[Step | RepeatBlock]) -> tuple[float, float]:
    d = t = 0.0
    for s in steps:
        if isinstance(s, RepeatBlock):
            sd, st = _totals(list(s.steps))
            d += sd * s.count
            t += st * s.count
        else:
            sd, st = step_metrics(s)
            d += sd
            t += st
    return d, t


def _finalize(
    day: dt.date, wtype: WorkoutType, title: str, desc: str, steps: list[Step | RepeatBlock]
) -> Workout:
    dist, dur = _totals(steps)
    return Workout(day, wtype, title, desc, steps, round(dist), round(dur))


def _easy_step(kind: StepKind, z: PaceZones, distance_m: float, label: str = "") -> Step:
    return Step(kind, z.easy_fast, z.easy_slow, distance_m=distance_m, label=label)


def easy_run(day: dt.date, distance_m: float, z: PaceZones, title: str = "Easy run") -> Workout:
    return _finalize(
        day,
        WorkoutType.EASY,
        title,
        "Conversational pace. You should be able to speak in full sentences.",
        [_easy_step(StepKind.RUN, z, distance_m)],
    )


def long_run(
    day: dt.date, distance_m: float, z: PaceZones, goal_pace: float, finish_m: float = 0.0
) -> Workout:
    if finish_m > 0:
        f, s = _band(goal_pace, 0.02)
        steps: list[Step | RepeatBlock] = [
            _easy_step(StepKind.RUN, z, distance_m - finish_m),
            Step(StepKind.RUN, f, s, distance_m=finish_m, label="Goal race pace"),
        ]
        desc = "Easy running, finishing at goal race pace to rehearse race day."
    else:
        steps = [_easy_step(StepKind.RUN, z, distance_m)]
        desc = "Your longest run of the week at a relaxed, steady effort."
    return _finalize(day, WorkoutType.LONG, "Long run", desc, steps)


def tempo_run(day: dt.date, minutes: float, z: PaceZones) -> Workout:
    f, s = _band(z.threshold, 0.015)
    steps: list[Step | RepeatBlock] = [
        _easy_step(StepKind.WARMUP, z, 2000, "Warm up"),
        Step(StepKind.RUN, f, s, duration_s=minutes * 60, label="Tempo"),
        _easy_step(StepKind.COOLDOWN, z, 1500, "Cool down"),
    ]
    return _finalize(
        day,
        WorkoutType.TEMPO,
        "Tempo run",
        "Comfortably hard, sustained effort at threshold pace.",
        steps,
    )


def interval_session(day: dt.date, reps: int, rep_m: float, z: PaceZones) -> Workout:
    pace = z.repetition if rep_m <= 400 else z.interval
    f, s = _band(pace, 0.015)
    rest = 90.0 if rep_m <= 800 else 120.0
    steps: list[Step | RepeatBlock] = [
        _easy_step(StepKind.WARMUP, z, 2000, "Warm up"),
        RepeatBlock(
            reps,
            [
                Step(StepKind.RUN, f, s, distance_m=rep_m, label="Rep"),
                Step(StepKind.RECOVERY, z.easy_fast, z.easy_slow, duration_s=rest, label="Jog"),
            ],
        ),
        _easy_step(StepKind.COOLDOWN, z, 1500, "Cool down"),
    ]
    return _finalize(
        day,
        WorkoutType.INTERVALS,
        "Intervals",
        "Fast repeats with jogged recoveries to build speed and VO2max.",
        steps,
    )


def sharpener(day: dt.date, goal_pace: float, z: PaceZones) -> Workout:
    f, s = _band(goal_pace, 0.015)
    steps: list[Step | RepeatBlock] = [
        _easy_step(StepKind.WARMUP, z, 2000, "Warm up"),
        RepeatBlock(
            3,
            [
                Step(StepKind.RUN, f, s, distance_m=1000, label="Race pace"),
                Step(StepKind.RECOVERY, z.easy_fast, z.easy_slow, duration_s=90, label="Jog"),
            ],
        ),
        _easy_step(StepKind.COOLDOWN, z, 1500, "Cool down"),
    ]
    return _finalize(
        day,
        WorkoutType.TEMPO,
        "Race-pace sharpener",
        "Short reps at goal pace to stay sharp without adding fatigue.",
        steps,
    )


def race(day: dt.date, distance_m: float, goal_pace: float) -> Workout:
    f, s = _band(goal_pace, 0.01)
    return _finalize(
        day,
        WorkoutType.RACE,
        "Race day",
        "Go get it. Start controlled and finish strong.",
        [Step(StepKind.RUN, f, s, distance_m=distance_m, label="Race")],
    )
