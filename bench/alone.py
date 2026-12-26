"""One person alone: how often does Kuhu hear somebody else who is not there, and what does that cost them?

    python -m bench.fetch svd2 emozionalmente2 subesco hesd && python -m bench.alone
    python -m bench.alone torgo --academic

Only one person speaks in these recordings, and nobody changed them by computer.  So every "another voice" is
false, and every number that is withheld for that reason is lost for nothing.  Nothing in Kuhu was chosen on them:

  svd2             people with a weak voice, and healthy ones: a sentence, a row of vowels
  emozionalmente2  sentences said in seven moods, from sad to angry, at home; one at a time and several in a row
  subesco          twenty professional actors, seven moods
  hesd             eight older speakers, calm, happy, anxious, sad, irritated and asking for help
  torgo            people with dysarthria reading sentences (academic use only)

The check for other voices was rebuilt on the next three, after its first version had failed on them.  They are kept
in the table, marked as seen:

  svd              people with dysarthria or another disorder of the voice, and healthy ones: a sentence, a row of vowels
  emozionalmente   other actors, seven moods
  avid             the same person reading softly, normally, loudly and very loudly in a row

In two more sets an examiner or a relative can be heard at times.  A warning there may be right, so those
rows are a description and no error rate:  mdvr (speakers with even numbers) and bengali.

"Before" is Kuhu v0.3, whose measuring is kept in bench/legacy.
"""
import sys
import time
from collections import Counter, defaultdict

import numpy as np

from app import acoustics
from bench.common import each, save
from bench.legacy import acoustics_v03
from bench.recordings import SETS, Piece, chosen, held_out, pieces, recordings
from bench.rules import interval

#: the numbers people see, and how far one may move between two versions of Kuhu before it matters (lines of bench/noise.py)
MATTERS = {"loudness_db": 1.5, "pitch_sd_st": 0.6, "pause_share": 0.05}
NEW, SEEN, NOT_ALONE = ("svd2", "emozionalmente2", "subesco", "hesd", "torgo"), ("svd", "emozionalmente", "avid"), ("mdvr", "bengali")
PER_PERSON = 6
#: rows of moods for each person: more where there are few people
ROWS = {"subesco": 8, "hesd": 8}


def in_a_row(files, group="volunteer", task="reading", lang="", source="") -> Piece:
    return Piece(group, files[0].speaker, task, lang or files[0].lang, source or str(files[0].path), tuple((r.path, 0.0, None) for r in files))


def moods(rng, files: list, rows: int) -> list[tuple[str, Piece]]:
    """Rows of five sentences for each actor, every sentence in another mood."""
    by_mood = defaultdict(list)
    for r in files:
        by_mood[r.path.stem.split("_")[0]].append(r)
    out = []
    for _ in range(rows):
        some = [by_mood[m] for m in rng.permutation(sorted(by_mood))[:5]]
        if len(some) == 5:
            out.append(("five moods in a row", in_a_row([s[rng.integers(len(s))] for s in some])))
    return out


def efforts(rng, files: list) -> list[tuple[str, Piece]]:
    """For each session: normal sentences with one soft one among them, and all four strengths in a row."""
    out = []
    for session in ("s1", "s2"):
        mine = defaultdict(list)
        for r in files:
            _, when, sentence, effort = r.path.stem.split("_")
            if when == session and sentence.startswith("sen"):
                mine[effort].append(r)
        if len(mine) < 4:
            continue
        pick = {effort: [some[i] for i in rng.choice(len(some), 5, replace=False)] for effort, some in sorted(mine.items())}
        out.append(("one soft sentence among normal ones", in_a_row([*pick["normal"][:2], pick["soft"][0], *pick["normal"][2:4]])))
        four = [pick["soft"][1], pick["normal"][4], pick["loud"][0], pick["veryloud"][0]]
        out.append(("soft, normal, loud and very loud", in_a_row([four[i] for i in rng.permutation(4)])))
    return out


def material(name: str) -> list[tuple[str, Piece]]:
    if name in ("torgo", *NOT_ALONE):
        return [("sentences in a row" if name == "torgo" else p.task, p) for p in pieces(name, PER_PERSON) if held_out(name, p.speaker)]
    out, people = [], defaultdict(list)
    for r in recordings(name):
        people[r.speaker].append(r)
        if name.startswith("svd"):
            out.append(("one sentence" if r.task == "phrase" else "a row of vowels", in_a_row([r], r.group, r.task)))
        elif name != "avid":
            out.append(("one sentence", in_a_row([r])))
    for number, (_, files) in enumerate(sorted(people.items())):
        rng = np.random.default_rng(number)
        out += efforts(rng, files) if name == "avid" else moods(rng, files, ROWS.get(name, 2)) if not name.startswith("svd") else []
    return out


def one(job) -> dict | None:
    name, what, piece = job
    x = piece.load()
    if np.abs(x).max() < 1e-4:
        return None
    row = {"set": name, "what": what, "group": piece.group, "speaker": piece.speaker}
    for version, engine in (("before", acoustics_v03), ("after", acoustics)):
        result = engine.measure(x, task="speech", processing="off")
        row[version] = {"claimed": "other_voice" in result.problems, "unclear": "unclear_voice" in result.problems, "problems": result.problems, "values": {m: result.values.get(m) for m in MATTERS}}
    return row


