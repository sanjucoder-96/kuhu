"""The held-out test of v0.3: voices that Kuhu had never been given, questions fixed beforehand.

    python -m bench.fetch avid && python -m bench.heldout

The plan is docs/plans/2026-12-25-v0.3-held-out.md.  The change rule has stayed as it was, but in v0.4 the check for
other voices (app/voices.py) was made partly on these speakers: from then on this repeats the test and is no longer
the first look at new voices.  Three sentences make one value, as one check-in
does; a speaker's two sessions make a series of 16 values: one rehearsal, seven usual, eight later.
Later values stand in for later days.  They are not days: the second session begins at the first of them.
"""
import csv
import sys
import time
from collections import defaultdict

import numpy as np

from app import acoustics, change
from bench.common import DATA, each, load, save, slice_noise
from bench.recordings import SETS, Piece, pieces, recordings
from bench.rules import RULES, interval

EFFORTS = ("soft", "normal", "loud", "veryloud")
FIRST = change.REHEARSAL + change.BASELINE
MEASURES = ("loudness_db", "pitch_sd_st", "pause_share")
NOISES = ("AirConditioner", "Neighbor", "Babble")
#: what the later eight values are: name, sessions' efforts, decibels added by computer
SERIES = {
    "nothing changed": ("normal", "normal", 0), "normal to loud, by the speaker": ("normal", "loud", 0), "soft to normal, by the speaker": ("soft", "normal", 0),
    "5 dB added by computer": ("normal", "normal", 5), "3 dB added by computer": ("normal", "normal", 3),
}


# ------------------------------------------------------------------ measuring
def triple(speaker, session, effort, n):
    folder = DATA / "avid" / "SENT"
    files = [folder / f"{speaker}_s{session}_sen{i}_{effort}.wav" for i in range(3 * n + 1, 3 * n + 4)]
    files = [f for f in files if f.exists()]
    return Piece("volunteer", speaker, "reading", "en", f"{speaker} {session}", tuple((f, 0.0, None) for f in files)) if len(files) >= 2 else None


def one_value(job):
    piece, key = job
    result = acoustics.measure(piece.load(), task="speech", processing="off") if piece else None
    return key, {m: result.values[m] for m in MEASURES} if result else dict.fromkeys(MEASURES), result.problems if result else ["missing"]


def ever(values, measure="loudness_db"):
    """Does the app's own rule call a change at any check-in after the usual is known?  And at which."""
    for n in range(FIRST + change.LATER, len(values) + 1):
        if change.assess(measure, values[:n]).status in ("higher", "lower"):
            return n - FIRST
    return None


def rival(name, values):
    v = np.array(values[change.REHEARSAL :])[None]
    return bool(RULES[name].called(v).any()) if v.shape[1] >= change.BASELINE + change.LATER else False


# ------------------------------------------------------------------ loudness against the calibrated level
def praat_mean(x):
    import parselmouth

    return parselmouth.praat.call(parselmouth.Sound(x, 16000).to_intensity(100), "Get mean", 0, 0, "energy")


def levels_of(x):
    x = np.clip(x, -1, 1)
    r = acoustics.measure(x, task="speech", processing="off")
    return {"Kuhu": r.values["loudness_db"], "Plain RMS": float(10 * np.log10(np.mean(x**2) + 1e-12)), "Praat mean intensity": praat_mean(x)}


def paragraph(job):
    """One speaker, session and paragraph at all four efforts, clean and in the noise of one room."""
    index, speaker, session, which = job
    # with the recording's own room sound around it, as Kuhu's recorder keeps; every tool gets the same sound
    sounds = {e: Piece("volunteer", speaker, "reading", "en", "", ((f, 0.0, None),)).load() for e in EFFORTS if (f := DATA / "avid" / "PARA" / f"{speaker}_s{session}_{which}_{e}.wav").exists()}
    if "normal" not in sounds:
        return []
    voice = np.sqrt(np.mean(sounds["normal"] ** 2))
    out = []
    for room in ("clean", *((kind, snr) for kind in NOISES for snr in (20, 10) if which == "para1")):
        for effort, x in sounds.items():
            if room != "clean":
                files = sorted((DATA / "noise").glob(f"{room[0]}_*.wav"))
                noise = slice_noise(load(files[index % len(files)]), len(x), 10 * index + EFFORTS.index(effort))
                x = x + noise * voice * 10 ** (-room[1] / 20) / (np.sqrt(np.mean(noise**2)) + 1e-12)
            out.append({"key": (speaker, session, which), "effort": effort, "room": room if room == "clean" else f"{room[0]} {room[1]} dB", **levels_of(x)})
    return out


