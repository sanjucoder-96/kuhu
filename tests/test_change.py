"""The change rule and the ordinary explanations it is checked against."""
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from app import practice
from app.change import BASELINE, CLEAR, LEAST, assess, evidence
from app.samples import add_samples
from app.store import Store

FLAT = [-31.0, -30, -31, -29, -30, -30, -31, -29]  # the first one is the rehearsal


def test_nothing_is_said_before_there_is_enough():
    assert assess("loudness_db", []).status == "baseline"
    assert assess("loudness_db", FLAT[:7]).needed == 1
    waiting = assess("loudness_db", FLAT + [-20, -20])
    assert waiting.status == "steady" and waiting.needed == 1


def test_clear_changes_are_found_and_small_ones_are_not():
    assert assess("loudness_db", FLAT + [-29, -30, -29, -31, -30]).status == "steady"
    up = assess("loudness_db", FLAT + [-24, -23, -25, -24, -24])
    assert up.status == "higher" and up.difference == pytest.approx(6) and (up.usual_low, up.usual_high) == (-31, -29)
    assert assess("loudness_db", FLAT + [-37, -36, -38, -37, -37]).status == "lower"
    # certain, but too small to matter to anyone
    tiny = [-30 + 0.01 * (i % 2) for i in range(8)] + [-29.5 + 0.01 * (i % 2) for i in range(8)]
    assert evidence(tiny[1:]) > CLEAR and assess("loudness_db", tiny).status == "steady"


def test_a_more_variable_person_needs_a_bigger_change():
    wild = [-30, -36, -24, -33, -27, -30, -34, -26]
    assert assess("loudness_db", wild + [-24, -30, -21, -27, -24]).status == "steady"


def test_evidence_does_not_depend_on_the_unit_or_the_level():
    x = np.random.default_rng(0).normal(0, 2, 16)
    assert evidence(list(x)) == pytest.approx(evidence(list(x * 37 - 1000)), rel=1e-6)


def test_no_numbers_break_it():
    for name in LEAST:
        for values in ([1.0] * 12, [0.0] * 12, [1e9, -1e9] * 6, [1e-12] * 8 + [2e-12] * 6, [5.0] * 400):
            got = assess(name, values, list(range(0, 3 * len(values), 3)))
            assert got.evidence is not None and np.isfinite(got.evidence)


def spells(rng, days, alike, sd=2.0):
    """Days that resemble the day before."""
    z = rng.normal(size=days)
    for i in range(1, days):
        z[i] = alike * z[i - 1] + np.sqrt(1 - alike**2) * z[i]
    return list(-30 + sd * z)


def test_good_and_bad_spells_are_not_called_progress():
    """What v0.2 got wrong on real recordings: neighbouring values that move together."""
    rng = np.random.default_rng(6)
    told = [any(assess("loudness_db", x[:n]).status in ("higher", "lower") for n in range(11, 32)) for x in (spells(rng, 31, 0.6) for _ in range(200))]
    assert np.mean(told) <= 0.10


def test_days_far_apart_count_as_unrelated():
    """The same numbers are better evidence when weeks lie between them than on neighbouring days."""
    x = [0.4, -0.3, 0.2, 0.5, -0.4, 0.1, -0.2, 2.1, 2.4, 1.9, 2.2]
    assert evidence(x, days=[14 * i for i in range(11)]) > evidence(x, days=list(range(11))) == evidence(x)


def test_the_fast_benchmark_rule_is_the_app_rule():
    from bench.rules import kuhu

    v = np.random.default_rng(1).normal(size=(40, 16)) * 2
    v[:20, BASELINE:] += 4
    fast = kuhu(v)[:, -1]
    app = [evidence(list(row)) for row in v]
    assert all(f == 0 or abs(a / f - 1) < 1e-6 for a, f in zip(app, fast, strict=True))


def test_unchanged_people_are_rarely_told_they_changed():
    rng = np.random.default_rng(5)
    told = 0
    for _ in range(300):
        x = list(rng.normal(-30, rng.choice([1, 2, 4]), 22))
        told += any(assess("loudness_db", x[:n]).status in ("higher", "lower") for n in range(BASELINE + 4, 23))
    assert told / 300 <= 0.05  # the rule promises at most 0.20


