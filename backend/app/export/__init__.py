import datetime as dt
import io
import re
import zipfile

from .fit import build_fit
from .tcx import build_tcx

__all__ = ["build_fit", "build_tcx", "build_plan_zip", "workout_filename"]


def workout_filename(week_index: int, date: dt.date, title: str, ext: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "workout"
    return f"week{week_index:02d}_{date.isoformat()}_{slug}.{ext}"


def build_plan_zip(workouts: list[tuple[int, dt.date, str, list[dict]]]) -> bytes:
    """Zips a .fit file per workout (week_index, date, title, steps), for watch import."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for week_index, date, title, steps in workouts:
            name = workout_filename(week_index, date, title, "fit")
            zf.writestr(name, build_fit(title, steps, dt.datetime.combine(date, dt.time())))
    return buf.getvalue()