def true_levels(part):
    with (DATA / "avid" / f"{part}.csv").open(encoding="utf-8-sig") as file:
        return {tuple(r["Filename"].removesuffix(".wav").split("_")): {"Z": float(r["L_eqZF"]), "A": float(r["L_eqAF"])} for r in csv.DictReader(file)}


def errors(rows, truth, tool, rooms, weight="Z", where_kuhu_answers=False):
    """Change from normal effort as the tool sees it, minus the calibrated change."""
    if where_kuhu_answers:
        rows = [r for r in rows if r["Kuhu"] is not None]
    by = defaultdict(dict)
    for r in rows:
        if r["room"] in rooms:
            by[(r["key"], r["room"])][r["effort"]] = r[tool]
    out, asked = [], 0
    for ((speaker, session, which), _), of in by.items():
        for effort in ("soft", "loud", "veryloud"):
            name = (speaker, f"s{session}", which)
            if effort in of and "normal" in of and (*name, effort) in truth and (*name, "normal") in truth:
                asked += 1
                if of[effort] is not None and of.get("normal") is not None:
                    out.append(of[effort] - of["normal"] - (truth[(*name, effort)][weight] - truth[(*name, "normal")][weight]))
    e = np.abs(out)
    return {"tool": tool, "asked": asked, "refused": round(1 - len(e) / max(1, asked), 3), "median_error_db": round(float(np.median(e)), 2), "p95_error_db": round(float(np.percentile(e, 95)), 2),
            "wrong_by_more_than_2_db": round(float((e > 2).sum() / max(1, asked)), 3)}


# ------------------------------------------------------------------ the whole test
def summary(name, series, true_change):
    calls = [ever(v) for v in series]
    n, hits = len(calls), sum(c is not None for c in calls)
    return {"series": name, "true_change": true_change, "people": n, "called": hits, "share": round(hits / n, 3), "interval_95": interval(hits, n),
            "check_ins_until_called": float(np.median([c for c in calls if c is not None])) if hits else None,
            "rules": {rule: {"called": (k := sum(rival(rule, v) for v in series)), "share": round(k / n, 3), "interval_95": interval(k, n)} for rule in RULES}}


def torgo_series():
    """TORGO speakers with even numbers, one series for each sitting that is long enough."""
    mine = defaultdict(list)
    for p in pieces("torgo", 1000):
        if int(p.speaker[-1]) % 2 == 0:
            mine[(p.group, p.speaker, p.source)].append(p)
    jobs = [(p, (*key, i)) for key, of in mine.items() if len(of) >= FIRST + change.LATER for i, p in enumerate(of)]
    values = defaultdict(list)
    for key, got, _ in each(one_value, jobs):
        if got["loudness_db"] is not None:
            values[key[:3]].append(got["loudness_db"])
    return {k: v for k, v in values.items() if len(v) >= FIRST + change.LATER}


