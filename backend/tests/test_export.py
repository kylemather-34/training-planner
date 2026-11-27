import datetime as dt
import xml.etree.ElementTree as ET
import zipfile
from io import BytesIO

import pytest
from fit_tool.fit_file import FitFile
from fit_tool.profile.messages.workout_message import WorkoutMessage
from fit_tool.profile.messages.workout_step_message import WorkoutStepMessage
from fit_tool.validation import ConformanceLevel, validate_fit_file

from app.export import build_fit, build_plan_zip, build_tcx, workout_filename

WARMUP = {
    "kind": "warmup",
    "pace_fast": 330,
    "pace_slow": 350,
    "distance_m": 2000,
    "duration_s": None,
    "label": "Warm up",
}
REP = {
    "kind": "run",
    "pace_fast": 210,
    "pace_slow": 220,
    "distance_m": 400,
    "duration_s": None,
    "label": "Rep",
}
JOG = {
    "kind": "recovery",
    "pace_fast": 330,
    "pace_slow": 350,
    "distance_m": None,
    "duration_s": 90,
    "label": "Jog",
}
COOLDOWN = {
    "kind": "cooldown",
    "pace_fast": 330,
    "pace_slow": 350,
    "distance_m": 1500,
    "duration_s": None,
    "label": "Cool down",
}
INTERVALS = [WARMUP, {"kind": "repeat", "count": 6, "steps": [REP, JOG]}, COOLDOWN]


@pytest.fixture
def tcx_ns():
    return {
        "t": "http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2",
        "xsi": "http://www.w3.org/2001/XMLSchema-instance",
    }


def _fit_step_messages(data: bytes) -> list[WorkoutStepMessage]:
    fit_file = FitFile.from_bytes(data)
    return [
        rec.message for rec in fit_file.records if isinstance(rec.message, WorkoutStepMessage)
    ]


def test_build_fit_round_trips_steps_and_repeats():
    data = build_fit("Intervals", INTERVALS)
    report = validate_fit_file(FitFile.from_bytes(data), levels={ConformanceLevel.FILE_TYPE})
    assert report.errors == []

    steps = _fit_step_messages(data)
    assert [s.workout_step_name for s in steps] == ["Warm up", "Rep", "Jog", None, "Cool down"]

    warmup, rep, jog, control, cooldown = steps
    assert warmup.duration_distance == 2000.0
    assert rep.duration_distance == 400.0
    assert jog.duration_time == 90.0
    assert cooldown.duration_distance == 1500.0

    # repeat control step points back at "Rep" (the first body step) and repeats 6x
    assert control.duration_step == 1
    assert control.target_repeat_steps == 6

    # pace ranges became speed ranges (m/s = 1000 / sec-per-km), fast pace -> high speed
    assert rep.custom_target_speed_low == pytest.approx(1000 / 220, abs=1e-3)
    assert rep.custom_target_speed_high == pytest.approx(1000 / 210, abs=1e-3)


def test_build_fit_num_valid_steps_excludes_repeat_control():
    data = build_fit("Intervals", INTERVALS)
    fit_file = FitFile.from_bytes(data)
    workout = next(
        rec.message for rec in fit_file.records if isinstance(rec.message, WorkoutMessage)
    )
    # warmup, rep, jog, cooldown = 4; the repeat control step itself isn't counted
    assert workout.num_valid_steps == 4


def test_build_tcx_round_trips_steps_and_repeats(tcx_ns):
    data = build_tcx("Intervals", INTERVALS, dt.date(2027, 1, 5))
    root = ET.fromstring(data)

    workout = root.find(".//t:Workout", tcx_ns)
    assert workout.find("t:Name", tcx_ns).text == "Intervals"
    assert workout.find("t:ScheduledOn", tcx_ns).text == "2027-01-05"

    top_steps = workout.findall("t:Step", tcx_ns)
    assert len(top_steps) == 3  # warmup, repeat block, cooldown
    xsi_type = f"{{{tcx_ns['xsi']}}}type"
    assert top_steps[0].get(xsi_type) == "Step_t"
    assert top_steps[1].get(xsi_type) == "Repeat_t"
    assert top_steps[2].get(xsi_type) == "Step_t"

    repeat = top_steps[1]
    assert repeat.find("t:Repetitions", tcx_ns).text == "6"
    children = repeat.findall("t:Child", tcx_ns)
    assert len(children) == 2
    assert children[0].find("t:Name", tcx_ns).text == "Rep"
    assert children[0].find("t:Duration/t:Meters", tcx_ns).text == "400"
    assert children[0].find("t:Intensity", tcx_ns).text == "Active"
    assert children[1].find("t:Name", tcx_ns).text == "Jog"
    assert children[1].find("t:Duration/t:Seconds", tcx_ns).text == "90"
    assert children[1].find("t:Intensity", tcx_ns).text == "Resting"

    zone = children[0].find(".//t:SpeedZone", tcx_ns)
    low = float(zone.find("t:LowInMetersPerSecond", tcx_ns).text)
    high = float(zone.find("t:HighInMetersPerSecond", tcx_ns).text)
    assert low == pytest.approx(1000 / 220, abs=1e-3)
    assert high == pytest.approx(1000 / 210, abs=1e-3)


def test_build_tcx_is_well_formed_xml_without_scheduled_on(tcx_ns):
    data = build_tcx("Easy run", [WARMUP])
    root = ET.fromstring(data)
    workout = root.find(".//t:Workout", tcx_ns)
    assert workout.find("t:ScheduledOn", tcx_ns) is None


def test_workout_filename_slugifies_title():
    assert workout_filename(2, dt.date(2027, 1, 5), "Race-pace Sharpener!", "fit") == (
        "week02_2027-01-05_race-pace-sharpener.fit"
    )


def test_build_plan_zip_contains_one_fit_file_per_workout():
    workouts = [
        (1, dt.date(2027, 1, 4), "Easy run", [WARMUP]),
        (1, dt.date(2027, 1, 5), "Intervals", INTERVALS),
    ]
    data = build_plan_zip(workouts)
    with zipfile.ZipFile(BytesIO(data)) as zf:
        names = sorted(zf.namelist())
        assert names == ["week01_2027-01-04_easy-run.fit", "week01_2027-01-05_intervals.fit"]
        for name in names:
            report = validate_fit_file(
                FitFile.from_bytes(zf.read(name)), levels={ConformanceLevel.FILE_TYPE}
            )
            assert report.errors == []