def line(rows: list[dict]) -> dict:
    """Recordings of one person resemble each other, so the interval is for people: how many met the warning at least once."""
    people = defaultdict(list)
    for r in rows:
        people[r["set"], r["speaker"]].append(r)
    out = {"recordings": len(rows), "people": len(people)}
    for version in ("before", "after"):
        met = sum(any(r[version]["claimed"] for r in mine) for mine in people.values())
        lost = sum(any(r[version]["claimed"] or r[version]["unclear"] for r in mine) for mine in people.values())
        out[version] = {
            "another_voice_claimed": sum(r[version]["claimed"] for r in rows), "called_unclear": sum(r[version]["unclear"] for r in rows),
            "people_told_of_another_voice": met, "told_interval_95": interval(met, len(people)),
            "people_who_lost_a_number": lost, "lost_interval_95": interval(lost, len(people)),
            "not_measured": {m: round(sum(r[version]["values"][m] is None for r in rows) / len(rows), 3) for m in MATTERS},
            "why_not": dict(Counter(p for r in rows for p in r[version]["problems"]).most_common(6)),
        }
    both = {m: [abs(r["after"]["values"][m] - r["before"]["values"][m]) for r in rows if None not in (r["after"]["values"][m], r["before"]["values"][m])] for m in MATTERS}
    out["same_recording_two_versions"] = {m: {"n": len(d), "moved": sum(v > MATTERS[m] for v in d), "p95": round(float(np.percentile(d, 95)), 3) if d else None} for m, d in both.items()}
    return out


def table(rows: list[dict]) -> list[dict]:
    return [{"set": s, "group": g, "what": w, "alone": s not in NOT_ALONE, "seen_before": s in SEEN} | line([r for r in rows if (r["set"], r["group"], r["what"]) == (s, g, w)])
            for s, g, w in dict.fromkeys((r["set"], r["group"], r["what"]) for r in rows)]


def show(lines: list[dict]) -> None:
    print(f"{'':78}{'another voice claimed':>24}  unclear   lost a number to it (people)   not measured: loudness, melody, pauses")
    for r in lines:
        a, b, n, k = r["before"], r["after"], r["recordings"], r["people"]
        missing = "  ".join(f"{a['not_measured'][m]:4.0%} -> {b['not_measured'][m]:4.0%}" for m in MATTERS)
        print(f"{r['set']:16}{r['group']:15}{r['what']:37}{n:5}, {k:3}  {a['another_voice_claimed'] / n:8.1%} -> {b['another_voice_claimed'] / n:6.1%} {b['called_unclear'] / n:9.1%}   {a['people_who_lost_a_number']:4} -> {b['people_who_lost_a_number']:3} of {k:3}          {missing}")


def main() -> None:
    names = chosen(sys.argv[1:], (*NEW, *SEEN, *NOT_ALONE))
    if not names:
        raise SystemExit("No recordings are here. Run: python -m bench.fetch svd2 emozionalmente2 subesco hesd")
    for kind in (False, True):
        some = [n for n in names if SETS[n].restricted == kind]
        if not some:
            continue
        started = time.time()
        rows = [r for r in each(one, [(name, what, piece) for name in some for what, piece in material(name)]) if r]
        lines = table(rows)
        show(lines)
        overall = {}
        for sort, sets in {"new voices": NEW, "voices the rule was made on": SEEN}.items():
            for kind, whole in {"changing on the way": False, "single sentences": True}.items():
                if mine := [r for r in rows if r["set"] in sets and (r["what"] == "one sentence") == whole]:
                    overall[f"{sort}, {kind}"] = line(mine)
        for sort, found in overall.items():
            print(f"\n{sort}, {found['recordings']} recordings of {found['people']} people")
            for version in ("before", "after"):
                v, n = found[version], found["recordings"]
                print(f"   {version:7} told of another voice {v['another_voice_claimed'] / n:6.2%} of recordings, {v['people_told_of_another_voice']} people; lost a number {(v['another_voice_claimed'] + v['called_unclear']) / n:6.2%}, {v['people_who_lost_a_number']} people")
        people = len({(r["set"], r["speaker"]) for r in rows})
        save("alone", "patients", f"{len(rows)} recordings of {people} people, with and without a disorder of speech or voice, exactly as they were recorded.",
             lines, started=started, overall=overall, moved_when=MATTERS, sets=tuple(some),
             limits=["Recorded by other people for another purpose, mostly with better microphones than a phone's, and in quieter rooms than a kitchen.",
                     "Most of these recordings are shorter than an exercise in Kuhu, and the rows were put together from single sentences.",
                     *(["The rows marked as seen were used to choose the rule; only the others test it."] if set(some) & set(SEEN) else []),
                     *(["In the London and Bengali recordings somebody else can be heard at times, so a warning there may be right."] if set(some) & set(NOT_ALONE) else [])])


if __name__ == "__main__":
    main()
