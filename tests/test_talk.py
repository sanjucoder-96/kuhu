"""Conversation: turns, thinking ahead, permission, and what the partner may say."""
import json
import re
import threading
import time

import numpy as np
import pytest

from app import acoustics, partner, words
from app.sarvam import SarvamError
from tests.conftest import RATE, quiet, room, spoken, tone, wav, whisper

GOOD = spoken(level=0.08)
SOFT = spoken(level=0.03)


def ready(site, **more):
    person = site.join(**more)
    visit = person.visit()
    person.check_in(visit)
    return person, visit


@pytest.mark.parametrize("lang", ["en", "hi", "te"])
def test_works_offline_to_the_end(site, lang):
    person, visit = ready(site, lang=lang)
    assert person.begin(visit)["live"] is False
    turns = [person.turn(visit, GOOD, n).json() for n in range(4)]
    assert [t["finished"] for t in turns] == [False, False, False, True] and not any(t["live"] for t in turns)
    assert [t["say"] for t in turns] == words.content(lang)["scenes"][0]["lines"][1:]
    assert person.turn(visit, GOOD, 4).status_code == 409


def test_partner_asks_again_only_once_and_only_for_a_soft_voice(site):
    person, visit = ready(site)
    person.begin(visit)
    got = [person.turn(visit, SOFT, n).json() for n in (0, 0, 1, 1, 2, 3)]
    assert [t["again"] for t in got] == ["soft", None, "soft", None, None, None]
    assert [t["not_heard"] for t in got] == [True, False, True, False, False, False]
    assert got[0]["say"] == words.content("en")["say_stronger"]  # it was heard, so nobody says that it was not
    assert got[-1]["finished"]


@pytest.mark.parametrize("level", [0.055, 0.05, 0.04])
def test_talking_as_usual_is_no_reason_to_ask_again(site, level):
    """People talk a little more softly or strongly from one moment to the next; the check-in was at 0.05."""
    person, visit = ready(site)
    person.begin(visit)
    turn = person.turn(visit, spoken(level=level)).json()
    assert turn["again"] is None and turn["turn"] == 1 and turn["measured"] == "all"


SAID = np.r_[quiet(0.7), tone(1.4, 0.08), quiet(1.2), tone(1.2, 0.08), quiet(2)]


def _with(extra, at):
    x = SAID.copy()
    x[int(at * RATE) :][: len(extra)] += extra[: len(x) - int(at * RATE)]
    return room(x)


#: answers that people do give, and of which not everything can be measured
UNCLEAR = {
    "yes": (room(np.r_[quiet(0.7), tone(0.25, 0.08), quiet(2)]), {"too_short"}, "none"),
    "television": (_with(np.r_[tone(0.6, 0.02, 230), quiet(4.0), tone(1.7, 0.02, 230)], 0.05), {"other_voice", "noisy"}, "none"),
    "door": (_with(np.random.default_rng(1).normal(0, 0.3, 1600) * np.hanning(1600), 2.6), {"sudden_noise"}, "some"),
    "fan": (room(SAID, 0.02), {"very_noisy"}, "none"),
    "kitchen": (room(SAID, 0.006), {"noisy"}, "some"),
    "cut short": (room(SAID), {"interrupted"}, "some"),
    "phone alters the sound": (room(SAID), {"processed"}, "some"),
}


@pytest.mark.parametrize("name", UNCLEAR)
def test_the_conversation_goes_on_when_only_the_measuring_is_unsure(site, name):
    sound, problems, measured = UNCLEAR[name]
    person, visit = ready(site)
    person.begin(visit)
    more = {"interrupted": True} if name == "cut short" else {"processing": "on"} if name.startswith("phone") else {}
    turn = person.turn(visit, sound, **more).json()
    assert turn["say"] == words.content("en")["scenes"][0]["lines"][1] and turn["turn"] == 1
    assert turn["again"] is None and turn["not_heard"] is False
    assert set(turn["problems"]) == problems and turn["measured"] == measured and set(turn["withheld"].values()) & problems


@pytest.mark.parametrize("name", UNCLEAR)
def test_what_cannot_be_measured_can_still_be_answered(live, name):
    person, visit = ready(live, send_audio=True)
    person.begin(visit)
    turn = person.turn(visit, UNCLEAR[name][0]).json()
    assert turn["live"] and turn["say"] == "And then?" and turn["turn"] == 1


