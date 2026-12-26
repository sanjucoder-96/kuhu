"""Simulated people, so a therapist's screens can be tried without any real patient.

The numbers come from a random generator with the rules written below.  They describe
nobody, and every screen that shows them says so.
"""

from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta

from .practice import felt_scale
from .store import Store

#: name, language, loudness change by the last visit (dB), pitch change (semitones), visits,
#: how much the voice's balance moves with loudness (dB per dB; near 0 when only the phone moved)
PEOPLE = [
    ("Sample person A", "hi", 6.0, 0.9, 24, 0.5),
    ("Sample person B", "te", 0.0, 0.0, 21, 0.5),
    ("Sample person C", "en", 0.0, 0.0, 3, 0.5),
    ("Sample person D", "en", 6.0, 0.0, 24, 0.0),
]


def add_samples(store: Store, therapist: dict) -> None:
    rng = random.Random(7)
    for name, lang, *story in PEOPLE:
        person, _ = store.create_account("person", name, lang, simulated=True)
        store.share(person["id"], therapist["id"], 365)
        add_history(store, person["id"], rng, *story)


def add_history(store: Store, person: int, rng: random.Random, loud_gain: float, pitch_gain: float, count: int, tilt: float) -> None:
    for n in range(count):
        when = (datetime.now(UTC) - timedelta(days=(count - n) * 2, hours=rng.randint(0, 5))).isoformat(timespec="seconds")
        grown = min(1.0, max(0.0, (n - 7) / 7))
        visit = store.start_visit(person, 1 + n // 7, "fine", rng.choice(["under2", "2to4", None]), [], started=when)
        loud = -34 + loud_gain * grown + rng.gauss(0, 1.6)

        def add(kind, measured, problems=(), visit=visit, when=when, **more):
            store.add_recording(visit, step=kind, kind=kind, device="simulated", measured=measured,
                                problems=list(problems), made=when, **more)

        add("hold", {"loudness_db": loud + 5, "hold_s": 9 + 2 * grown * (loud_gain > 0) + rng.gauss(0, 1.5)})
        add("train", {"ddk_rate": 5.4 + rng.gauss(0, 0.3), "ddk_irregularity": 0.12 + rng.gauss(0, 0.02)})
        if n == 6:
            add("reading", {"loudness_db": None}, ["very_noisy"])
        else:
            add("reading", {"loudness_db": loud, "balance_db": -12 + tilt * loud_gain * grown + rng.gauss(0, 0.6), "pitch_sd_st": 1.7 + pitch_gain * grown + rng.gauss(0, 0.2),
                            "pause_share": 0.2 + rng.gauss(0, 0.03), "syllable_rate": 4.6 + rng.gauss(0, 0.25)})
        for _ in range(4):
            above = 4 + rng.gauss(0, 1.5)
            add("loudness", {"loudness_db": -34 + above}, met=above >= 3, felt=felt_scale(above + rng.gauss(0, max(0.5, 3 - n * 0.2))))
        add("conversation", {"loudness_db": -34 + 0.8 + 1.5 * grown + rng.gauss(0, 1)}, met=True)
        store.finish_visit(visit, "fine" if rng.random() > 0.1 else "tired", finished=when)
