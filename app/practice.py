"""What to practise, how hard, and what the history says.  Fixed rules, no language model.

The numbers in DEFAULT_LIMITS and BOUNDS are cautious placeholders written by a developer.
A speech therapist must review them before anyone with a speech condition relies on them.
"""

from __future__ import annotations

import random
from dataclasses import asdict
from datetime import UTC, date, datetime, timedelta
from statistics import mean, median
from typing import Any

from .acoustics import PROBLEMS
from .change import BASELINE, LEAST, MAIN, REHEARSAL, assess

PATHWAYS = ("loudness", "pitch", "articulation", "pacing", "conversation")

DEFAULT_LIMITS: dict[str, Any] = {
    "gain_db": 4,  # how much stronger than usual the practice voice should be
    "ceiling_db": 9,  # above this the app asks for less, and never rewards it
    "rest_s": 8,
    "visits_per_day": 2,
    "tries": 6,
    "max_level": 4,
    "pathways": list(PATHWAYS),
}
#: in a conversation, this far below the person's usual voice the partner asks for a little more
CLEARLY_SOFTER_DB = 3.0
#: how often one step may be recorded; more would quietly undo the limit on practice
TRIES_PER_STEP = 3
#: an interrupted visit can be picked up again for this long
RESUME_HOURS = 3
#: check-ins older than this are not "how you speak now"
RECENT_DAYS = 45
BOUNDS = {"gain_db": (0, 8), "ceiling_db": (3, 12), "rest_s": (3, 60), "visits_per_day": (1, 4), "tries": (2, 15), "max_level": (1, 4)}

#: which check-in task each tracked measure comes from
SOURCE = {
    "loudness_db": "reading",
    "pitch_sd_st": "reading",
    "pause_share": "reading",
    "syllable_rate": "reading",
    "hold_s": "hold",
    "ddk_rate": "train",
    "ddk_irregularity": "train",
}


def check_limits(raw: dict[str, Any]) -> dict[str, Any]:
    """A therapist's limits, or ValueError naming the first one that is not allowed."""
    clean: dict[str, Any] = {}
    for name, (low, high) in BOUNDS.items():
        value = raw.get(name)
        if isinstance(value, bool) or not isinstance(value, int | float) or not low <= value <= high:
            raise ValueError(name)
        clean[name] = value if name.endswith("_db") else int(value)
    if clean["ceiling_db"] < clean["gain_db"] + 2:
        raise ValueError("ceiling_db")
    chosen = raw.get("pathways")
    if not isinstance(chosen, list) or not chosen or not set(chosen) <= set(PATHWAYS):
        raise ValueError("pathways")
    clean["pathways"] = [p for p in PATHWAYS if p in chosen]
    return clean


def usual(recordings: list[dict[str, Any]], measure: str, device: str, reading: str) -> float | None:
    """The person's usual value: the middle of their first check-ins on this microphone with this text.

    Just after a change of language there are none yet; then the earlier text has to do.
    """
    seen: dict[bool, dict[int, float]] = {True: {}, False: {}}
    for r in recordings:
        if r["kind"] == SOURCE[measure] and r["device"] == device and r["measured"].get(measure) is not None:
            seen[r["reading"] == reading][r["visit"]] = r["measured"][measure]  # the last try of a visit counts
    values = list((seen[True] or seen[False]).values())
    # the rehearsal visit serves only until there is something better
    return median(values[REHEARSAL:][:BASELINE] or values) if values else None


def next_level(visits: list[dict[str, Any]], recordings: list[dict[str, Any]], max_level: int) -> int:
    """Longer phrases after two good, comfortable visits; shorter ones after a hard one."""
    done = [v for v in visits if v["finished"]]
    if not done:
        return 1
    last = done[-1]
    level = min(last["level"], max_level)

    def share(visit) -> float | None:
        met = [r["met"] for r in recordings if r["visit"] == visit["id"] and r["kind"] == "loudness" and r["met"] is not None]
        return mean(met) if len(met) >= 3 else None

    now = share(last)
    if last["after"] != "fine" or (now is not None and now < 0.5):
        return max(1, level - 1)
    before = share(done[-2]) if len(done) > 1 and done[-2]["level"] == last["level"] and done[-2]["after"] == "fine" else None
    if now is not None and before is not None and min(now, before) >= 0.8:
        return min(max_level, level + 1)
    return level


def local_day(moment: str | datetime, utc_offset: int) -> date:
    """The calendar day where the person lives."""
    if isinstance(moment, str):
        moment = datetime.fromisoformat(moment)
    return (moment.astimezone(UTC) + timedelta(minutes=utc_offset)).date()


def used(visit: dict[str, Any]) -> bool:
    """A visit counts towards the day's limit once the voice was used, finished or not."""
    return bool(visit["finished"] or visit["recordings"])


def days_practised(visits: list[dict[str, Any]], utc_offset: int) -> int:
    return len({local_day(v["started"], utc_offset) for v in visits if used(v)})


