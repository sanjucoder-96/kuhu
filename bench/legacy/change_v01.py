"""Has this person's speech really changed, or is it ordinary day-to-day variation?

Each session gives one number per measure, always from the same fixed check-in task on
the same microphone.  A change is announced only when recent sessions differ from the
person's own baseline by more than their own variation can explain.

The rule looks at the data again after every session, so it must stay honest under
repeated looking.  ``validation/change_rule.py`` measures how often it is wrong.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

BASELINE_SESSIONS = 5
RECENT_SESSIONS = 5
#: how many sessions' worth of trust the starting guess for variation gets
PRIOR_WEIGHT = 4
#: multiples of the standard error a difference must exceed
CRITICAL = 3.0

#: Starting guess for session-to-session standard deviation, and the smallest difference
#: worth mentioning.  These are ASSUMPTIONS until repeat recordings from real people
#: replace them; the person's own sessions gradually take over from the first number.
MEASURES: dict[str, dict[str, float]] = {
    "loudness_db": {"sd": 2.0, "least": 1.5},
    "pitch_sd_st": {"sd": 0.45, "least": 0.4},
    "hold_s": {"sd": 2.0, "least": 1.5},
    "pause_share": {"sd": 0.04, "least": 0.04},
    "syllable_rate": {"sd": 0.35, "least": 0.3},
    "ddk_rate": {"sd": 0.4, "least": 0.35},
    "ddk_irregularity": {"sd": 0.03, "least": 0.03},
}


@dataclass(frozen=True)
class Change:
    #: "baseline" (still collecting), "steady" (no clear change yet), "higher" or "lower"
    status: str
    sessions: int
    needed: int = 0
    baseline: float | None = None
    recent: float | None = None
    difference: float | None = None
    #: the difference that would have counted as a change
    limit: float | None = None


def _sum_squares(values: list[float]) -> float:
    mean = sum(values) / len(values)
    return sum((v - mean) ** 2 for v in values)


def assess(measure: str, values: list[float]) -> Change:
    """``values`` are one number per session, oldest first, all from one microphone."""
    rule = MEASURES[measure]
    n = len(values)
    if n < BASELINE_SESSIONS:
        base = sum(values) / n if n else None
        return Change("baseline", n, needed=BASELINE_SESSIONS - n, baseline=base)
    first = values[:BASELINE_SESSIONS]
    baseline = sum(first) / len(first)
    if n < BASELINE_SESSIONS + RECENT_SESSIONS:
        return Change("steady", n, needed=BASELINE_SESSIONS + RECENT_SESSIONS - n, baseline=baseline)
    last = values[-RECENT_SESSIONS:]
    recent = sum(last) / len(last)
    freedom = len(first) + len(last) - 2
    variance = (PRIOR_WEIGHT * rule["sd"] ** 2 + _sum_squares(first) + _sum_squares(last)) / (PRIOR_WEIGHT + freedom)
    error = math.sqrt(variance * (1 / len(first) + 1 / len(last)))
    limit = max(CRITICAL * error, rule["least"])
    difference = recent - baseline
    status = "steady" if abs(difference) <= limit else ("higher" if difference > 0 else "lower")
    return Change(status, n, baseline=baseline, recent=recent, difference=difference, limit=limit)