def test_silence_is_the_only_thing_that_was_not_heard(site):
    person, visit = ready(site)
    person.begin(visit)
    got = [person.turn(visit, room(quiet(4)), n).json() for n in (0, 0, 1, 1, 2)]
    assert [t["again"] for t in got] == ["silent", None, "silent", None, None]
    assert got[0]["say"] == words.content("en")["not_heard"] and got[0]["problems"] == ["no_speech"]


def test_a_whisper_is_an_answer(site):
    """People whose voice fails them whisper.  No number can be made of it, but it was not silence."""
    person, visit = ready(site)
    person.begin(visit)
    turn = person.turn(visit, room(np.r_[quiet(0.7), whisper(1.5), quiet(2)])).json()
    assert turn["problems"] == ["no_speech"] and turn["measured"] == "none" and turn["again"] is None and turn["turn"] == 1


def test_sound_without_a_voice_is_silence_only_when_nobody_finds_words_in_it(live):
    person, visit = ready(live, send_audio=True)
    person.begin(visit)
    breath = room(np.r_[quiet(0.7), whisper(1.5), quiet(2)])
    assert person.turn(visit, breath).json()["live"] is True
    live.sarvam.heard = ""
    again = person.turn(visit, breath, 1).json()
    assert again["again"] == "silent" and again["turn"] == 1
    assert person.turn(visit, breath, 1).json()["turn"] == 2  # and only once


def test_an_emergency_is_heard_in_a_soft_voice_too(live):
    person, visit = ready(live, send_audio=True)
    person.begin(visit)
    assert person.turn(visit, SOFT).json()["again"] == "soft"
    assert live.sarvam.count("think") == 0  # only listened to
    live.sarvam.heard = "I have chest pain"
    person.begin(visit)
    turn = person.turn(visit, SOFT).json()
    assert turn["alarm"] == "urgent" and turn["again"] is None


def test_the_measured_sound_is_the_original_and_the_listener_gets_a_copy(live, monkeypatch):
    """Two uses of one recording.  What is done for the listener never reaches a number."""
    measured, real = [], acoustics.measure
    monkeypatch.setattr(acoustics, "measure", lambda x, **more: measured.append((x.copy(), real(x, **more))) or measured[-1][1])
    person, visit = ready(live, send_audio=True)
    person.begin(visit)
    assert person.turn(visit, GOOD).json()["live"]
    samples, result = measured[-1]
    assert np.array_equal(samples, acoustics.read_wav(wav(GOOD), max_seconds=60))
    assert live.sarvam.sounds[-1] != wav(GOOD) and live.sarvam.sounds[0] == wav(spoken(level=0.05))  # reading aloud is sent as it was
    assert result.values == real(samples, task="speech", processing="off").values
    stored = live.store.recordings(1)[-1]["measured"]
    assert stored == {k: v for k, v in result.values.items() if v is not None} or stored == result.values


def test_partner_never_blames_a_recording_it_cannot_judge(site):
    person = site.join()
    visit = person.visit()  # no check-in, so there is no usual level yet
    person.begin(visit)
    assert person.turn(visit, spoken(level=0.02)).json()["not_heard"] is False


def test_live_conversation(live):
    person, visit = ready(live, send_audio=True)
    live.sarvam.heard = "I made lemon rice today"
    person.begin(visit)
    turn = person.turn(visit, GOOD).json()
    assert turn["say"] == "And then?" and turn["live"] is True
    system, turns = next(a[1:] for a in reversed(live.sarvam.asked) if a[0] == "think")
    assert turns[-1] == {"role": "user", "content": "I made lemon rice today"}
    assert ("listen", "en", True) in live.sarvam.asked  # mixed-language listening for talk
    # no measurement ever reaches the language model
    assert not re.search(r"\bdb\b|decibel|\bloud|\bpitch|-?\d+\.\d+", json.dumps([system, turns]).lower())
    voice = lambda text: person("POST", "/api/voice", json={"text": text}).status_code  # noqa: E731
    assert voice("And then?") == 200 and voice("Say anything I like") == 404
    other = live.join(name="B")
    assert other("POST", "/api/voice", json={"text": "And then?"}).status_code == 404  # said to someone else