def history(values, *, medicine=None, days=None, balance=None, per_day=1, device="mic", reading=""):
    store = Store(":memory:")
    person, _ = store.create_account("person", "A", "en")
    start = (datetime.now(UTC) - timedelta(days=(days[-1] if days else len(values)) + 1)).replace(hour=6, minute=30)  # noon in India, so that two visits are never on two sides of midnight
    for i, value in enumerate(values):
        when = (start + timedelta(days=days[i] if days else i // per_day, hours=i % per_day)).isoformat(timespec="seconds")
        visit = store.start_visit(person["id"], 1, "fine", medicine[i] if medicine else None,
                                  [{"id": "reading", "text": reading if isinstance(reading, str) else reading[i]}], started=when)
        measured = {"loudness_db": value} | ({"balance_db": balance[i]} if balance else {})
        store.add_recording(visit, step="reading", kind="reading", device=device if isinstance(device, str) else device[i], measured=measured, problems=[], made=when)
        store.finish_visit(visit, "fine", finished=when)
    return practice.progress(store.visits(person["id"]), store.recordings(person["id"]))["measures"]["loudness_db"], store


UP = FLAT + [-24, -23, -25, -24, -24, -23]


def test_medicine_timing_is_a_reason_for_doubt():
    known, _ = history(UP, medicine=["over4"] * 8 + ["under2"] * 6)
    assert known["status"] == "unsure" and known["cautions"] == ["medicine"] and known["possible"] == "higher"
    fair, _ = history(UP, medicine=["under2"] * 14)
    assert fair["status"] == "higher"


def test_skipping_days_is_a_reason_for_doubt():
    shown, _ = history(UP, days=[0, 1, 2, 3, 4, 5, 6, 7, 10, 14, 18, 22, 26, 30])
    assert shown["status"] == "unsure" and "fewer_days" in shown["cautions"]


def test_louder_without_more_effort_may_be_a_closer_phone():
    closer, _ = history(UP, balance=[-12 + 0.1 * (i % 3) for i in range(14)])
    assert closer["status"] == "unsure" and closer["cautions"] == ["distance"]
    stronger, _ = history(UP, balance=[-12.0] * 8 + [-9.0] * 6)
    assert stronger["status"] == "higher"


def test_two_visits_on_one_day_are_one_day():
    shown, _ = history([-30, -31] * 5, per_day=2)
    assert len(shown["series"]) == 5 and shown["series"][0]["value"] == -30.5


def test_old_results_are_marked_as_old():
    _, store = history(UP)
    later = datetime.now(UTC) + timedelta(days=60)
    data = practice.progress(store.visits(1), store.recordings(1), now=later)
    assert data["measures"]["loudness_db"]["stale"] is True


def test_two_phones_are_never_mixed():
    shown, store = history([-30, -10] * 6, device=["a", "b"] * 6)
    assert {p["value"] for p in shown["series"]} in ({-30}, {-10})
    assert practice.progress(store.visits(1), store.recordings(1))["other_device_days"] == 6


def test_two_texts_are_never_mixed():
    """Another language is another text.  Its numbers differ although the voice is the same."""
    shown, store = history(FLAT + [-24] * 5, reading=["one"] * 8 + ["two"] * 5)
    assert shown["status"] == "steady" and {p["value"] for p in shown["series"]} == set(FLAT)
    assert practice.progress(store.visits(1), store.recordings(1))["other_text_days"] == 5
    kept = store.recordings(1)
    assert practice.usual(kept, "loudness_db", "mic", "two") == -24
    assert practice.usual(kept, "loudness_db", "mic", "three") is not None  # until the new text has been read once


def test_the_simulated_people_show_every_answer():
    store = Store(":memory:")
    therapist, _ = store.create_account("therapist", "T", "en", enrolled=True)
    add_samples(store, therapist)
    got = [practice.progress(store.visits(p["id"]), store.recordings(p["id"]))["measures"]["loudness_db"]["status"] for p in store.people_of(therapist["id"])]
    assert got == ["higher", "steady", "baseline", "unsure"]
