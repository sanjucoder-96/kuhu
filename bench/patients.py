"""The voices Kuhu is meant for: recordings of people with Parkinson's or dysarthria.

    python -m bench.fetch mdvr && python -m bench.patients mdvr

Three questions about the measuring, none about the people:
  1. How often is a number refused, and why, for people with and without a diagnosis?
  2. Does a known change (6 dB softer, in room noise) come out right on these voices too?
  3. How much do numbers move within one recording, when nothing about the person has changed?
     And does the change rule stay quiet when the pieces of one recording are given to it as if
     they were days, and speak up when the later ones are made louder?

Differences between the groups are printed for the reader, with their uncertainty.  They are not
a test for an illness, and Kuhu never uses them.
"""
import sys
import time
from collections import Counter, defaultdict

import numpy as np

from app import acoustics, change
from bench.common import DATA, active_rms, each, load, save, slice_noise
from bench.recordings import SETS, chosen, held_out, pieces

PER_PERSON = 6
MEASURES = ("loudness_db", "balance_db", "pitch_sd_st", "pause_share", "longest_pause_s")
NOISES = ("AirConditioner", "Neighbor", "Babble")


def one(job):
    index, piece = job
    x = piece.load()
    if np.abs(x).max() < 1e-4:
        return None
    result = acoustics.measure(x, task="speech", processing="off")
    row = {"group": piece.group, "speaker": piece.speaker, "task": piece.task, "source": piece.source, "problems": result.problems, "snr": result.speech_to_noise,
           **{m: result.values.get(m) for m in MEASURES}, "known": []}
    files = {kind: sorted((DATA / "noise").glob(f"{kind}_*.wav")) for kind in NOISES}
    if all(files.values()) and index % 2 == 0:
        level = active_rms(x)
        for kind in NOISES:
            noises = [slice_noise(load(files[kind][(index + k) % len(files[kind])]), len(x), index + k) for k in (0, 1)]
            for strength in (20, 12):
                gains = [level * 10 ** (-strength / 20) / (np.sqrt(np.mean(n**2)) + 1e-12) for n in noises]
                peak = max(1.0, 1.05 * np.abs(x + gains[0] * noises[0]).max())
                a = acoustics.measure((x + gains[0] * noises[0]) / peak, task="speech", processing="off").values["loudness_db"]
                b = acoustics.measure((x * 10 ** (-6 / 20) + gains[1] * noises[1]) / peak, task="speech", processing="off").values["loudness_db"]
                row["known"].append(None if a is None or b is None else a - b - 6)
    return row


def within(rows, measure):
    """Typical movement of a number inside one person's recording (pooled standard deviation)."""
    sittings = defaultdict(list)
    for r in rows:
        if r[measure] is not None:
            sittings[(r["speaker"], r["task"], r["source"])].append(r[measure])
    parts = [np.var(v, ddof=1) for v in sittings.values() if len(v) >= 3]
    if len(parts) < 3:
        return None
    each_one = np.sqrt(parts)
    return {"recordings": len(parts), "sd": round(float(np.sqrt(np.mean(parts))), 3), "middle": round(float(np.median(each_one)), 3), "p90": round(float(np.percentile(each_one, 90)), 3)}


def quick(piece):
    result = acoustics.measure(piece.load(), task="speech", processing="off")
    return piece, {m: result.values.get(m) for m in ("loudness_db", "pitch_sd_st", "pause_share")}


def as_days(name):
    """The change rule on real, uneven numbers: every piece of a long recording is one "day"."""
    long = defaultdict(list)
    for piece in pieces(name, 1000):
        long[(piece.group, piece.speaker, piece.task, piece.source)].append(piece)
    first = change.REHEARSAL + change.BASELINE
    enough = {k: v for k, v in long.items() if len(v) >= first + change.LATER}
    measured = defaultdict(list)
    for piece, values in each(quick, [p for v in enough.values() for p in v]):
        measured[(piece.group, piece.speaker, piece.task, piece.source)].append(values)
    out = []
    for measure, rise in (("loudness_db", 0), ("pitch_sd_st", 0), ("pause_share", 0), ("loudness_db", 5), ("loudness_db", 3)):
        said, days = [], []
        for days_of in measured.values():
            values = [v[measure] for v in days_of if v[measure] is not None]
            if len(values) < first + change.LATER:
                continue
            values = values[:first] + [v + rise for v in values[first:]]
            # asked again after every "day", as in the app
            said.append(any(change.assess(measure, values[:n]).status in ("higher", "lower") for n in range(first + change.LATER, len(values) + 1)))
            days.append(len(values))
        if said:
            out.append({"measure": measure, "true_change_db": rise, "recordings": len(said), "said_changed": int(sum(said)), "days_median": int(np.median(days)), "days_most": max(days)})
    return out


