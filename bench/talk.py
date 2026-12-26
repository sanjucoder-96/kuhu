"""How often would the partner in a conversation ask somebody to say it again who could be heard perfectly well?

    python -m bench.fetch mdvr && python -m bench.talk
    python -m bench.talk tune       only the voices the new rule was chosen on; nothing is saved

MDVR-KCL has the same people reading aloud and talking freely on the same phone.  As in the app, the usual voice is
the middle of the reading, and every piece of talk is one turn of a conversation.  There is no silence among
these pieces, so every "Sorry, I couldn't hear you" is one too many; and in v0.3 that line came whenever the voice was
not at least 1 dB above the usual one.

The new rule was chosen on the speakers with odd numbers.  Only those with even numbers are a test of it.
"""
import sys
import time
from collections import defaultdict

import numpy as np

from app import acoustics, practice
from bench.common import each, save
from bench.legacy import acoustics_v03
from bench.recordings import held_out, pieces
from bench.rules import interval

LIMITS = practice.DEFAULT_LIMITS


def one(piece) -> dict:
    x = piece.load()
    row = {"speaker": piece.speaker, "group": piece.group, "task": piece.task}
    for version, engine in (("before", acoustics_v03), ("after", acoustics)):
        result = engine.measure(x, task="speech", processing="off")
        row[version] = {"db": result.values["loudness_db"], "claimed": "other_voice" in result.problems, "nothing_heard": "no_speech" in result.problems}
    return row


def asked_again(version: str, turn: dict, usual: float | None) -> bool:
    """The rule of each version.  v0.3 judged the talk like an exercise: half of the wished gain, less 1 dB."""
    if turn["nothing_heard"]:
        return True
    values, base = {"loudness_db": turn["db"]}, {"loudness_db": usual}
    if version == "before":
        return practice.judge("conversation", values, base, LIMITS, {})[1] == "softer"
    return practice.clearly_softer(values, base)


def main(part: str = "test") -> None:
    started = time.time()
    rows = each(one, [p for p in pieces("mdvr", 12) if part == "test" or not held_out("mdvr", p.speaker)])
    if not rows:
        raise SystemExit("No recordings are here. Run: python -m bench.fetch mdvr")
    people = defaultdict(lambda: defaultdict(list))
    for r in rows:
        people[(r["group"], r["speaker"])][r["task"]].append(r)
    table, steps = [], []
    for held, voices in ((True, "never used to choose a rule"), (False, "used to choose the new rule")):
        for group in ("parkinson", "control"):
            turns, met = {"before": [], "after": []}, {"before": 0, "after": 0}
            mine = [p for (g, s), p in people.items() if g == group and held_out("mdvr", s) == held and len(p["reading"]) >= 3 and p["talk"]]
            for p in mine:
                for version in turns:
                    known = [r[version]["db"] for r in p["reading"] if r[version]["db"] is not None]
                    usual = float(np.median(known[:7])) if known else None
                    said = [asked_again(version, r[version], usual) for r in p["talk"]]
                    turns[version] += said
                    met[version] += any(said)
                    if version == "after" and usual is not None:
                        steps += [r[version]["db"] - usual for r in p["talk"] if r[version]["db"] is not None]
            n = len(turns["after"])
            if not n:
                continue
            table.append({"voices": voices, "held_out": held, "group": group, "people": len(mine), "turns": n,
                          **{v: {"asked_again": sum(turns[v]), "share": round(sum(turns[v]) / n, 3), "people_asked": met[v], "people_interval_95": interval(met[v], len(mine))} for v in turns}})
            print(table[-1])
    print("talk against reading, dB:", np.round(np.percentile(steps, [5, 25, 50, 75, 95]), 1))
    if part != "test":
        return
    save("talk", "patients", "People with Parkinson's and controls in London, talking freely on a phone; each piece of about 14 seconds is taken for one turn of a conversation.",
         table, started=started, asks_when={"before": "less than 1 dB above the usual", "after": f"more than {practice.CLEARLY_SOFTER_DB:g} dB below the usual, or nothing heard"},
         talk_against_reading_db=dict(zip(("p5", "p25", "median", "p75", "p95"), np.round(np.percentile(steps, [5, 25, 50, 75, 95]), 2).tolist(), strict=True)), sets=("mdvr",),
         limits=["Nobody here was talking to Kuhu. How people answer a phone that speaks to them may differ.", "Whether a listener would have wished to hear a turn again was not judged by anyone.",
                 "The app asks at most once for each turn and twice in a conversation, so people met this less often than the shares say."])


if __name__ == "__main__":
    main(*sys.argv[1:])
