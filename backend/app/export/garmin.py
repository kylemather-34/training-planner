"""Builds a Garmin Connect "typed workout" from the same structured steps used for
.fit/.tcx export, for pushing directly into a user's account (app/garmin_sync.py) so it
syncs to their watch without a file transfer.

Mirrors fit.py's step mapping: StepType/ConditionType/TargetType ids below match the
constants in garminconnect.workout (and, not coincidentally, FIT's own vocabulary - this
is Garmin's shared step model across their file format and their web API). A repeat
group's own stepOrder is followed immediately by its body steps' stepOrder values, per
garminconnect.workout's own convention (see create_strength_set for the equivalent
pattern); the caller advances its running counter by 1 + len(body) afterward.
"""

from garminconnect.workout import (
    ExecutableStep,
    RepeatGroup,
    RunningWorkout,
    WorkoutSegment,
    create_repeat_group,
)

_STEP_TYPE = {
    "warmup": (1, "warmup"),
    "run": (3, "interval"),
    "recovery": (4, "recovery"),
    "cooldown": (2, "cooldown"),
}
_PACE_ZONE_TARGET = {
    "workoutTargetTypeId": 6,
    "workoutTargetTypeKey": "pace.zone",
    "displayOrder": 1,
}


def _speed_range(step: dict) -> tuple[float, float]:
    """pace_fast/pace_slow (sec/km) -> (speed_low, speed_high) in m/s."""
    return 1000.0 / step["pace_slow"], 1000.0 / step["pace_fast"]


def _leaf_step(step: dict, order: int) -> ExecutableStep:
    type_id, type_key = _STEP_TYPE[step["kind"]]
    if step.get("distance_m") is not None:
        end_condition = {
            "conditionTypeId": 3,
            "conditionTypeKey": "distance",
            "displayOrder": 3,
            "displayable": True,
        }
        end_value = step["distance_m"]
    else:
        end_condition = {
            "conditionTypeId": 2,
            "conditionTypeKey": "time",
            "displayOrder": 2,
            "displayable": True,
        }
        end_value = step["duration_s"]
    low, high = _speed_range(step)
    return ExecutableStep(
        stepOrder=order,
        stepType={"stepTypeId": type_id, "stepTypeKey": type_key, "displayOrder": 1},
        endCondition=end_condition,
        endConditionValue=end_value,
        targetType=_PACE_ZONE_TARGET,
        targetValueOne=low,
        targetValueTwo=high,
        description=step.get("label") or None,
    )


def _workout_steps(steps: list[dict]) -> list[ExecutableStep | RepeatGroup]:
    order = 1
    out: list[ExecutableStep | RepeatGroup] = []
    for step in steps:
        if step.get("kind") == "repeat":
            body = [_leaf_step(inner, order + 1 + i) for i, inner in enumerate(step["steps"])]
            out.append(create_repeat_group(step["count"], body, order))
            order += 1 + len(body)
        else:
            out.append(_leaf_step(step, order))
            order += 1
    return out


def build_garmin_workout(title: str, steps: list[dict], total_duration_s: float) -> RunningWorkout:
    segment = WorkoutSegment(
        segmentOrder=1,
        sportType={"sportTypeId": 1, "sportTypeKey": "running"},
        workoutSteps=_workout_steps(steps),
    )
    return RunningWorkout(
        workoutName=title[:50],
        estimatedDurationInSecs=round(total_duration_s),
        workoutSegments=[segment],
    )
