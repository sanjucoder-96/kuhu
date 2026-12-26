"""How often is the change rule wrong, and what does it miss?  Simulated check-ins only.

    python -m bench.change

"Shown" means at any check-in while the rule is asked again every time, which is how the
app uses it.  Nothing here says how variable real people are: every scenario is run for
several amounts of variation, because that number is not known.
"""
import sys
import time

import numpy as np

from app import change
from bench.common import each, save
from bench.rules import RULES, kuhu

N, DAYS = 6000, 31  # simulated people per scenario; check-in days after the rehearsal
B = change.BASELINE  # the first day of a true change, for every rule
MINE = "Kuhu v0.3"
RIVALS = (MINE, "Kuhu v0.2", "Kuhu v0.1")


# ------------------------------------------------------------------ people
def draws(rng, kind, shape):
    if kind == "bell":
        return rng.normal(size=shape)
    if kind == "heavy":
        return rng.standard_t(3, shape) / np.sqrt(3)
    if kind == "skewed":
        return -(rng.gamma(2, 1, shape) - 2) / np.sqrt(2)
    if kind == "bad_days":
        return rng.normal(size=shape) * np.where(rng.random(shape) < 0.1, 3, 1)
    if kind == "growing":
        return rng.normal(size=shape) * np.linspace(0.7, 1.5, shape[1])
    if kind == "weekly":
        return rng.normal(size=shape) + 1.5 * (np.arange(shape[1]) % 7 >= 5)
    if kind == "drift":
        return rng.normal(size=shape) + np.linspace(0, 0.75, shape[1])
    if kind.startswith("carry"):
        r, z = float(kind[5:]), rng.normal(size=shape)
        for i in range(1, shape[1]):
            z[:, i] = r * z[:, i - 1] + np.sqrt(1 - r * r) * z[:, i]
        return z
    raise ValueError(kind)


SHAPES = {
    "bell": "Bell-shaped variation", "heavy": "Heavy tails (Student t, 3 d.f.)", "skewed": "Skewed towards bad days",
    "bad_days": "One day in ten varies three times as much", "growing": "Variation doubles over the months",
    "carry0.3": "Days resemble the day before (0.3)", "carry0.6": "Days resemble the day before (0.6)", "carry0.7": "Days resemble the day before (0.7)",
    "weekly": "Weekends are different (1.5 SD)", "drift": "A slow drift of 1.5 dB in a month",
}


def shown(name, v, upto=None, since=0):
    """Share of people for whom the rule calls a change at any check-in."""
    return float(RULES[name].called(v)[:, since:upto].any(1).mean())


def shape_job(job):
    kind, sd = job
    v = draws(np.random.default_rng(11), kind, (N, DAYS)) * sd
    return {"shape": SHAPES[kind], "sd_db": sd, "false_change": {name: round(shown(name, v), 4) for name in RULES}}


def size_job(job):
    sd, rise = job
    rng = np.random.default_rng(12)
    v = draws(rng, "bell", (N, DAYS)) * sd
    v[:, B:] += rise * np.minimum(1, np.arange(1, DAYS - B + 1) / 4)
    return {"sd_db": sd, "true_change_db": rise,
            "found": {name: {str(k): round(shown(name, v, B + k, B), 3) for k in (5, 7, 10, 14, 21, 24)} for name in RULES}}


def curve_job(name):
    """False change against missed change while the rule's strictness is turned."""
    rng, out = np.random.default_rng(13), []
    still = {(kind, sd): draws(rng, kind, (N, DAYS)) * sd for kind, sd in (("bell", 1), ("bell", 2), ("bell", 4), ("heavy", 2), ("skewed", 2), ("bad_days", 2), ("carry0.3", 2), ("carry0.6", 2))}
    moved = draws(rng, "bell", (N, DAYS)) * 2
    moved[:, B:] += 5 * np.minimum(1, np.arange(1, DAYS - B + 1) / 4)
    rule = RULES[name]
    quiet = {k: rule.score(v, rule.base).max(1) for k, v in still.items()}
    found = rule.score(moved, rule.base)[:, B:]
    soon, later = found[:, :10].max(1), found[:, :21].max(1)
    for c in rule.strict:
        false = {f"{k[0]} {k[1]} dB": round(float((q >= c).mean()), 4) for k, q in quiet.items()}
        out.append({"threshold": c, "false_worst": max(false.values()), "false_best": min(false.values()), "missed": round(float((soon < c).mean()), 4), "missed_after_21": round(float((later < c).mean()), 4)})
    return {"rule": name, "used": rule.limit, "points": out}


def base_job(base):
    """The usual learnt from fewer or more days, at the same limit."""
    rng = np.random.default_rng(14)
    say = lambda v: kuhu(v, base) >= change.CLEAR  # noqa: E731
    still, alike = (say(draws(rng, kind, (N, DAYS)) * 2).any(1).mean() for kind in ("bell", "carry0.6"))
    moved = draws(rng, "bell", (N, DAYS + 10)) * 2
    moved[:, base:] += 5 * np.minimum(1, np.arange(1, DAYS + 10 - base + 1) / 4)
    found = say(moved)[:, base:]
    return {"baseline_days": base, "false_change": round(float(still), 4), "false_change_days_alike": round(float(alike), 4),
            "found_after_10_more_days": round(float(found[:, :10].any(1).mean()), 3), "found_after_21_more_days": round(float(found[:, :21].any(1).mean()), 3),
            "check_ins_until_half_are_found": next((k for k in range(1, found.shape[1]) if found[:, :k].any(1).mean() >= 0.5), None)}


