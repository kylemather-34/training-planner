"""Decides whether a saved plan should be regenerated, from planned-vs-completed history.

Pure and deterministic: this module only decides WHETHER to regenerate and WHY. The
caller re-runs generate_plan() with fresh `today`/activities to build the new weeks -
that single re-entry point already handles the "how": baseline volume and VDOT are
always derived from actual recent activities (see fitness.estimate_fitness), so a
low-completion stretch naturally lowers the starting volume and holds the ramp, a
strong recent race naturally raises VDOT/paces, and a post-injury return naturally
ramps back up gradually from wherever real training volume now sits. No separate code
path is needed for those cases - they fall out of calling generate_plan() again.
"""

import datetime as dt
from dataclasses import dataclass, field

LOOKBACK_WEEKS = 3
LOW_COMPLETION_THRESHOLD = 0.6
MIN_HISTORY_FOR_COMPLETION = 3  # don't judge a ramp off one or two sessions
VDOT_SHIFT_THRESHOLD = 1.5


@dataclass
class WorkoutOutcome:
    date: dt.date
    status: str  # "planned" | "completed" | "missed"


@dataclass
class AdaptationDecision:
    should_regenerate: bool
    reasons: list[str] = field(default_factory=list)
    completion_rate: float | None = None


def _recent_completion_rate(
    history: list[WorkoutOutcome], today: dt.date, lookback_weeks: int = LOOKBACK_WEEKS
) -> float | None:
    cutoff = today - dt.timedelta(weeks=lookback_weeks)
    decided = [h for h in history if cutoff <= h.date < today and h.status != "planned"]
    if len(decided) < MIN_HISTORY_FOR_COMPLETION:
        return None
    completed = sum(1 for h in decided if h.status == "completed")
    return completed / len(decided)


def decide_adaptation(
    history: list[WorkoutOutcome], today: dt.date, old_vdot: float, new_vdot: float
) -> AdaptationDecision:
    reasons: list[str] = []
    rate = _recent_completion_rate(history, today)

    if rate is not None and rate < LOW_COMPLETION_THRESHOLD:
        reasons.append(
            f"You completed {rate:.0%} of planned sessions over the last {LOOKBACK_WEEKS} "
            "weeks, so upcoming weeks have been eased back to match your current training."
        )

    if abs(new_vdot - old_vdot) >= VDOT_SHIFT_THRESHOLD:
        direction = "improved" if new_vdot > old_vdot else "dropped"
        reasons.append(
            f"Your estimated fitness has {direction} (VDOT {old_vdot:.1f} to {new_vdot:.1f}), "
            "so training paces have been updated."
        )

    return AdaptationDecision(
        should_regenerate=bool(reasons), reasons=reasons, completion_rate=rate
    )