def main():
    started = time.time()
    speakers = sorted({r.speaker for r in recordings("avid")}, key=lambda s: int(s[2:]))
    if not speakers:
        raise SystemExit("No recordings found. Run: python -m bench.fetch avid")
    jobs = [(triple(s, session, effort, n), (s, session, effort, n)) for s in speakers for session, effort in ((1, "normal"), (2, "normal"), (2, "loud"), (1, "soft")) for n in range(8)]
    got, refused = {}, defaultdict(list)
    for key, values, problems in each(one_value, jobs):
        got[key] = values
        refused[key[2]].append(problems if values["loudness_db"] is None else [])
    table, missing = [], {}
    for name, (before, after, added) in SERIES.items():
        series = []
        for s in speakers:
            a = [got[(s, 1, before, n)]["loudness_db"] for n in range(8)]
            b = [got[(s, 2, after, n)]["loudness_db"] for n in range(8)]
            values = [v for v in a if v is not None] + [v + added for v in b if v is not None]
            # with values refused the usual would reach into the later ones: such a series cannot answer the question
            if None not in a and sum(v is not None for v in b) >= change.LATER:
                series.append(values)
        missing[name] = len(speakers) - len(series)
        table.append(summary(name, series, 0 if name == "nothing changed" else 1))
        if name == "nothing changed":  # the sessions were not equally loud: how much louder was the second for the people called?
            true = true_levels("SENT")

            def level(s, e, true=true):
                return np.mean([v["Z"] for k, v in true.items() if k[0] == s and k[1] == f"s{e}" and k[3] == "normal"])

            moved = {s: level(s, 2) - level(s, 1) for s in speakers}
            table[-1]["calibrated_shift_between_sessions_db"] = {"all_median": round(float(np.median(list(moved.values()))), 2), "all_largest": round(float(max(map(abs, moved.values()))), 2),
                                                                 "people_called": [round(float(moved[s]), 2) for s, v in zip(speakers, series, strict=True) if ever(v) is not None]}
            print(table[-1]["calibrated_shift_between_sessions_db"])
        print(table[-1]["series"], f"{table[-1]['called']} of {table[-1]['people']}", table[-1]["interval_95"], "left out", missing[name], {k: v["share"] for k, v in table[-1]["rules"].items()})
    others = []
    for measure in ("pitch_sd_st", "pause_share"):
        series = [[v for e, n in ((1, 0), (2, 0)) for i in range(8) if (v := got[(s, e, "normal", i)][measure]) is not None] for s in speakers]
        series = [v for v in series if len(v) == 16]
        hits = sum(ever(v, measure) is not None for v in series)
        others.append({"measure": measure, "people": len(series), "called": hits, "interval_95": interval(hits, len(series))})
        print(others[-1])
    # how large the speakers' own changes were, and how unlike the sessions are
    middle = lambda s, session, effort: np.median([v for n in range(8) if (v := got[(s, session, effort, n)]["loudness_db"]) is not None] or [np.nan])  # noqa: E731
    steps = {"session 2 minus session 1, both normal": [middle(s, 2, "normal") - middle(s, 1, "normal") for s in speakers],
             "loud minus normal": [middle(s, 2, "loud") - middle(s, 1, "normal") for s in speakers], "normal minus soft": [middle(s, 2, "normal") - middle(s, 1, "soft") for s in speakers]}
    sizes = {k: {"median": round(float(np.nanmedian(v)), 2), "p5": round(float(np.nanpercentile(v, 5)), 2), "p95": round(float(np.nanpercentile(v, 95)), 2), "sd": round(float(np.nanstd(v, ddof=1)), 2)} for k, v in steps.items()}
    print(sizes)

    truth = true_levels("PARA")
    rows = [r for of in each(paragraph, [(i, s, session, which) for i, (s, session, which) in enumerate((s, e, w) for s in speakers for e in (1, 2) for w in ("para1", "para2"))]) for r in of]
    noisy = sorted({r["room"] for r in rows} - {"clean"})
    loudness = [{"room": label, **errors(rows, truth, tool, rooms, w, only), "weighting": w, "only_where_kuhu_answers": only} for label, rooms, w, only in (
                    ("clean", ["clean"], "Z", False), ("clean", ["clean"], "A", False), ("in added noise", noisy, "Z", False), ("in added noise", noisy, "Z", True))
                for tool in ("Kuhu", "Plain RMS", "Praat mean intensity")]
    loudness += [{"room": room, **errors(rows, truth, tool, [room]), "weighting": "Z", "only_where_kuhu_answers": False} for room in noisy for tool in ("Kuhu", "Plain RMS", "Praat mean intensity")]
    for r in loudness:
        print(r)

    patients = []
    if "--academic" in sys.argv and any(recordings("torgo")):
        sittings = torgo_series()
        for added in (0, 5, 3):
            for group in ("dysarthria", "control"):
                of = [v[:FIRST] + [x + added for x in v[FIRST:]] for k, v in sittings.items() if k[0] == group]
                if of:
                    patients.append({"group": group, "speakers": len({k[1] for k in sittings if k[0] == group}), **summary(f"{added} dB added by computer" if added else "nothing changed", of, int(added > 0))})
                    print(patients[-1]["group"], patients[-1]["series"], patients[-1]["called"], "of", patients[-1]["people"], {k: v["share"] for k, v in patients[-1]["rules"].items()})
    save("heldout", "volunteers", f"{SETS['avid'].title}: {len(speakers)} healthy speakers who read softly, normally, loudly and very loudly in two sessions. When its change rule was made, Kuhu had never been given these voices, and the questions were written down first.",
         table, started=started, first_days=FIRST, left_out=missing, other_measures=others, step_sizes_db=sizes, loudness=loudness,
         why_refused={k: {"asked": len(v), "refused": sum(map(bool, v)), "reasons": {p: sum(p in x for x in v) for p in sorted({p for x in v for p in x})}} for k, v in refused.items()},
         rules={name: {"about": r.known_as, "first_days": r.base} for name, r in RULES.items()},
         sets=("avid",),
         limits=["Healthy people, English. Speaking louder on request is not the same as progress in therapy.", "The later values come from a second session, not from later days.",
                 "The voices were new to Kuhu in version 0.3. Version 0.4 repeats the test with the same rule, after its check for other voices had been made partly on them."])
    if patients:
        save("heldout-torgo", "patients", "TORGO, speakers with even numbers: sentences of one sitting, in a row, as if they were days.", patients, started=started, sets=("torgo",),
             limits=["Very few speakers, so the intervals are wide.", "Recorded in one sitting. The added decibels come from the computer.", *SETS["torgo"].left_out])


if __name__ == "__main__":
    main()