def trap_job(name):
    """Nothing about the speech has improved, yet the numbers move."""
    rng = np.random.default_rng(15)
    v = rng.normal(size=(N, DAYS + 1)) * 2
    caught = "nothing"
    if name == "learning, first visit counted":
        v = (v - 3 * np.exp(-np.arange(DAYS + 1) / 1.5))[:, :DAYS]
    elif name == "learning, first visit left out":
        v = (v - 3 * np.exp(-np.arange(DAYS + 1) / 1.5))[:, 1:]
        caught = "rehearsal visit"
    elif name.startswith("skips"):
        share = 0.4 if "two fifths" in name else 0.2
        long = rng.normal(size=(N, 3 * DAYS)) * 2
        cut = np.quantile(long, share)
        late = [row[B:][row[B:] > cut][: DAYS - B] for row in long]
        v = np.c_[long[:, :B], np.array([r if len(r) == DAYS - B else np.resize(r, DAYS - B) for r in late])]
        caught = "attendance note"
    elif name == "misses a third of days at random":
        v = v[:, : int(DAYS * 2 / 3)]
        caught = "not needed"
    elif name == "medicine worn off at random, 3 dB":
        v = v[:, :DAYS] + np.where(rng.random((N, DAYS)) < 0.5, 0, -3)
        caught = "not needed"
    elif name == "baseline without medicine, later with it, 3 dB":
        v = v[:, :DAYS]
        v[:, B:] += 3
        caught = "medicine note"
    elif name == "two visits a day, both counted":
        day = np.repeat(rng.normal(size=(N, DAYS // 2 + 1)) * 1.6, 2, 1)[:, :DAYS]
        v = day + rng.normal(size=(N, DAYS)) * 1.2
    elif name == "two visits a day, averaged":
        v = rng.normal(size=(N, DAYS)) * 1.6 + rng.normal(size=(N, DAYS, 2)).mean(2) * 1.2
        caught = "one value per day"
    elif name == "phone moved from 30 cm to 20 cm":
        v = v[:, :DAYS]
        v[:, B:] += 3.0  # median of bench/distance.py
        caught = "effort note, partly"
    return {"trap": name, "false_change": {rule: round(shown(rule, v), 3) for rule in RIVALS}, "handled_by": caught}


TRAPS = ("learning, first visit counted", "learning, first visit left out", "misses a third of days at random", "skips the worst fifth of days",
         "skips the worst two fifths of days", "medicine worn off at random, 3 dB", "baseline without medicine, later with it, 3 dB",
         "two visits a day, both counted", "two visits a day, averaged", "phone moved from 30 cm to 20 cm")


def family(kind):
    """Seven measures are watched.  How often does any of them raise a false alarm?"""
    any_one = np.zeros(N, bool)
    for i in range(7):
        v = draws(np.random.default_rng(20 + i), kind, (N, DAYS)) * 2
        any_one |= (kuhu(v) >= (change.CLEAR if i == 0 else change.CLEAR_OTHERS)).any(1)
    return round(float(any_one.mean()), 4)


def main():
    started = time.time()
    # the fast version must be the app's own rule
    check = np.random.default_rng(1).normal(size=(200, 14)) * 2
    check[:100, B:] += 4
    fast = kuhu(check)[:, -1]
    for row, e in zip(check, fast, strict=True):
        app = change.assess(change.MAIN, [0.0] * change.REHEARSAL + list(row))
        assert (app.status in ("higher", "lower")) == (e >= change.CLEAR), (app, e)
        assert e == 0 or abs(change.evidence(list(row)) / e - 1) < 1e-6

    shapes = each(shape_job, [("bell", sd) for sd in (0.5, 1, 2, 3, 4, 6)] + [(k, 2) for k in SHAPES if k != "bell"])
    sizes = each(size_job, [(sd, rise) for sd in (1, 2, 3, 4) for rise in (2, 3, 5, 8)])
    curves = each(curve_job, list(RULES))
    bases = each(base_job, [3, 5, 6, 7, 8, 10, 14])
    traps = each(trap_job, TRAPS)
    together = dict(zip(("bell", "carry0.3", "carry0.6"), each(family, ["bell", "carry0.3", "carry0.6"]), strict=True))
    print(f"False change at any of {DAYS} check-in days")
    for r in shapes:
        print(f"  {r['shape']:45} {r['sd_db']:>4} dB  " + "  ".join(f"{k}: {v:6.1%}" for k, v in r["false_change"].items()))
    print("Found within 10 and 21 check-ins of the change")
    for r in sizes:
        print(f"  variation {r['sd_db']} dB, change {r['true_change_db']} dB  " + "  ".join(f"{k}: {v['10']:4.0%} {v['21']:4.0%}" for k, v in r["found"].items()))
    for c in curves:
        print(" ", c["rule"], " ".join(f"[{p['threshold']}: false {p['false_best']:.1%}-{p['false_worst']:.1%}, missed {p['missed']:.0%} {p['missed_after_21']:.0%}]" for p in c["points"]))
    for r in bases:
        print(" ", r)
    for r in traps:
        print(" ", r)
    print("  any of seven measures, false:", together)
    save("change", "simulated", f"{N:,} simulated people per scenario, {DAYS} check-in days, the rule asked again after every one.", shapes, started=started,
         rules={name: {"limit": r.limit, "first_days": r.base, "about": r.known_as} for name, r in RULES.items()}, found=sizes, curves=curves, baselines=bases, traps=traps, any_of_seven=together,
         limits=["Simulated numbers. How much a real person varies from day to day on this app is not known.",
                 "Between days the resemblance may be anything up to 0.6 for the guarantee to hold; above that false changes rise, as the table shows.",
                 "A change in the numbers is not evidence that any treatment caused it."])


if __name__ == "__main__":
    main(*sys.argv[1:])
