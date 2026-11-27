"""Phase layout and weekly volume curve. Pure functions, easy to tune and test."""

from .models import GoalDistance, Phase

MIN_WEEKS = {
    GoalDistance.FIVE_K: 4,
    GoalDistance.TEN_K: 6,
    GoalDistance.HALF: 8,
    GoalDistance.MARATHON: 10,
}
MAX_WEEKS = 24
TAPER_WEEKS = {  # includes race week
    GoalDistance.FIVE_K: 1,
    GoalDistance.TEN_K: 1,
    GoalDistance.HALF: 2,
    GoalDistance.MARATHON: 3,
}
PEAK_WEEKS = {
    GoalDistance.FIVE_K: 1,
    GoalDistance.TEN_K: 1,
    GoalDistance.HALF: 2,
    GoalDistance.MARATHON: 2,
}
PEAK_TARGET_KM = {
    GoalDistance.FIVE_K: 40.0,
    GoalDistance.TEN_K: 50.0,
    GoalDistance.HALF: 65.0,
    GoalDistance.MARATHON: 80.0,
}
TAPER_FACTORS = {1: [0.65], 2: [0.8, 0.55], 3: [0.85, 0.7, 0.5]}

RAMP = 0.08  # weekly volume increase
DOWN_EVERY = 4  # every 4th week is a recovery week
DOWN_FACTOR = 0.8


def phase_layout(n_weeks: int, goal: GoalDistance) -> list[Phase]:
    taper, peak = TAPER_WEEKS[goal], PEAK_WEEKS[goal]
    remaining = n_weeks - taper - peak
    base = int(remaining * 0.4) if remaining >= 6 else 0
    build = remaining - base
    return [Phase.BASE] * base + [Phase.BUILD] * build + [Phase.PEAK] * peak + [Phase.TAPER] * taper


def weekly_volumes(
    phases: list[Phase], start_km: float, target_km: float, goal: GoalDistance
) -> list[tuple[float, bool]]:
    """Return (volume_km, is_down_week) per week."""
    out: list[tuple[float, bool]] = []
    cur = start_km
    for i, phase in enumerate(phases):
        if phase == Phase.TAPER:
            break
        down = (i + 1) % DOWN_EVERY == 0 and phase in (Phase.BASE, Phase.BUILD)
        if i == 0:
            out.append((cur, False))
        elif down:
            out.append((cur * DOWN_FACTOR, True))
        else:
            cur = min(cur * (1 + RAMP), target_km)
            out.append((cur, False))
    peak_km = max((v for v, _ in out), default=start_km)
    factors = TAPER_FACTORS[TAPER_WEEKS[goal]]
    out.extend((peak_km * f, False) for f in factors)
    return out
