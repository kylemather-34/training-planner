"""Unit helpers. The engine is metric internally (metres, seconds, sec/km).

Conversion to miles happens only at the edges (API responses and the UI).
"""

from .models import Units

METERS_PER_MILE = 1609.344


def meters_to_unit(meters: float, units: Units) -> float:
    return meters / 1000 if units == Units.KM else meters / METERS_PER_MILE


def unit_to_meters(value: float, units: Units) -> float:
    return value * 1000 if units == Units.KM else value * METERS_PER_MILE


def pace_to_unit(sec_per_km: float, units: Units) -> float:
    """Seconds per km -> seconds per chosen unit."""
    return sec_per_km if units == Units.KM else sec_per_km * METERS_PER_MILE / 1000


def format_duration(seconds: float) -> str:
    total = round(seconds)
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def format_pace(sec_per_km: float, units: Units) -> str:
    return f"{format_duration(pace_to_unit(sec_per_km, units))} /{units.value}"


def format_distance(meters: float, units: Units, decimals: int = 1) -> str:
    return f"{meters_to_unit(meters, units):.{decimals}f} {units.value}"
