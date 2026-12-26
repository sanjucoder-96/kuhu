"""Visits, limits on practice, and what survives a bad connection."""
import threading
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from app import practice
from tests.conftest import quiet, room, spoken, tone


def test_practice_is_judged_against_own_usual(site):
    person = site.join()
    visit = person.visit()
    usual = person.check_in(visit)
    assert usual["feedback"] == "done" and usual["met"] is None and usual["usual"]["loudness_db"] is not None
    # default target 4 dB above usual, ceiling 9 dB above usual
    for gain, feedback, met in ((0, "softer", False), (5, "strong", True), (14, "too_strong", False)):
        r = person.record(visit, "loudness-1", spoken(level=0.05 * 10 ** (gain / 20))).json()
        assert (r["feedback"], r["met"]) == (feedback, met)
        assert r["above_usual_db"] == pytest.approx(gain, abs=0.5)


def test_another_microphone_is_never_compared(site):
    person = site.join()
    visit = person.visit()
    person.check_in(visit)
    r = person.record(visit, "loudness-1", spoken(level=0.2), device="headset").json()
    assert r["met"] is None and r["feedback"] == "not_measured" and r["above_usual_db"] is None


def test_processed_sound_still_counts_as_practice_but_has_no_loudness(site):
    person = site.join()
    r = person.record(person.visit(), "loudness-1", spoken(), processing="on").json()
    assert r["values"]["loudness_db"] is None and "processed" in r["problems"] and r["feedback"] == "not_measured"


def test_a_missing_number_says_why(site):
    person = site.join()
    visit = person.visit()
    person.check_in(visit)
    r = person.record(visit, "loudness-1", spoken(), processing="on").json()
    assert r["measured"] == "some" and r["withheld"] == {"loudness_db": "processed", "balance_db": "processed"}
    r = person.record(visit, "loudness-1", spoken()).json()
    assert r["measured"] == "all" and r["withheld"] == {} and r["problems"] == []


def test_weak_syllables_are_measured_and_bring_no_warning(site):
    """The voice of many people with Parkinson's fades within a sentence.  That is theirs, not somebody else's."""
    person = site.join()
    visit = person.visit()
    fading = room(np.r_[quiet(0.7), tone(1.4, 0.1), tone(0.4, 0.01), tone(1.1, 0.1), quiet(0.5), tone(1.2, 0.1), tone(0.5, 0.012), quiet(1)])
    r = person.record(visit, "reading", fading).json()
    assert r["problems"] == [] and r["feedback"] == "done" and r["values"]["pauses"] == 1


@pytest.mark.parametrize("sound", [room(quiet(3)), room(np.r_[quiet(0.7), tone(0.25), quiet(1)]), spoken(noise=0.05), spoken(level=0.05) + room(np.r_[tone(4.8, 0.02, 230)])])
def test_a_try_that_gave_no_number_at_all_is_asked_for_again(site, sound):
    person = site.join()
    visit = person.visit()
    person.check_in(visit)
    r = person.record(visit, "loudness-1", sound).json()
    assert r["measured"] == "none" and r["feedback"] == "again" and r["met"] is None and r["problems"]


def test_comfort_and_daily_limits(site):
    person = site.join()
    start = lambda comfort: person("POST", "/api/visits", json={"comfort": comfort})  # noqa: E731
    assert start("pain").json()["detail"] == "rest_today"
    full, short = start("fine").json(), start("tired").json()
    assert len(short["steps"]) < len(full["steps"])
    for visit in (full, short):
        person.check_in(visit)
        assert person.finish(visit).status_code == 200
    assert start("fine").json()["detail"] == "enough_today"


def test_leaving_a_visit_open_is_no_way_around_the_daily_limit(site):
    person = site.join()
    for _ in range(2):
        person.record(person.visit(), "hold", spoken())
    assert person("POST", "/api/visits", json={"comfort": "fine"}).json()["detail"] == "enough_today"
    assert person("GET", "/api/visits/next").json()["resume"] is not None


def test_pain_ends_practice_for_the_day(site):
    person = site.join()
    visit = person.visit()
    person.check_in(visit)
    person.finish(visit, "pain")
    assert person("POST", "/api/visits", json={"comfort": "fine"}).json()["detail"] == "rest_today"
    assert person("GET", "/api/visits/next").json()["wait"] == "rest_today"


def test_one_step_cannot_be_repeated_without_end(site):
    person = site.join()
    visit = person.visit()
    left = [person.record(visit, "loudness-1", spoken()).json()["more_tries"] for _ in range(3)]
    assert left == [2, 1, 0]
    assert person.record(visit, "loudness-1", spoken()).json()["detail"] == "enough_tries"


