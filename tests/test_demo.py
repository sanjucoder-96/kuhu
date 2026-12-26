"""The public page may have a sound measured, and that is all it may do."""
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from tests.conftest import CODE, Someone, quiet, spoken, wav

SOUND = {"content": wav(spoken()), "headers": {"Content-Type": "audio/wav"}}


def test_a_sound_goes_in_and_numbers_come_out(site):
    visitor = Someone(site.http)  # nobody is signed in
    got = visitor("POST", "/api/demo/measure", params={"processing": "off"}, **SOUND)
    assert got.status_code == 200 and got.json()["problems"] == [] and got.json()["values"]["loudness_db"] < 0
    assert "set-cookie" not in got.headers
    person = site.join()
    assert person.record(person.visit(), "reading", spoken()).json()["values"]["loudness_db"] == got.json()["values"]["loudness_db"]
    assert visitor("POST", "/api/demo/measure", params={"processing": "on"}, **SOUND).json()["values"]["loudness_db"] is None
    assert visitor("POST", "/api/demo/measure", params={"clipped": "nan"}, **SOUND).status_code == 422
    assert site.http.post("/api/demo/measure", **SOUND).status_code == 403  # from another site
    too_long = {**SOUND, "content": wav(quiet(25))}
    assert visitor("POST", "/api/demo/measure", **too_long).status_code == 413


def test_it_cannot_be_used_without_end_and_can_be_switched_off(site):
    visitor = Someone(site.http)
    codes = [visitor("POST", "/api/demo/measure", content=b"x", headers={"Content-Type": "audio/wav"}).status_code for _ in range(151)]
    assert set(codes[:150]) == {422} and codes[150] == 429
    with TestClient(create_app(Settings(database=":memory:", therapist_code=CODE, demo=False))) as http:
        assert Someone(http)("POST", "/api/demo/measure", **SOUND).status_code == 404
