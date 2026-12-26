"""What developers can see: why a number is missing, and nothing more than that."""
import json

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import acoustics, diagnostics, words
from app.config import Settings, load
from app.main import create_app
from tests.conftest import CODE, RATE, Site, Someone, quiet, room, spoken, tone, wav

TELEVISION = room(np.r_[tone(0.7, 0.012, 210), tone(1.4, 0.1), quiet(0.5), tone(1.2, 0.1), tone(1.0, 0.012, 210)])
WEAK = room(np.r_[quiet(0.7), tone(1.4, 0.1), tone(0.4, 0.01), tone(1.1, 0.1), quiet(1)])


@pytest.fixture
def lab():
    with TestClient(create_app(Settings(database=":memory:", therapist_code=CODE, diagnostics=True))) as http:
        yield Site(http)


def test_it_is_off_unless_asked_for(site, monkeypatch):
    assert Settings().diagnostics is False and "diagnostics" not in site.http.get("/api/status").json()
    person = site.join()
    visit = person.visit()
    assert "diagnostics" not in person.record(visit, "reading", TELEVISION).json()
    person.begin(visit)
    assert "diagnostics" not in person.turn(visit, TELEVISION).json()
    assert "diagnostics" not in Someone(site.http)("POST", "/api/demo/measure", content=wav(TELEVISION), headers={"Content-Type": "audio/wav"}).json()
    monkeypatch.setenv("KUHU_DIAGNOSTICS", "1")
    assert load().diagnostics is True


def test_every_answer_explains_itself_when_it_is_on(lab):
    assert lab.http.get("/api/status").json()["diagnostics"] is True
    person = lab.join()
    visit = person.visit()
    person.begin(visit)
    answers = [
        person.record(visit, "reading", TELEVISION).json(), person.turn(visit, TELEVISION).json(),
        Someone(lab.http)("POST", "/api/demo/measure", params={"processing": "off"}, content=wav(TELEVISION), headers={"Content-Type": "audio/wav"}).json()]
    for answer in answers:
        told = answer["diagnostics"]
        assert {name: why["code"] for name, why in told["withheld"].items()} == answer["withheld"]
        assert [i["kind"] for i in told["intervals"]] == ["other_voice", "other_voice"]
        assert 0 < told["snr_db"] < 25 and told["room"]["calibration"] == "voice"
    kept = "\n".join(lab.store._db.iterdump())
    assert "withheld" in kept and "diagnostics" not in kept and "envelope" not in kept  # shown, never kept


@pytest.mark.parametrize("sound,kinds,withheld", [
    (spoken(), [], set()), (WEAK, ["own_quiet"], set()), (TELEVISION, ["other_voice"] * 2, set(acoustics.PAUSES)),
    (room(quiet(2)), [], set(acoustics.NAMES["speech"])), (room(np.r_[quiet(0.7), tone(0.25), quiet(1)]), [], set(acoustics.NAMES["speech"])),
])
def test_what_it_says_is_what_was_done(sound, kinds, withheld):
    result = acoustics.measure(sound, task="speech", processing="off")
    told = diagnostics.explain(result)
    assert [i["kind"] for i in told["intervals"]] == kinds
    assert set(told["withheld"]) == {n for n, codes in result.reasons.items()} and withheld <= set(told["withheld"])
    assert all(result.values[name] is None for name in told["withheld"])
    json.dumps(told, allow_nan=False)
    assert len(told["envelope"]["db"]) == pytest.approx(len(sound) / RATE / told["envelope"]["step_s"], abs=1)


def test_the_command_for_one_recording(tmp_path, capsys):
    file = tmp_path / "weak.wav"
    file.write_bytes(wav(WEAK))
    diagnostics.main([str(file)])
    text = capsys.readouterr().out
    assert "own_quiet" in text and "withheld" not in text
    diagnostics.main([str(file), "--json"])
    assert json.loads(capsys.readouterr().out)["withheld"] == {}
    (tmp_path / "no.wav").write_bytes(b"junk")
    with pytest.raises(SystemExit):
        diagnostics.main([str(tmp_path / "no.wav")])


@pytest.mark.parametrize("lang", ["en", "hi", "te"])
def test_every_reason_has_words_for_the_person(lang):
    ui = words.content(lang)["ui"]
    assert not [code for code in acoustics.PROBLEMS if not ui.get(f"w_{code}")]
    # nobody is told that somebody else was there: only how it sounded
    assert {"en": "sounded as if", "hi": "ऐसा लगा", "te": "అనిపించింది"}[lang] in ui["w_other_voice"]
