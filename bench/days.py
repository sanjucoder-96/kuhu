"""How much do people differ from one real day to the next?

    python -m bench.fetch ucla && python -m bench.days

Published measurements (not sound) of 100 healthy speakers, each recorded on three different days in Los
Angeles (Lee, Keating and Kreiman 2019).  Kuhu's change rule needs to know how much ordinary days differ;
until now 2 dB was only an assumption.
"""
import csv
import sys
import time
from collections import defaultdict

import numpy as np

from bench.common import DATA, save

MEASURES = {"loudness": "Loudness (dB)", "pitch": "Middle pitch (semitones)", "melody": "Melody (semitones)"}


def day(energy, pitch):
    """The numbers of one day, by the definitions in app/acoustics.py as far as the published table allows."""
    strong = np.sort(energy)[int(0.7 * len(energy)) : int(0.95 * len(energy))].mean()
    semitones = 12 * np.log2(pitch / np.median(pitch))
    low, high = np.percentile(semitones, [10, 90])
    return {"loudness": 10 * np.log10(strong), "pitch": 12 * np.log2(np.median(pitch) / 100), "melody": (high - low) / 2.563}


def main():
    started = time.time()
    rows = []
    for group in ("Females", "Males"):
        path = DATA / "ucla" / f"{group}.txt"
        if not path.exists():
            raise SystemExit("No measurements found. Run: python -m bench.fetch ucla")
        frames = defaultdict(lambda: ([], []))
        with path.open(encoding="utf-8", errors="replace") as file:
            for r in csv.DictReader(file, delimiter="\t"):
                try:
                    energy, pitch = float(r["Energy"]), float(r["strF0"])
                except (TypeError, ValueError):
                    continue
                if energy > 0 and pitch > 50:
                    # VoiceSauce adds up the squares over five pitch periods (func_GetEnergy.m), so power is energy times pitch
                    frames[(r["Speaker"], r["Session"])][0].append(energy * pitch)
                    frames[(r["Speaker"], r["Session"])][1].append(pitch)
        people = defaultdict(list)
        for (speaker, _), (energy, pitch) in sorted(frames.items()):
            people[speaker].append(day(np.array(energy), np.array(pitch)))
        for key, label in MEASURES.items():
            each_one = np.array([np.std([d[key] for d in days], ddof=1) for days in people.values() if len(days) == 3])
            rng = np.random.default_rng(0)
            again = [np.sqrt(np.mean(rng.choice(each_one, len(each_one)) ** 2)) for _ in range(4000)]
            rows.append({"group": group, "measure": label, "people": len(each_one), "sd_between_days": round(float(np.sqrt(np.mean(each_one**2))), 2),
                         "interval_95": [round(float(v), 2) for v in np.percentile(again, [2.5, 97.5])], "middle_person": round(float(np.median(each_one)), 2), "p90_person": round(float(np.percentile(each_one, 90)), 2)})
            print(rows[-1])
    save("days", "volunteers", "100 healthy speakers, each recorded on three different days. Only published measurements were used, not the recordings.", rows, started=started, sets=("ucla",),
         limits=["Healthy people. Days may differ more in Parkinson's, for example with the time since a dose.", "Different sentences and whatever the microphone's position did on each day are part of the spread.",
                 "Three days are too few to tell how much one day resembles the next."])


if __name__ == "__main__":
    main(*sys.argv[1:])