def between(rows, measure, task):
    """Middle value per speaker in each group, and how often a patient's is above a control's."""
    people = defaultdict(lambda: defaultdict(list))
    for r in rows:
        if r["task"] == task and r[measure] is not None:
            people["control" if r["group"] == "control" else "patient"][r["speaker"]].append(r[measure])
    a, b = (np.array([np.median(v) for v in people[g].values()]) for g in ("patient", "control"))
    if min(len(a), len(b)) < 5:
        return None
    above = lambda p, q: float(((p[:, None] > q).mean() + (p[:, None] >= q).mean()) / 2)  # noqa: E731
    rng = np.random.default_rng(0)
    again = [above(rng.choice(a, len(a)), rng.choice(b, len(b))) for _ in range(2000)]
    return {"measure": measure, "task": task, "patients": len(a), "controls": len(b), "patient_median": round(float(np.median(a)), 3), "control_median": round(float(np.median(b)), 3),
            "patient_above_control": round(above(a, b), 3), "interval_95": [round(float(v), 3) for v in np.percentile(again, [2.5, 97.5])]}


def main() -> None:
    # the Saarbruecken voices say one short sentence each, too little for these questions: they are in bench/alone.py
    names = chosen(sys.argv[1:], ("mdvr", "italian", "bengali", "torgo"))
    if not names:
        raise SystemExit("No recordings of patients are here. Run: python -m bench.fetch mdvr")
    for name in names:
        started = time.time()
        rows = [r for r in each(one, list(enumerate(pieces(name, PER_PERSON)))) if r]
        table = []
        for group in sorted({r["group"] for r in rows}, key=lambda g: (g == "control", g)):
            everyone = [r for r in rows if r["group"] == group]
            mine = [r for r in everyone if held_out(name, r["speaker"])]
            known = [e for r in mine for e in r["known"]]
            errors = np.abs([e for e in known if e is not None])
            table.append({
                "group": group, "speakers": len({r["speaker"] for r in mine}), "pieces": len(mine), "voice_above_room_db": round(float(np.median([r["snr"] for r in mine])), 1),
                "answered": {m: round(sum(r[m] is not None for r in mine) / len(mine), 3) for m in ("loudness_db", "pitch_sd_st", "pause_share")},
                "why_not": dict(Counter(p for r in mine for p in r["problems"]).most_common(6)),
                "known_change": {"n": len(known), "right": round(float((errors <= 1.5).sum()) / len(known), 3), "refused": round(1 - len(errors) / len(known), 3),
                                 "wrong_unwarned": round(float((errors > 1.5).sum()) / len(known), 3), "median_error_db": round(float(np.median(errors)), 2) if len(errors) else None} if known else None,
                "within_a_recording": {task: {m: within([r for r in everyone if r["task"] == task], m) for m in ("loudness_db", "pitch_sd_st", "pause_share")}
                                       for task in ("reading", "talk") if any(r["task"] == task for r in everyone)}})
            print(name, table[-1])
        differences = [d for task in ("reading", "talk") for m in ("pitch_sd_st", "pause_share", "longest_pause_s")
                       # the pauses of joined sentences were made by whoever pressed the button
                       if (m == "pitch_sd_st" or name != "torgo") and (d := between(rows, m, task))]
        for d in differences:
            print(name, d)
        pretend = as_days(name) if name == "mdvr" else []
        for d in pretend:
            print(name, d)
        save(f"patients-{name}", SETS[name].evidence, f"{SETS[name].title}: {SETS[name].about}", table, started=started, differences=differences, pieces_as_days=pretend,
             sets=(name,),
             limits=["Recordings made once, by other people, for another purpose. They cannot show change over time or any effect of practice.",
                     "Noise and the 6 dB change were added by computer.", "Group differences are described, not used: they are not a test for an illness.", *SETS[name].left_out])


if __name__ == "__main__":
    main()
