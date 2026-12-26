"""Kuhu's loudness against the usual ways to measure it, when only the circumstances change.

    python -m bench.conventional

The voice is exactly as strong both times.  What differs is what happens around it: more pauses, a longer
silence at the end, a door, a fan.  Every decibel that a method reports is therefore an error.
Plain RMS and Praat's mean intensity average over the whole recording; Praat's upper quantile is a
common remedy.  This test was added after the held-out test had shown that plain RMS is the better
measure of a clean recording from start to end.
"""
import sys
import time

import numpy as np

from app import acoustics
from bench.common import DATA, RATE, active_rms, each, load, save, slice_noise, volunteers, with_room
from bench.recordings import Piece, held_out, pieces

CASES = ("pauses twice as long", "three more seconds of silence", "a door in a pause", "a fan, 20 dB below the voice", "a fan, 12 dB below the voice", "neighbours, 20 dB below the voice")
TOOLS = ("Kuhu", "Plain RMS", "Praat mean intensity", "Praat 90th percentile")


def tools(x):
    import parselmouth

    call, sound = parselmouth.praat.call, parselmouth.Sound(np.clip(x, -1, 1), RATE).to_intensity(75)
    return {"Kuhu": acoustics.measure(np.clip(x, -1, 1), task="speech", processing="off").values["loudness_db"], "Plain RMS": float(10 * np.log10(np.mean(x**2) + 1e-12)),
            "Praat mean intensity": call(sound, "Get mean", 0, 0, "energy"), "Praat 90th percentile": call(sound, "Get quantile", 0, 0, 0.9)}


def quiet_places(x):
    """Pauses of a quarter of a second or more, by level alone (from, to) in samples."""
    db = acoustics._power_db(x)
    quiet = db < np.percentile(db, 97) - 28
    return [(a * 160, b * 160) for a, b in acoustics._runs(quiet) if b - a >= 25 and a > 80 and b < len(db) - 160]


def changed(x, case, index):
    rng = np.random.default_rng(index)
    voice = active_rms(x)
    if case == "pauses twice as long":
        out, at = [], 0
        for a, b in quiet_places(x):
            out += [x[at:b], x[a:b][::-1]]  # the pause again, backwards, so that it joins without a click
            at = b
        return np.r_[(*out, x[at:])] if out else None
    if case.startswith("three more"):
        end = x[-int(1.2 * RATE) :]
        return np.r_[x, np.tile(np.r_[end[::-1], end], 2)[: 3 * RATE]]
    if case.startswith("a door"):
        places = quiet_places(x)
        files = sorted((DATA / "noise").glob("ShuttingDoor_*.wav"))
        if not places or not files:
            return None
        a, b = max(places, key=lambda p: p[1] - p[0])
        door = load(files[index % len(files)], None)
        top = int(np.abs(door).argmax())
        door = door[max(0, top - 800) : top + 4000]
        out = x.copy()
        door = door[: len(out) - a] * voice * 2 / (np.sqrt(np.mean(door**2)) + 1e-12)
        out[a : a + len(door)] += door
        return out
    kind, strength = ("AirConditioner" if "fan" in case else "Neighbor"), (12 if "12" in case else 20)
    files = sorted((DATA / "noise").glob(f"{kind}_*.wav"))
    if not files:
        return None
    noise = slice_noise(load(files[index % len(files)]), len(x), int(rng.integers(1 << 30)))
    return x + noise * voice * 10 ** (-strength / 20) / (np.sqrt(np.mean(noise**2)) + 1e-12)


def one(job):
    index, group, sound = job
    x = sound.load() if isinstance(sound, Piece) else with_room(load(sound, None), index)
    if np.abs(x).max() < 1e-3:
        return []
    x = x * 0.3 / np.abs(x).max()
    before, out = tools(x), []
    for case in CASES:
        y = changed(x, case, index)
        if y is not None:
            after = tools(y)
            out.append({"group": group, "case": case, **{t: None if before[t] is None or after[t] is None else after[t] - before[t] for t in TOOLS}})
    return out


def main():
    started = time.time()
    jobs = [("volunteers", f) for _, f in volunteers("test", 20)] + [("parkinson" if p.group == "parkinson" else "control", p) for p in pieces("mdvr", 3) if held_out("mdvr", p.speaker)]
    rows = [r for of in each(one, [(i, *job) for i, job in enumerate(jobs)]) for r in of]
    table = []
    for case in CASES:
        for tool in TOOLS:
            of = [r[tool] for r in rows if r["case"] == case]
            e = np.abs([v for v in of if v is not None])
            table.append({"case": case, "tool": tool, "n": len(of), "refused": round(1 - len(e) / len(of), 3), "median_error_db": round(float(np.median(e)), 2), "p95_error_db": round(float(np.percentile(e, 95)), 2),
                          "wrong_by_more_than_1_5_db": round(float((e > 1.5).sum() / len(of)), 3)})
            print(table[-1])
    save("conventional", "patients", f"{len(jobs)} recordings of volunteers and of people with and without Parkinson's (held-out speakers). The voice stays the same and only the circumstances change.", table, started=started,
         sets=("fleurs", "mdvr", "noise"), limits=["Pauses, doors and fans were added by computer.", "For a clean recording from start to end, plain RMS is closer to the calibrated level than Kuhu (see the held-out test)."])


if __name__ == "__main__":
    main(*sys.argv[1:])
