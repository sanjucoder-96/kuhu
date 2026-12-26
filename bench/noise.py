"""Do real rooms fool the measurements?  Real voices, real noises, and a loudness change we know.

Each volunteer's recording is mixed with a noise at a set strength, then again with the voice
6 dB softer.  A fair result is either the right answer or an honest refusal.  The number that
matters is the third one: a wrong value shown without any warning.

    python -m bench.noise          the results in the evidence page (held-out voices)
    python -m bench.noise tune     the voices the limits were chosen on
"""
import sys
import time

import numpy as np

from app import acoustics
from bench.common import DATA, RATE, active_rms, each, load, save, slice_noise, spread, volunteers, with_room
from bench.legacy import acoustics_v01, acoustics_v03

KINDS = {
    "Air conditioner": "AirConditioner", "Vacuum cleaner": "VacuumCleaner", "Copy machine": "CopyMachine", "Typing": "Typing",
    "Door shutting": "ShuttingDoor", "Munching": "Munching", "Neighbours talking": "Neighbor", "Crowd babble": "Babble",
    "Announcements": "AirportAnnouncements", "One other talker (TV)": None,
}
STRENGTH = (30, 20, 15, 10)
#: the measuring of today, that of v0.3 (before the check for other voices was rebuilt) and the first one
VERSIONS = {"new": "now", "v0.3": "v0.3", "old": "v0.1"}
#: beyond these a number would mislead someone
WRONG = {"loudness": 1.5, "pause_share": 0.05, "pitch_spread": 0.6}


def noise_for(kind: str, length: int, seed: int, others: list) -> np.ndarray:
    folder = KINDS[kind]
    if folder is None:
        path = others[seed % len(others)]
        x = load(path)
    else:
        files = sorted((DATA / "noise").glob(f"{folder}_*.wav"))
        x = load(files[seed % len(files)])
    return slice_noise(x, length, seed)


def measured(x):
    return {"new": acoustics.measure(x, task="speech", processing="off"), "v0.3": acoustics_v03.measure(x, task="speech", processing="off"),
            "old": acoustics_v01.measure(x, task="speech", processing_off=True)}


def one(job):
    """Every noise and strength for one person."""
    index, lang, path, others = job
    clean = with_room(load(path)[: 11 * RATE], index)
    truth, level, rows = measured(clean), active_rms(clean), []
    for k, kind in enumerate(KINDS):
        noise, other = (noise_for(kind, len(clean), index * 7 + k + s, others) for s in (1, 4))
        for strength in STRENGTH:
            gain = level * 10 ** (-strength / 20) / (np.sqrt(np.mean(noise**2)) + 1e-12)
            loud, soft = measured(clean + gain * noise), measured(clean * 10 ** (-6 / 20) + gain * other)
            row = {"kind": kind, "strength": strength, "lang": lang}
            for name in VERSIONS:
                a, b, t = loud[name].values, soft[name].values, truth[name].values
                both_known = a["loudness_db"] is not None and b["loudness_db"] is not None
                row[name] = {"loudness": a["loudness_db"] - b["loudness_db"] - 6 if both_known else None} | {
                    short: a[full] - t[full] if a[full] is not None and t[full] is not None else None
                    for short, full in (("pause_share", "pause_share"), ("pitch_spread", "pitch_sd_st"))}
            rows.append(row)
    return rows


def table(rows, name):
    out = []
    for kind in KINDS:
        for strength in STRENGTH:
            some = [r[name] for r in rows if r["kind"] == kind and r["strength"] == strength]
            line = {"noise": kind, "speech_above_noise_db": strength, "n": len(some)}
            for measure, limit in WRONG.items():
                errors = [s[measure] for s in some]
                known = [abs(e) for e in errors if e is not None]
                line[measure] = {
                    "right": round(sum(e <= limit for e in known) / len(some), 3),
                    "refused": round(sum(e is None for e in errors) / len(some), 3),
                    "wrong_unwarned": round(sum(e > limit for e in known) / len(some), 3),
                    "error": spread(errors),
                }
            out.append(line)
    return out


def main(part="test"):
    started = time.time()
    people = volunteers(part, 8 if part == "tune" else 12)
    others = [p for _, p in volunteers("tune" if part == "test" else "test", 20)]
    rows = sum(each(one, [(i, lang, path, others) for i, (lang, path) in enumerate(people)]), [])
    results = {name: table(rows, name) for name in VERSIONS}
    for name, title in reversed(VERSIONS.items()):
        print(f"\n{title}   wrong without a warning / refused, for loudness | pauses | pitch spread")
        for line in results[name]:
            print(f"{line['noise']:24}{line['speech_above_noise_db']:4} dB  " + "  | ".join(
                f"{line[m]['wrong_unwarned']:5.0%} /{line[m]['refused']:5.0%}" for m in WRONG))
        for m in WRONG:
            print(f"   {m:14} wrong without warning overall {np.mean([r[m]['wrong_unwarned'] for r in results[name]]):.1%}, refused {np.mean([r[m]['refused'] for r in results[name]]):.1%}")
    if part == "test":
        overall = {name: {m: {k: round(float(np.mean([r[m][k] for r in results[name]])), 4) for k in ("right", "refused", "wrong_unwarned")} for m in WRONG} for name in results}
        save("noise", "volunteers", f"{len(people)} volunteers reading in Hindi, Telugu and English, mixed with real noises; the true loudness change is 6 dB.",
             results["new"], started=started, overall=overall, before=results["old"], wrong_when=WRONG,
             sets=("fleurs", "noise"), limits=["Healthy volunteers, not people with Parkinson's or dysarthria.", "Noise was mixed in by computer. A person in a noisy room also raises their voice, which this does not capture."])


if __name__ == "__main__":
    main(*sys.argv[1:])
