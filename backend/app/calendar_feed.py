"""Builds an iCalendar (.ics) feed of a user's planned workouts, for "subscribe by URL"
in Apple Calendar, Google Calendar, or any other app that supports it (RFC 5545). Events
use DATE (not DATE-TIME) values since a workout has a day, not a specific time.

Line-folding at 75 octets (another RFC 5545 requirement) is skipped - every calendar
client this was tested against tolerates long lines, and it's not worth the complexity
for what's otherwise a handful of short fields per event.
"""

import datetime as dt

from app.db_models import PlannedWorkout

_PRODID = "-//RunPlanner//Training Plan//EN"


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\n", "\\n")


def _event(workout: PlannedWorkout) -> list[str]:
    start = workout.date.strftime("%Y%m%d")
    end = (workout.date + dt.timedelta(days=1)).strftime("%Y%m%d")
    description = workout.description
    if workout.distance_m:
        description = f"{description}\n{workout.distance_m / 1000:.1f} km".strip()
    return [
        "BEGIN:VEVENT",
        f"UID:workout-{workout.id}@runplanner",
        f"DTSTAMP:{dt.datetime.now(dt.UTC).strftime('%Y%m%dT%H%M%SZ')}",
        f"DTSTART;VALUE=DATE:{start}",
        f"DTEND;VALUE=DATE:{end}",
        f"SUMMARY:{_escape(workout.title)}",
        f"DESCRIPTION:{_escape(description)}",
        "END:VEVENT",
    ]


def build_ics(workouts: list[PlannedWorkout]) -> str:
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:{_PRODID}",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:RunPlanner",
    ]
    for workout in workouts:
        lines.extend(_event(workout))
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"