def may_start(visits: list[dict[str, Any]], limits: dict[str, Any], utc_offset: int, now: datetime | None = None) -> str | None:
    """Why another visit has to wait, or None."""
    today = local_day(now or datetime.now(UTC), utc_offset)
    mine = [v for v in visits if local_day(v["started"], utc_offset) == today and used(v)]
    if any("pain" in (v["before"], v["after"]) for v in mine):
        return "rest_today"
    return "enough_today" if len(mine) >= limits["visits_per_day"] else None


def unfinished(visits: list[dict[str, Any]], now: datetime | None = None) -> dict[str, Any] | None:
    """A visit that a phone call or a flat battery cut short, still fresh enough to go on with."""
    if not visits or visits[-1]["finished"] or not visits[-1]["recordings"]:
        return None
    age = (now or datetime.now(UTC)) - datetime.fromisoformat(visits[-1]["started"])
    return visits[-1] if age < timedelta(hours=RESUME_HOURS) else None


def make_plan(content: dict[str, Any], limits: dict[str, Any], level: int, visit_number: int) -> list[dict[str, Any]]:
    """The steps of one visit.  The check-in is identical every time, so visits can be compared."""
    steps: list[dict[str, Any]] = [
        {"id": "hold", "kind": "hold", "task": "hold", "text": content["hold"], "check": True},
        {"id": "train", "kind": "train", "task": "train", "text": content["train"], "check": True},
        {"id": "reading", "kind": "reading", "task": "speech", "text": content["reading"], "check": True},
    ]
    pick = random.Random(visit_number)
    chosen = [p for p in limits["pathways"] if p != "conversation"]
    if chosen:
        each, extra = divmod(limits["tries"], len(chosen))
        for index, pathway in enumerate(chosen):
            count = each + (index < extra)
            pool = content["loudness"][str(level)] if pathway == "loudness" else content[pathway]
            for n, item in enumerate(pick.sample(pool, min(count, len(pool)))):
                steps.append({"id": f"{pathway}-{n + 1}", "kind": pathway, "task": "speech", **item})
    return steps


def judge(kind: str, values: dict[str, float | None], base: dict[str, float | None], limits: dict[str, Any], step: dict[str, Any]):
    """(met, feedback code) for one practice try.  ``None`` means it could not be judged."""
    if kind in ("loudness", "conversation"):
        now, usual_db = values.get("loudness_db"), base.get("loudness_db")
        if now is None or usual_db is None:
            return None, "not_measured"
        above = now - usual_db
        if above > limits["ceiling_db"]:
            return False, "too_strong"
        # conversation asks for half as much: it is meant to be sustainable
        wanted = limits["gain_db"] * (0.5 if kind == "conversation" else 1)
        return (True, "strong") if above >= wanted - 1 else (False, "softer")
    if kind == "pitch":
        now, usual_st = values.get("pitch_sd_st"), base.get("pitch_sd_st")
        if now is None or usual_st is None:
            return None, "not_measured"
        return (True, "lively") if now >= usual_st * 1.15 else (False, "flat")
    if kind == "pacing":
        if values.get("pauses") is None:
            return None, "not_measured"
        return (True, "breaths") if values["pauses"] >= step["text"].count("/") else (False, "rushed")
    return None, "done"


def clearly_softer(values: dict[str, float | None], base: dict[str, float | None]) -> bool:
    """Would somebody across the table ask to hear that again?

    People talk about 2 dB more softly or strongly from one moment to the next (bench/talk.py), so less than that is no reason.
    """
    now, usual_db = values.get("loudness_db"), base.get("loudness_db")
    return now is not None and usual_db is not None and now < usual_db - CLEARLY_SOFTER_DB


def felt_scale(difference_db: float) -> int:
    """The same four steps the person chooses from: softer, usual, a little stronger, much stronger."""
    return 1 if difference_db < -1.5 else 2 if difference_db < 1.5 else 3 if difference_db < 6 else 4


def cautions(points: list[dict[str, Any]], balance: dict[date, float], change, visits: list[dict[str, Any]], utc_offset: int) -> list[str]:
    """Ordinary reasons why the numbers could have moved without the speech having changed."""
    found = []
    first, last = points[REHEARSAL:][:BASELINE], points[REHEARSAL + BASELINE :][-BASELINE:]
    # medicine: were the two groups recorded at similar times after a dose?
    def lately(group):
        known = [p["medicine"] for p in group if p["medicine"] in ("under2", "2to4", "over4")]
        return sum(m == "under2" for m in known) / len(known) if len(known) >= 3 else None
    before, now = lately(first), lately(last)
    if before is not None and now is not None and abs(before - now) >= 0.5:
        found.append("medicine")
    # skipped days: people who practise only on good days look better than they are
    def share(group):
        span = (group[-1]["day"] - group[0]["day"]).days + 1
        return len(group) / span
    if len(last) >= 3 and share(first) > 0 and share(last) < 0.5 * share(first):
        found.append("fewer_days")
    # effort: a stronger voice also has a brighter balance; a closer phone does not (bench/distance.py)
    a = [balance[p["day"]] for p in first if p["day"] in balance]
    b = [balance[p["day"]] for p in last if p["day"] in balance]
    if change.difference and len(a) >= 3 and len(b) >= 3 and (mean(b) - mean(a)) / change.difference < 0.2:
        found.append("distance")
    return found