def test_the_day_is_the_persons_own_day():
    limits = {"visits_per_day": 1}
    # 20:00 UTC on the 1st is 01:30 on the 2nd in India
    visit = {"started": "2026-12-01T17:00:00+00:00", "finished": "x", "recordings": 1, "before": "fine", "after": "fine"}
    late = datetime(2026, 12, 1, 20, 0, tzinfo=UTC)
    assert practice.may_start([visit], limits, 330, late) is None
    assert practice.may_start([visit], limits, 0, late) == "enough_today"


def test_the_same_take_sent_twice_counts_once(site):
    person = site.join()
    visit = person.visit()
    first = person.record(visit, "loudness-1", spoken(), take="same-take-1").json()
    again = person.record(visit, "loudness-1", spoken(), take="same-take-1").json()
    assert first == again and len(site.store.recordings(1)) == 1


def test_two_copies_at_the_same_moment_count_once(site):
    person = site.join()
    visit = person.visit()
    codes = []
    # separate threads, as two connections from one phone would be
    work = lambda: codes.append(person.record(visit, "loudness-1", spoken(), take="racing-take").status_code)  # noqa: E731
    threads = [threading.Thread(target=work) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(site.store.recordings(1)) == 1 and set(codes) == {201}


def test_an_interrupted_visit_goes_on_where_it_stopped(site):
    person = site.join()
    visit = person.visit()
    person.record(visit, "hold", spoken())
    assert person("GET", "/api/visits/next").json() == {"wait": None, "resume": visit["id"], "days": 1}
    back = person("POST", f"/api/visits/{visit['id']}/resume").json()
    assert back["done"] == ["hold"] and back["steps"] == visit["steps"] and back["first"] is True
    site.store._db.execute("UPDATE visit SET started = ?", ((datetime.now(UTC) - timedelta(hours=4)).isoformat(timespec="seconds"),))
    assert person("GET", "/api/visits/next").json()["resume"] is None
    assert person("POST", f"/api/visits/{visit['id']}/resume").status_code == 409


def test_finishing_twice_is_harmless(site):
    person = site.join()
    visit = person.visit()
    person.check_in(visit)
    assert person.finish(visit, "tired").json() == person.finish(visit, "fine").json()
    assert site.store.visit(visit["id"])["after"] == "tired"
    assert person.record(visit, "hold", spoken()).status_code == 409


def test_bad_uploads(site):
    person = site.join()
    visit = person.visit()
    assert person.record(visit, "hold", quiet(61)).status_code in (413, 422)
    path, params = f"/api/visits/{visit['id']}/recordings", {"step": "hold", "take": "take-abcdefg"}
    send = lambda data, **p: person("POST", path, params=params | p, content=data, headers={"Content-Type": "audio/wav"}).status_code  # noqa: E731
    assert send(b"junk") == 422 and send(b"") == 422
    assert send(b"junk", take="x") == 422 and send(b"junk", processing="maybe") == 422
    assert send(b"junk", step="nope") == 404


def test_self_judgement_is_kept_once(site):
    person, other = site.join(), site.join(name="B")
    visit = person.visit()
    person.check_in(visit)
    r = person.record(visit, "loudness-1", spoken(level=0.09)).json()
    path = f"/api/recordings/{r['id']}/felt"
    assert other("PUT", path, json={"felt": 3}).status_code == 404
    assert person("PUT", path, json={"felt": r["felt_truth"]}).status_code == 204
    assert person("PUT", path, json={"felt": 1}).status_code == 404
    assert person("GET", "/api/progress").json()["self_judgement"][0]["right"] == 1


def test_a_person_never_sees_weak_hints(site):
    person = site.join()
    person.check_in(person.visit())
    for measure in person("GET", "/api/progress").json()["measures"].values():
        assert "possible" not in measure and "evidence" not in measure


def test_levels_move_slowly_and_drop_after_a_hard_visit():
    def history(*visits):
        vs = [{"id": i, "finished": "x", "level": lv, "after": after} for i, (lv, _, after) in enumerate(visits)]
        rs = [{"visit": i, "kind": "loudness", "met": m} for i, (_, met, _) in enumerate(visits) for m in met]
        return practice.next_level(vs, rs, 4)

    good, bad = [1, 1, 1, 1], [0, 0, 0, 1]
    assert practice.next_level([], [], 4) == 1
    assert history((2, good, "fine")) == 2
    assert history((2, good, "fine"), (2, good, "fine")) == 3
    assert history((2, good, "fine"), (2, good, "tired")) == 1
    assert history((3, bad, "fine")) == 2
    assert history((4, good, "fine"), (4, good, "fine")) == 4


def test_the_hold_task_is_measured(site):
    person = site.join()
    r = person.record(person.visit(), "hold", room(np.r_[quiet(0.7), tone(4), quiet(1.2)])).json()
    assert r["values"]["hold_s"] == pytest.approx(4, abs=0.15)