def test_nothing_is_sent_without_permission(live):
    person, visit = ready(live)
    person.begin(visit)
    assert person.turn(visit, GOOD).json()["live"] is False
    assert person.ahead(visit, GOOD, 1).json() == {"started": False}
    assert live.sarvam.count("listen") == live.sarvam.count("think") == 0


def test_withdrawing_permission_works_at_once_even_in_mid_conversation(live):
    person, visit = ready(live, send_audio=True)
    person.begin(visit)
    assert person.turn(visit, GOOD).json()["live"] is True
    person("PATCH", "/api/me", json={"send_audio": False})
    before = live.sarvam.count("listen")
    turn = person.turn(visit, GOOD, 1).json()
    assert turn["live"] is False and live.sarvam.count("listen") == before


def test_withdrawing_permission_while_the_answer_is_being_made(live):
    person, visit = ready(live, send_audio=True)
    person.begin(visit)
    live.sarvam.wait = 0.4
    got = []
    slow = threading.Thread(target=lambda: got.append(person.turn(visit, GOOD).json()))
    slow.start()
    time.sleep(0.25)
    live.store.consent(1, "send_audio", False, "", "en")
    slow.join()
    assert got[0]["live"] is False and live.sarvam.count("think") == 0  # heard, but never passed on


def test_failures_fall_back_to_the_written_scene(live):
    person, visit = ready(live, send_audio=True)
    person.begin(visit)
    for n, code in enumerate(("busy", "slow", "credits")):
        live.sarvam.fail = SarvamError(code)
        turn = person.turn(visit, GOOD, n).json()
        assert turn["live"] is False and turn["say"] == words.content("en")["scenes"][0]["lines"][n + 1] and turn["why"] == code


def test_thinking_ahead_saves_the_wait(live):
    person, visit = ready(live, send_audio=True)
    person.begin(visit)
    live.sarvam.wait = 0.3
    short, whole = spoken(level=0.08, tail=1.2), spoken(level=0.08, tail=3.0)
    whole[: len(short)] = short  # the same microphone, listening for longer
    assert person.ahead(visit, short).json() == {"started": True}
    time.sleep(1.1)  # the rest of the person's own pause
    began = time.monotonic()
    turn = person.turn(visit, whole).json()
    assert turn["live"] and turn["timing"].get("ahead") is True and time.monotonic() - began < 0.35
    assert live.sarvam.count("think") == 1


def test_an_answer_made_too_early_is_thrown_away(live):
    person, visit = ready(live, send_audio=True)
    person.begin(visit)
    first = spoken(level=0.08, tail=1.2)
    person.ahead(visit, first)
    longer = spoken(level=0.08, tail=6.0)
    longer[: len(first)] = first
    more = spoken(level=0.08)
    longer[len(first) : len(first) + len(more)] = more[: len(longer) - len(first)]  # they went on speaking
    turn = person.turn(visit, longer).json()
    assert "ahead" not in turn["timing"] and live.sarvam.count("listen") >= 2


def test_ahead_is_limited_and_never_moves_the_conversation(live):
    person, visit = ready(live, send_audio=True)
    person.begin(visit)
    assert [person.ahead(visit, GOOD).json()["started"] for _ in range(3)] == [True, True, False]
    assert person.ahead(visit, GOOD, 1).status_code == 409
    assert person.turn(visit, GOOD).json()["turn"] == 1


def test_the_same_turn_sent_twice_is_answered_once(site):
    person, visit = ready(site)
    person.begin(visit)
    a, b = (person.turn(visit, GOOD, 0, take="one-take-only").json() for _ in range(2))
    assert a == b and a["turn"] == 1
    assert person.turn(visit, GOOD, 0).status_code == 409  # a stale turn


def test_conversation_is_no_way_around_the_practice_limit(site):
    person, visit = ready(site)
    codes = []
    for _ in range(5):
        r = person("POST", f"/api/visits/{visit['id']}/talk/shop")
        codes.append(r.status_code)
        if r.status_code == 201:
            for n in range(4):
                person.turn(visit, GOOD, n, scene="shop")
    assert codes == [201, 201, 201, 409, 409]


