"""Garmin Training Center Database (.tcx) workout export.

Written by hand against the TrainingCenterDatabase v2 schema's Workouts/Workout/Step
elements (Step_t / Repeat_t, with Speed_t/CustomSpeedZone_t pace targets). TCX's
Intensity enum has no "recovery" value, so recovery jogs are written as "Resting".
"""

import datetime as dt
from xml.etree.ElementTree import Element, SubElement, register_namespace, tostring

TCX_NS = "http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2"
XSI_NS = "http://www.w3.org/2001/XMLSchema-instance"

register_namespace("xsi", XSI_NS)

_INTENSITY = {
    "warmup": "Warmup",
    "run": "Active",
    "recovery": "Resting",
    "cooldown": "Cooldown",
}


def _xsi_type(el: Element, type_name: str) -> None:
    el.set(f"{{{XSI_NS}}}type", type_name)


def _speed_range(step: dict) -> tuple[float, float]:
    """pace_fast/pace_slow (sec/km) -> (speed_low, speed_high) in m/s."""
    return 1000.0 / step["pace_slow"], 1000.0 / step["pace_fast"]


def _duration_el(parent: Element, step: dict) -> None:
    duration = SubElement(parent, "Duration")
    if step.get("distance_m") is not None:
        _xsi_type(duration, "Distance_t")
        SubElement(duration, "Meters").text = str(step["distance_m"])
    else:
        _xsi_type(duration, "Time_t")
        SubElement(duration, "Seconds").text = str(round(step["duration_s"]))


def _target_el(parent: Element, step: dict) -> None:
    target = SubElement(parent, "Target")
    _xsi_type(target, "Speed_t")
    zone = SubElement(target, "SpeedZone")
    _xsi_type(zone, "CustomSpeedZone_t")
    SubElement(zone, "ViewAsPace").text = "true"
    low, high = _speed_range(step)
    SubElement(zone, "LowInMetersPerSecond").text = str(round(low, 3))
    SubElement(zone, "HighInMetersPerSecond").text = str(round(high, 3))


def _leaf_step_el(tag: str, step: dict, step_id: int) -> Element:
    el = Element(tag)
    _xsi_type(el, "Step_t")
    SubElement(el, "StepId").text = str(step_id)
    if step.get("label"):
        SubElement(el, "Name").text = step["label"]
    _duration_el(el, step)
    SubElement(el, "Intensity").text = _INTENSITY[step["kind"]]
    _target_el(el, step)
    return el


def _workout_steps(parent: Element, steps: list[dict]) -> None:
    step_id = 1
    for step in steps:
        if step.get("kind") == "repeat":
            repeat = SubElement(parent, "Step")
            _xsi_type(repeat, "Repeat_t")
            SubElement(repeat, "StepId").text = str(step_id)
            step_id += 1
            SubElement(repeat, "Repetitions").text = str(step["count"])
            for inner in step["steps"]:
                repeat.append(_leaf_step_el("Child", inner, step_id))
                step_id += 1
        else:
            parent.append(_leaf_step_el("Step", step, step_id))
            step_id += 1


def build_tcx(title: str, steps: list[dict], scheduled_on: dt.date | None = None) -> bytes:
    """Encodes a workout's structured steps as a Garmin Training Center .tcx file."""
    root = Element("TrainingCenterDatabase")
    root.set("xmlns", TCX_NS)

    workouts = SubElement(root, "Workouts")
    workout = SubElement(workouts, "Workout")
    workout.set("Sport", "Running")
    SubElement(workout, "Name").text = title[:50]
    _workout_steps(workout, steps)
    if scheduled_on:
        SubElement(workout, "ScheduledOn").text = scheduled_on.isoformat()

    author = SubElement(root, "Author")
    _xsi_type(author, "Application_t")
    SubElement(author, "Name").text = "RunPlanner"
    build = SubElement(author, "Build")
    version = SubElement(build, "Version")
    SubElement(version, "VersionMajor").text = "0"
    SubElement(version, "VersionMinor").text = "1"
    SubElement(version, "BuildMajor").text = "0"
    SubElement(version, "BuildMinor").text = "0"
    SubElement(author, "LangID").text = "en"
    SubElement(author, "PartNumber").text = "000-00000-00"

    return tostring(root, encoding="utf-8", xml_declaration=True)
