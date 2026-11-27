"""Garmin .fit workout export, built from the same step JSON the API renders.

FIT workout files are a flat sequence of WorkoutStepMessage records. A repeat block's
body steps are written once, followed by a control step (duration_type
REPEAT_UNTIL_STEPS_CMPLT) whose `duration_step` points back to the first body step's
message_index and whose `target_repeat_steps` holds the repeat count. `num_valid_steps`
on the WorkoutMessage counts only the "real" steps, not repeat control steps.
"""

import datetime as dt

from fit_tool.fit_file_builder import FitFileBuilder
from fit_tool.profile.messages.file_id_message import FileIdMessage
from fit_tool.profile.messages.workout_message import WorkoutMessage
from fit_tool.profile.messages.workout_step_message import WorkoutStepMessage
from fit_tool.profile.profile_type import (
    FileType,
    Intensity,
    Manufacturer,
    Sport,
    WorkoutStepDuration,
    WorkoutStepTarget,
)

_INTENSITY = {
    "warmup": Intensity.WARMUP,
    "run": Intensity.ACTIVE,
    "recovery": Intensity.RECOVERY,
    "cooldown": Intensity.COOLDOWN,
}


def _speed_range(step: dict) -> tuple[float, float]:
    """pace_fast/pace_slow (sec/km) -> (speed_low, speed_high) in m/s."""
    return 1000.0 / step["pace_slow"], 1000.0 / step["pace_fast"]


def _leaf_step_message(step: dict, index: int) -> WorkoutStepMessage:
    msg = WorkoutStepMessage()
    msg.message_index = index
    if step.get("label"):
        msg.workout_step_name = step["label"]
    msg.intensity = _INTENSITY[step["kind"]]
    if step.get("distance_m") is not None:
        msg.duration_type = WorkoutStepDuration.DISTANCE
        msg.duration_distance = step["distance_m"]
    else:
        msg.duration_type = WorkoutStepDuration.TIME
        msg.duration_time = step["duration_s"]
    low, high = _speed_range(step)
    msg.target_type = WorkoutStepTarget.SPEED
    msg.custom_target_speed_low = low
    msg.custom_target_speed_high = high
    return msg


def _step_messages(steps: list[dict]) -> tuple[list[WorkoutStepMessage], int]:
    """Returns (flat FIT step messages, count of "real" i.e. non-control steps)."""
    messages: list[WorkoutStepMessage] = []
    num_valid = 0
    for step in steps:
        if step.get("kind") == "repeat":
            first_index = len(messages)
            for inner in step["steps"]:
                messages.append(_leaf_step_message(inner, len(messages)))
                num_valid += 1
            control = WorkoutStepMessage()
            control.message_index = len(messages)
            control.duration_type = WorkoutStepDuration.REPEAT_UNTIL_STEPS_CMPLT
            control.duration_step = first_index
            control.target_type = WorkoutStepTarget.OPEN
            control.target_repeat_steps = step["count"]
            messages.append(control)
        else:
            messages.append(_leaf_step_message(step, len(messages)))
            num_valid += 1
    return messages, num_valid


def build_fit(title: str, steps: list[dict], created_at: dt.datetime | None = None) -> bytes:
    """Encodes a workout's structured steps as a Garmin .fit workout file."""
    created_at = created_at or dt.datetime.now(dt.UTC)

    file_id = FileIdMessage()
    file_id.type = FileType.WORKOUT
    file_id.manufacturer = Manufacturer.DEVELOPMENT.value
    file_id.product = 0
    file_id.serial_number = 0x52554E50  # "RUNP"
    file_id.time_created = round(created_at.timestamp() * 1000)

    step_messages, num_valid = _step_messages(steps)

    workout = WorkoutMessage()
    workout.workout_name = title[:50]
    workout.sport = Sport.RUNNING
    workout.num_valid_steps = num_valid

    builder = FitFileBuilder(auto_define=True, min_string_size=50)
    builder.add(file_id)
    builder.add(workout)
    builder.add_all(step_messages)
    return builder.build_bytes()