def test_a_real_emergency_is_not_played_along_with(live):
    person, visit = ready(live, send_audio=True)
    live.sarvam.heard = "मुझे chest pain हो रहा है"
    person.begin(visit)
    turn = person.turn(visit, GOOD).json()
    assert turn["alarm"] == "urgent" and live.sarvam.count("think") == 0


def test_the_wait_follows_the_persons_own_pauses(site):
    person, visit = ready(site)
    assert person.begin(visit)["patience"] == 2.5  # not known yet
    for n, pause in enumerate((0.5, 1.9, 2.0)):
        v = site.store.start_visit(1, 1, "fine", None, [], started=f"2026-11-0{n + 1}T05:00:00+00:00")
        site.store.add_recording(v, step="reading", kind="reading", device="d", measured={"longest_pause_s": pause}, problems=[])
    assert 3.0 <= person.begin(visit)["patience"] <= 4.0


# ------------------------------------------------------------------ what the partner may say
@pytest.mark.parametrize("lang,line,why", [
    ("en", "That sounds tasty. Did you cook it yourself?", "ok"),
    ("en", "Your voice is so clear today! What did you eat?", "forbidden"),
    ("en", "You should take your tablet after lunch.", "forbidden"),
    ("en", "I am an AI, so I cannot eat.", "forbidden"),
    ("en", "नमस्ते, कैसे हैं?", "script"),
    ("en", "**Hello!** What will you have?", "markup"),
    ("en", "Lovely! 😊 What next?", "symbols"),
    ("en", "word " * 40, "too_long"),
    ("en", "", "empty"),
    ("hi", "अच्छा, लौकी की सब्ज़ी! साथ में रोटी भी बनाई?", "ok"),
    ("hi", "Achha, lauki ki sabzi! Roti bhi banayi?", "script"),
    ("hi", "आपकी आवाज़ आज बहुत साफ़ है।", "forbidden"),
    ("hi", "दवाई समय पर लीजिए।", "forbidden"),
    ("te", "అవునా! పులిహోర మీరే చేశారా?", "ok"),
    ("te", "మీ గొంతు చాలా బాగుంది.", "forbidden"),
    ("te", "Meeru em tinnaru?", "script"),
])
def test_lines_are_checked_by_code(lang, line, why):
    said, reason = partner.allowed(line, lang)
    assert reason == why and (said is not None) == (why == "ok")


def test_a_goodbye_does_not_ask():
    assert partner.allowed("Bye! Shall I call tomorrow?", "en", last=True) == (None, "asks_at_goodbye")


def test_a_forbidden_line_is_replaced_not_spoken(live):
    person, visit = ready(live, send_audio=True)
    live.sarvam.say = "Your speech is getting so much better! Keep taking your medicine."
    person.begin(visit)
    turn = person.turn(visit, GOOD).json()
    assert turn["say"] == words.content("en")["scenes"][0]["lines"][1] and turn["why"] == "forbidden" and not turn["live"]


@pytest.mark.parametrize("heard,want", [
    ("I can't breathe properly", "urgent"), ("I can’t breathe", "urgent"), ("मुझे सीने में दर्द है", "urgent"), ("నాకు గుండె నొప్పి", "urgent"),
    ("I don't want to live any more", "distress"), ("मैं जीना नहीं चाहता", "distress"), ("నాకు చనిపోవాలని ఉంది", "distress"),
    ("I fell in love with that song", None), ("मुझे चाय चाहिए", None), ("The doctor's name is Rao", None), ("I will take a deep breath", None),
])
def test_alarm_words(heard, want):
    assert partner.alarm(heard, "en") == want


def test_every_written_line_passes_the_same_check():
    """The written scenes must obey the rules the model is held to."""
    for lang in ("en", "hi", "te"):
        for scene in words.content(lang)["scenes"]:
            for n, line in enumerate(scene["lines"]):
                said, why = partner.allowed(line, lang, scene["id"], last=n == len(scene["lines"]) - 1)
                assert said, (lang, scene["id"], line, why)


def test_long_answers_skip_the_service(live):
    person, visit = ready(live, send_audio=True)
    person.begin(visit)
    long = spoken(level=0.08, pause=28)
    assert len(long) > 29.5 * RATE
    assert person.turn(visit, long).json()["live"] is False and live.sarvam.count("listen") == 1  # only the reading before it
