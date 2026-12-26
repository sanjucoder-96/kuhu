"""Has this person's speech really changed, or is it ordinary day-to-day variation?

Each day with a check-in gives one number per measure, always from the same text on the same
microphone.  After a rehearsal day, the first ``BASELINE`` days are the person's own usual.
After every later check-in the question is asked again, so the answer has to stay honest under
repeated looking, whatever the person's day-to-day variation is, and also when good or bad
spells last for days.

The evidence compares two stories.  "Something changed after some earlier day" is averaged over
all such days.  "Nothing changed" is given its best chance: whichever strength of day-to-day
resemblance in ``ALIKE`` explains the numbers best.  Both have an unknown level and an unknown
amount of variation, which makes the result independent of the unit and of how variable the
person is.  If nothing changed, the variation is bell-shaped, and days resemble each other as in
any entry of ``ALIKE``, the chance that the evidence EVER passes ``c`` is at most 1/c, however
often it is looked at (Ville's inequality; see Grunwald, de Heide and Koolen 2024, "Safe
testing").  In simulation it is far lower.  No assumed decibel figure is involved.

What this cannot do: tell therapy from medicine, a moved phone or skipped bad days.  Those
are checked separately, in ``practice.cautions``.  ``bench/change.py`` measures how often
all of this is wrong, and ``docs/VALIDATION.md`` tells why v0.2's simpler rule was replaced.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

#: the first check-in is a rehearsal: people are still finding out what to do
REHEARSAL = 1
BASELINE = 7
RECENT = 5
#: later days needed before anything is said
LATER = 3
#: spread of the size of change we look for, in units of day-to-day variation (variance)
SIZE = 4.0
#: how much two neighbouring days may resemble each other without any change (correlation)
ALIKE = (0.0, 0.2, 0.4, 0.6)
#: how much of the belief goes to "it changed as soon as practice began"
AT_ONCE = 0.4
#: evidence needed to tell the person; the main measure, and the six others
CLEAR = 5.0
CLEAR_OTHERS = 10.0
#: evidence at which a therapist sees "possible", marked as often wrong
POSSIBLE = 2.0

MAIN = "loudness_db"

#: the smallest difference worth mentioning, whatever the evidence
LEAST: dict[str, float] = {
    "loudness_db": 1.5,
    "pitch_sd_st": 0.4,
    "hold_s": 1.5,
    "pause_share": 0.04,
    "syllable_rate": 0.3,
    "ddk_rate": 0.35,
    "ddk_irregularity": 0.03,
}


@dataclass(frozen=True)
class Change:
    #: "baseline" (still collecting), "steady" (no clear change), "higher" or "lower"
    status: str
    #: "higher" or "lower" when there is some evidence but not enough; for therapists only
    possible: str | None = None
    days: int = 0
    #: check-in days still needed before the rule can say anything
    needed: int = 0
    baseline: float | None = None
    #: the lowest and highest of the baseline days
    usual_low: float | None = None
    usual_high: float | None = None
    recent: float | None = None
    difference: float | None = None
    evidence: float | None = None


def evidence(values: list[float], baseline: int = BASELINE, days: list[int] | None = None) -> float:
    """How much better "something changed" explains ``values`` than any "nothing changed" does.

    ``days`` are calendar days: the longer the gap between two check-ins, the less they are alike.
    """
    n = len(values)
    if n <= baseline:
        return 1.0
    middle = sum(values) / n  # only to keep the sums small
    v = [x - middle for x in values]
    least = 1e-9 * sum(x * x for x in v) + 1e-300
    gaps = [1] * n if days is None else [1] + [max(1, b - a) for a, b in zip(days, days[1:], strict=False)]
    weights, rest = [], 1.0
    for later in range(n - baseline):
        weights.append(AT_ONCE if later == 0 else (1 - AT_ONCE) / (later * (later + 1)))
        rest -= weights[-1]
    same, moved = [], []  # logarithms, one for each strength of resemblance
    for alike in ALIKE:
        # take away what each day owes to the one before; what is left is independent
        owed = [0.0] + [alike**g for g in gaps[1:]]
        scale = [1 / math.sqrt(1 - r * r) for r in owed]
        y = [(x - r * before) * c for x, r, c, before in zip(v, owed, scale, [0.0, *v[:-1]], strict=True)]
        one = [(1 - r) * c for r, c in zip(owed, scale, strict=True)]
        all_one, all_y = sum(o * o for o in one), sum(o * x for o, x in zip(one, y, strict=True))
        left = max(sum(x * x for x in y) - all_y**2 / all_one, least)
        common = sum(math.log(c) for c in scale) - 0.5 * math.log(all_one)
        steady = common - (n - 1) / 2 * math.log(left)
        terms, after_one, after_y = [(steady, max(rest, 0.0))], 0.0, 0.0
        for split in range(n - 1, baseline - 1, -1):  # a change just before day ``split``
            c, o = scale[split], one[split]
            crossed = c * o + after_one
            size = c * c + after_one - crossed**2 / all_one
            pull = c * y[split] + after_y - crossed * all_y / all_one
            still_left = max(left - pull**2 / (size + 1 / SIZE), least)
            terms.append((common - 0.5 * math.log1p(size * SIZE) - (n - 1) / 2 * math.log(still_left), weights[split - baseline]))
            after_one += o * o
            after_y += o * y[split]
        same.append(steady)
        moved.append(terms)
    best = max(same)
    return sum(w * math.exp(min(log - best, 50)) for terms in moved for log, w in terms) / len(ALIKE)


def assess(measure: str, values: list[float], days: list[int] | None = None) -> Change:
    """``values`` are one number per check-in day, oldest first, all from one microphone and one text."""
    recorded, values = len(values), values[REHEARSAL:]
    n = len(values)
    if n < BASELINE:
        return Change("baseline", days=n, needed=REHEARSAL + BASELINE - recorded, baseline=sum(values) / n if n else None)
    first = values[:BASELINE]
    usual = {"baseline": sum(first) / BASELINE, "usual_low": min(first), "usual_high": max(first)}
    later = values[BASELINE:][-RECENT:]
    if len(later) < LATER:
        return Change("steady", days=n, needed=LATER - len(later), **usual)
    recent = sum(later) / len(later)
    difference = recent - usual["baseline"]
    found = evidence(values, days=days[REHEARSAL:] if days else None)
    way = "higher" if difference > 0 else "lower"
    enough = CLEAR if measure == MAIN else CLEAR_OTHERS
    big = abs(difference) >= LEAST[measure]
    clear = big and found >= enough
    return Change(way if clear else "steady", possible=way if big and not clear and found >= POSSIBLE else None, days=n,
                  recent=recent, difference=difference, evidence=min(found, 1e6), **usual)