def by_day(checks: list[dict[str, Any]], measure: str, utc_offset: int, medicine: dict[int, str | None]) -> list[dict[str, Any]]:
    """One value per calendar day.  Two visits on one day share that day, so they are averaged."""
    visits: dict[int, dict[str, Any]] = {}
    for r in checks:
        if r["kind"] == SOURCE.get(measure, "reading") and r["measured"].get(measure) is not None:
            visits[r["visit"]] = r  # the last try of a visit counts
    days: dict[date, list[dict[str, Any]]] = {}
    for r in visits.values():
        days.setdefault(local_day(r["started"], utc_offset), []).append(r)
    return [{"day": d, "at": rs[-1]["started"], "value": mean(r["measured"][measure] for r in rs), "medicine": medicine.get(rs[-1]["visit"])}
            for d, rs in sorted(days.items())]


def main_series(checks: list[dict[str, Any]], utc_offset: int) -> tuple[str, str] | None:
    """The microphone and text with the most check-in days lately; the newest when they are equal."""
    if not checks:
        return None
    newest = local_day(checks[-1]["started"], utc_offset)
    days: dict[tuple[str, str], set[date]] = {}
    for r in checks:
        d = local_day(r["started"], utc_offset)
        if (newest - d).days <= 60:
            days.setdefault((r["device"], r["reading"]), set()).add(d)
    return max(days, key=lambda name: (len(days[name]), max(days[name])))


def progress(visits: list[dict[str, Any]], recordings: list[dict[str, Any]], utc_offset: int = 330, now: datetime | None = None) -> dict[str, Any]:
    """Everything the progress page and the therapist's page show."""
    checks = [r for r in recordings if r["kind"] in ("hold", "train", "reading")]
    device, reading = main_series(checks, utc_offset) or (None, "")
    # another phone and another text both move the numbers although the voice is the same
    mine = [r for r in checks if (r["device"], r["reading"]) == (device, reading)]
    medicine = {v["id"]: v["medicine"] for v in visits}
    today = local_day(now or datetime.now(UTC), utc_offset)
    balance = {p["day"]: p["value"] for p in by_day(mine, "balance_db", utc_offset, medicine)}
    measures = {}
    for name in LEAST:
        points = by_day(mine, name, utc_offset, medicine)
        change = assess(name, [p["value"] for p in points], [p["day"].toordinal() for p in points])
        shown = asdict(change)
        doubts = cautions(points, balance if name == MAIN else {}, change, visits, utc_offset) if change.recent is not None else []
        # a difference that has another ordinary explanation is not announced as a change
        shown["cautions"] = doubts
        if change.status in ("higher", "lower") and doubts:
            shown |= {"status": "unsure", "possible": change.status}
        shown["stale"] = bool(points) and (today - points[-1]["day"]).days > RECENT_DAYS
        measures[name] = {"series": [{"at": p["at"], "value": p["value"]} for p in points], **shown}

    base = usual(recordings, "loudness_db", device, reading) if device else None
    carry, feel, caught = [], [], []
    for visit in visits:
        its = [r for r in recordings if r["visit"] == visit["id"] and r["device"] == device]
        level = {k: [r["measured"]["loudness_db"] for r in its if r["kind"] == k and r["measured"].get("loudness_db") is not None]
                 for k in ("loudness", "conversation")}
        if level["loudness"] and level["conversation"] and base is not None:
            carry.append({"visit": visit["id"], "at": visit["started"], "practice": mean(level["loudness"]) - base,
                          "conversation": mean(level["conversation"]) - base})
        gaps = [abs(r["felt"] - felt_scale(r["measured"]["loudness_db"] - base)) for r in its
                if r["felt"] and r["measured"].get("loudness_db") is not None and base is not None]
        if gaps:
            feel.append({"visit": visit["id"], "at": visit["started"], "right": sum(g == 0 for g in gaps), "of": len(gaps)})
        words = [r for r in its if r["kind"] == "reading" and r["words"]]
        if words:
            caught.append({"visit": visit["id"], "at": visit["started"], "caught": words[-1]["caught"], "words": words[-1]["words"]})
    other = {local_day(r["started"], utc_offset) for r in checks if r["device"] != device}
    other_text = {local_day(r["started"], utc_offset) for r in checks if r["device"] == device and r["reading"] != reading}
    return {
        "visits": [{k: v[k] for k in ("id", "started", "finished", "before", "after", "medicine", "level")} for v in visits if used(v)],
        "measures": measures, "carry_over": carry, "self_judgement": feel, "words_caught": caught,
        "devices": len({r["device"] for r in checks}), "other_device_days": len(other), "other_text_days": len(other_text),
        "refused": sum(1 for r in recordings if set(r["problems"]) & REFUSED), "recordings": len(recordings),
    }


#: problems that cost the recording at least one number
REFUSED = set(PROBLEMS)
