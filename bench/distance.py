"""What happens when the phone is closer or further away than last time?

A simulated living room (image-source method) places the phone at several distances from the
mouth.  The voice never changes, so any change in the numbers is a mistake.  Loudness must
move with distance: that is physics, and it is the easiest way to be fooled about progress.
The question is whether the voice's spectral balance stays put, so that the two can be compared.

    python -m bench.distance
"""
import sys
import time

import numpy as np

from app.acoustics import measure
from bench.common import RATE, each, load, save, spread, volunteers, with_room

DISTANCES = (0.15, 0.2, 0.3, 0.4, 0.6, 1.0)
USUAL = 0.3
ROOMS = {"small bedroom": ([3.0, 3.2, 2.7], 0.35), "living room": ([5.0, 4.0, 2.9], 0.5), "tiled kitchen": ([3.2, 2.8, 2.8], 0.8)}


def responses(room):
    """One impulse response per distance.  Direct sound keeps its true level."""
    import pyroomacoustics as pra

    size, rt60 = ROOMS[room]
    absorption, order = pra.inverse_sabine(rt60, size)
    out = {}
    for d in DISTANCES:
        box = pra.ShoeBox(size, fs=RATE, materials=pra.Material(absorption), max_order=min(order, 22))
        mouth = [size[0] * 0.45, size[1] * 0.4, 1.2]
        box.add_source(mouth)
        box.add_microphone([mouth[0] + d * 0.94, mouth[1], mouth[2] - d * 0.34])
        box.compute_rir()
        out[d] = box.rir[0][0]
    return out


def one(job):
    index, path, room, rirs, noise = job
    from scipy.signal import fftconvolve

    voice = load(path)[: 11 * RATE]
    rows, usual = [], None
    for d in (USUAL, *[v for v in DISTANCES if v != USUAL]):
        x = with_room(fftconvolve(voice, rirs[d])[: len(voice)] * USUAL, index)
        x = x + np.random.default_rng(index).normal(0, noise, len(x))
        v = measure(np.clip(x, -1, 1), task="speech", processing="off").values
        if d == USUAL:
            usual = v
            continue
        rows.append({"room": room, "distance": d} | {
            m: v[m] - usual[m] if v[m] is not None and usual[m] is not None else None
            for m in ("loudness_db", "balance_db", "pitch_sd_st", "pause_share")})
    return rows


def main():
    started = time.time()
    people = volunteers("test", 12)
    jobs = []
    for room in ROOMS:
        rirs = responses(room)
        jobs += [(i, path, room, rirs, 10 ** (-72 / 20)) for i, (_, path) in enumerate(people)]
    rows = sum(each(one, jobs), [])
    out = []
    for d in sorted({r["distance"] for r in rows}):
        some = [r for r in rows if r["distance"] == d]
        line = {"distance_m": d, "n": len(some), "expected_loudness_db": round(20 * np.log10(USUAL / d), 2)}
        for m in ("loudness_db", "balance_db", "pitch_sd_st", "pause_share"):
            known = [r[m] for r in some if r[m] is not None]
            line[m] = {"mean": round(float(np.mean(known)), 3) if known else None, "refused": round(1 - len(known) / len(some), 3), **spread(known)}
        out.append(line)
        print(f"{d:.2f} m  loudness {line['loudness_db']['mean']:+5.1f} dB (physics {line['expected_loudness_db']:+5.1f})   "
              f"balance {line['balance_db']['mean']:+5.2f} dB, worst {line['balance_db']['worst']:.2f}   "
              f"pitch spread worst {line['pitch_sd_st']['worst']:.2f} st   pauses worst {line['pause_share'].get('worst')}  refused {line['pause_share']['refused']}")
    save("distance", "volunteers", f"{len(people)} volunteers' recordings placed in 3 simulated rooms; the phone's usual place is {USUAL} m from the mouth.", out, started=started,
         sets=("fleurs",), limits=["Rooms are simulated. A mouth is more directional than the point source used here.", "The voice itself never changes in this test."])


if __name__ == "__main__":
    main(*sys.argv[1:])
