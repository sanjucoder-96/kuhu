"""Speed of pa-ta-ka and length of a held sound, against made-up sounds whose truth is known.

The sounds are synthetic: bursts of breath followed by short vowels, with the uneven timing and
the background noise that real ones have.
"""
import time

import numpy as np

from app import acoustics
from bench.common import RATE, each, save

RATES, UNEVEN, PUFFS = (2, 3, 4, 5, 6, 7), (0.05, 0.15, 0.3), (-15, -6, 0, 4)


def vowel(seconds, pitch, rng):
    t = np.arange(int(seconds * RATE)) / RATE
    phase = 2 * np.pi * np.cumsum(pitch * (1 + 0.01 * np.sin(2 * np.pi * 5 * t))) / RATE
    x = sum(np.sin(k * phase + rng.uniform(0, 6)) * np.exp(-((k * pitch - 700) / 900) ** 2) for k in range(1, int(3500 / pitch)))
    return x / np.abs(x).max()


def train(rate, uneven, noise_db, puff_db, seed, seconds=6.0):
    """``puff_db``: strength of the consonant's burst of air against its vowel."""
    rng = np.random.default_rng(seed)
    x, at, onsets = np.zeros(int((seconds + 3) * RATE)), 0.8, []
    pitch = rng.uniform(95, 230)
    while at < seconds:
        gap = max(0.09, rng.normal(1 / rate, uneven / rate))
        burst, long = rng.normal(0, 0.3 * 0.35 * 10 ** (puff_db / 20), int(0.012 * RATE)), max(0.045, gap * 0.55)
        v = vowel(long, pitch * rng.uniform(0.96, 1.04), rng) * np.hanning(int(long * RATE) + 2)[1:-1] ** 0.4 * rng.uniform(0.6, 1)
        start = int(at * RATE)
        x[start : start + len(burst)] += burst
        v_at = start + len(burst) + int(0.01 * RATE)
        x[v_at : v_at + len(v)] += 0.3 * v[: len(x) - v_at]
        onsets.append(at)
        at += gap
    x += rng.normal(0, 0.3 * 0.35 * 10 ** (-noise_db / 20), len(x))
    gaps = np.diff(onsets)
    return x, 1 / gaps.mean(), gaps.std() / gaps.mean()


def one_train(job):
    x, rate, uneven = train(*job)
    got = acoustics.measure(x, task="train", processing="off").values
    return {"rate": job[0], "uneven": job[1], "noise": job[2], "puff": job[3], "rate_error": None if got["ddk_rate"] is None else (got["ddk_rate"] / rate - 1) * 100,
            "uneven_error": None if got.get("ddk_irregularity") is None else got["ddk_irregularity"] - uneven}


def one_hold(job):
    seconds, noise_db, seed = job
    rng = np.random.default_rng(seed)
    v = 0.3 * vowel(seconds, rng.uniform(95, 230), rng) * np.minimum(1, np.minimum(np.arange(int(seconds * RATE)), np.arange(int(seconds * RATE))[::-1]) / (0.05 * RATE))
    x = np.r_[np.zeros(RATE), v, np.zeros(2 * RATE)] + rng.normal(0, 0.3 * 0.35 * 10 ** (-noise_db / 20), len(v) + 3 * RATE)
    got = acoustics.measure(x, task="hold", processing="off").values["hold_s"]
    return {"noise": noise_db, "error": None if got is None else got - seconds}


def line(rows, name):
    known = [abs(r[name]) for r in rows if r[name] is not None]
    return {"n": len(rows), "refused": round(1 - len(known) / len(rows), 3), "median": round(float(np.median(known)), 3) if known else None, "p95": round(float(np.percentile(known, 95)), 3) if known else None}


def main() -> None:
    started = time.time()
    trains = each(one_train, [(rate, uneven, noise, puff, seed) for rate in RATES for uneven in UNEVEN for noise in (35, 20, 12) for puff in PUFFS for seed in range(6)])
    holds = each(one_hold, [(seconds, noise, seed) for seconds in (2, 5, 9, 14) for noise in (35, 20, 12) for seed in range(15)])
    rows = [{"measure": "Pa-ta-ka speed, error in %", "case": f"{rate} a second", **line([r for r in trains if r["rate"] == rate], "rate_error")} for rate in RATES]
    rows += [{"measure": "Pa-ta-ka speed, error in %", "case": f"timing {round(u * 100)}% uneven", **line([r for r in trains if r["uneven"] == u], "rate_error")} for u in UNEVEN]
    rows += [{"measure": "Pa-ta-ka speed, error in %", "case": f"puff of air {abs(p)} dB {'above' if p > 0 else 'below'} the vowel" if p else "puff of air as strong as the vowel",
              **line([r for r in trains if r["puff"] == p], "rate_error")} for p in PUFFS]
    rows += [{"measure": "Pa-ta-ka evenness, error", "case": f"timing {round(u * 100)}% uneven", **line([r for r in trains if r["uneven"] == u], "uneven_error")} for u in UNEVEN]
    rows += [{"measure": "Length of a held sound, error in s", "case": f"noise {n} dB below", **line([r for r in holds if r["noise"] == n], "error")} for n in (35, 20, 12)]
    for row in rows:
        print(row)
    save("timing", "synthetic", "Made-up syllable trains and held vowels whose speed and length are known.", rows, started=started,
         limits=["Synthetic sounds are cleaner and more regular than people. Slurred syllables that run together will be harder."])


if __name__ == "__main__":
    main()
