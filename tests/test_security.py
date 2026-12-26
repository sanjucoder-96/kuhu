"""Who may do what, and what happens when someone tries anyway."""
import json
import os
import random
import stat

import pytest
from fastapi.testclient import TestClient

from app import practice
from app.config import Settings
from app.main import create_app
from app.store import Store
from tests.conftest import CODE, Site, spoken


def test_every_route_needs_a_session_except_the_front_door(site):
    front = {("GET", "/api/status"), ("GET", "/api/words/{lang}"), ("POST", "/api/accounts"), ("POST", "/api/session"), ("DELETE", "/api/session"),
             ("POST", "/api/demo/measure")}  # a sound in, numbers out, nothing kept
    seen = 0
    for route in _routes(site):
        for method in route.methods - {"HEAD"}:
            if (method, route.path) in front or "{rest" in route.path:
                continue
            path = route.path.replace("{lang}", "en").replace("{scene_id}", "shop")
            for name in ("visit_id", "recording_id", "therapist_id", "person_id"):
                path = path.replace("{" + name + "}", "1")
            r = site.http.request(method, path, headers={"X-Kuhu": "1"})
            assert r.status_code == 401, (method, path, r.status_code)
            seen += 1
    assert seen > 20


def _routes(site):
    from app.routes import accounts, demo, talk, therapist, visits
    return [r for part in (accounts, visits, talk, therapist, demo) for r in part.api.routes]


def test_people_cannot_reach_each_other_or_the_other_role(site):
    person, other, therapist = site.join(), site.join(name="Other"), site.join("therapist")
    visit = person.visit()
    assert other.record(visit, "hold", spoken()).status_code == 404
    assert other.finish(visit).status_code == 404
    assert other("POST", f"/api/visits/{visit['id']}/resume").status_code == 404
    assert other("POST", f"/api/visits/{visit['id']}/talk/shop").status_code == 404
    assert person("GET", "/api/people").status_code == 403
    assert therapist("GET", "/api/progress").status_code == 403


def test_the_cookie_is_locked_down(site):
    r = site.http.post("/api/accounts", json={"role": "person", "name": "A", "lang": "en", "agree": True}, headers={"X-Kuhu": "1"})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/api" in cookie
    assert "secure" not in cookie  # plain http on this computer only
    with TestClient(site.http.app, base_url="https://testserver") as https:
        r = https.post("/api/session", json={"key": r.json()["key"]}, headers={"X-Kuhu": "1"})
        assert "secure" in r.headers["set-cookie"].lower() and "strict-transport-security" in r.headers


def test_another_website_cannot_act_for_the_person(site):
    person = site.join()
    cookie = {"Cookie": f"kuhu_session={person.cookie}"}
    assert site.http.delete("/api/me", headers=cookie).json()["detail"] == "wrong_site"
    assert site.http.delete("/api/me", headers=cookie | {"X-Kuhu": "1", "Origin": "https://evil.example"}).status_code == 403
    r = site.http.options("/api/me", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "DELETE"})
    assert "access-control-allow-origin" not in r.headers
    assert person("GET", "/api/me").status_code == 200


def test_signing_in_out_and_losing_a_phone(site):
    person = site.join()
    key, first = person.info["key"], person.cookie
    assert person("POST", "/api/session", json={"key": key.upper()}).status_code == 204
    second = person.cookie
    assert first != second
    assert person("DELETE", "/api/sessions").json() == {"signed_out": 1}
    person.cookie = first
    assert person("GET", "/api/me").status_code == 401
    person.cookie = second
    fresh = person("POST", "/api/me/key").json()["key"]
    assert person("GET", "/api/me").status_code == 200  # this phone goes on
    assert person("POST", "/api/session", json={"key": key}).status_code == 401  # the old key is dead
    assert person("POST", "/api/session", json={"key": fresh}).status_code == 204
    person("DELETE", "/api/session")
    assert person("GET", "/api/me").status_code == 401


def test_guessing_is_slow(site):
    codes = [site.http.post("/api/session", json={"key": f"guess-{i}"}, headers={"X-Kuhu": "1"}).status_code for i in range(12)]
    assert codes[:10] == [401] * 10 and codes[10:] == [429] * 2
    person = site.join()
    codes = [person("POST", "/api/share/check", json={"code": f"GUESS{i:05}"}).status_code for i in range(12)]
    assert codes[:10] == [404] * 10 and codes[10:] == [429] * 2


def test_only_a_checked_therapist_can_receive_real_people(site):
    person = site.join()
    assert site.http.post("/api/accounts", json={"role": "therapist", "name": "X", "lang": "en", "agree": True, "code": "WRONG"}, headers={"X-Kuhu": "1"}).status_code == 403
    anyone = site.join("therapist", "Not checked", code="")
    me = anyone("GET", "/api/me").json()
    assert me["enrolled"] is False and me["invite"] is None
    hidden = site.store.account(me["id"])["invite"]
    assert person("POST", "/api/share/check", json={"code": hidden}).status_code == 404
    assert person("POST", "/api/share", json={"code": hidden, "therapist": me["id"], "days": 90}).status_code == 404
    assert anyone("POST", "/api/people/samples").status_code == 201 and len(anyone("GET", "/api/people").json()) == 4


def test_sharing_shows_the_name_first_and_can_be_taken_back(site):
    person, therapist, stranger = site.join(), site.join("therapist", "Dr Rao"), site.join("therapist", "Dr X")
    me = person.info["id"]
    invite = therapist.info["invite"]
    get = lambda who: who("GET", f"/api/people/{me}").status_code  # noqa: E731
    found = person("POST", "/api/share/check", json={"code": invite.lower()}).json()
    assert found == {"id": therapist.info["id"], "name": "Dr Rao"}
    assert get(therapist) == 404  # looking up a code shares nothing
    assert person("POST", "/api/share", json={"code": invite, "therapist": stranger.info["id"], "days": 90}).status_code == 404
    assert person("POST", "/api/share", json={"code": invite, "therapist": found["id"], "days": 90}).status_code == 200
    assert get(therapist) == 200 and get(stranger) == 404

    limits = practice.DEFAULT_LIMITS | {"tries": 2, "pathways": ["pacing"], "gain_db": 2}
    put = lambda body: therapist("PUT", f"/api/people/{me}/limits", json=body)  # noqa: E731
    for bad in ({"gain_db": 40}, {"ceiling_db": 3}, {"pathways": []}, {"tries": "9"}, {"rest_s": None}, {"gain_db": True}, {"pathways": ["x"]}):
        assert put(limits | bad).status_code == 422
    assert put(limits).status_code == 200
    assert [s["kind"] for s in person.visit()["steps"]] == ["hold", "train", "reading", "pacing", "pacing"]
    therapist("POST", f"/api/people/{me}/notes", json={"text": "Good work"})
    mine = person("GET", "/api/me").json()
    assert mine["limits_by"] == "Dr Rao" and mine["notes"][0]["text"] == "Good work"
    assert {o["who"] for o in mine["opened"]} == {"Dr Rao"} and {"details", "limits", "note"} <= {o["what"] for o in mine["opened"]}

    person("DELETE", f"/api/share/{found['id']}")
    assert get(therapist) == 404 and put(limits).status_code == 404
    after = person("GET", "/api/me").json()
    assert after["limits_by"] is None and after["limits"] == practice.DEFAULT_LIMITS


def test_sharing_ends_by_itself(site):
    person, therapist = site.join(), site.join("therapist")
    site.share(person, therapist, 90)
    therapist("PUT", f"/api/people/{person.info['id']}/limits", json=practice.DEFAULT_LIMITS | {"tries": 3})
    site.store._db.execute("UPDATE share SET ends = '2020-01-01T00:00:00+00:00'")
    assert therapist("GET", f"/api/people/{person.info['id']}").status_code == 404 and therapist("GET", "/api/people").json() == []
    assert person("GET", "/api/me").json()["limits"]["tries"] == 6  # limits from someone who can no longer look
    site.store.forget_inactive(365)
    assert site.store._all("SELECT * FROM share") == []


def test_limits_leave_with_the_therapist(site):
    person, therapist = site.join(), site.join("therapist")
    site.share(person, therapist)
    therapist("PUT", f"/api/people/{person.info['id']}/limits", json=practice.DEFAULT_LIMITS | {"tries": 3})
    therapist("DELETE", "/api/me")
    me = person("GET", "/api/me").json()
    assert me["limits"]["tries"] == 6 and me["limits_by"] is None and me["therapists"] == []


def test_consent_is_required_recorded_and_exportable(site):
    body = {"role": "person", "name": "A", "lang": "hi"}
    for bad in (body, body | {"agree": False}):
        assert site.http.post("/api/accounts", json=bad, headers={"X-Kuhu": "1"}).status_code == 422
    person = site.join(lang="hi")
    person("PATCH", "/api/me", json={"send_audio": True})
    person("PATCH", "/api/me", json={"send_audio": False})
    kept = person("GET", "/api/me/export").json()["consents"]
    assert [(c["what"], c["given"]) for c in kept] == [("keep_measurements", 1), ("send_audio", 1), ("send_audio", 0)]
    assert all(c["wording"] and c["at"] for c in kept)


def test_delete_removes_everything(site):
    person, therapist = site.join(), site.join("therapist")
    site.share(person, therapist)
    visit = person.visit()
    person.check_in(visit)
    out = person("GET", "/api/me/export")
    assert len(out.json()["recordings"]) == 2 and "RIFF" not in out.text
    assert person("DELETE", "/api/me").status_code == 204 and person("GET", "/api/me").status_code == 401
    therapist("DELETE", "/api/me")
    for table in ("account", "session", "visit", "recording", "share", "note", "consent", "opened"):
        assert site.store._all(f"SELECT * FROM {table}") == [], table


def test_long_unused_records_are_erased(site):
    site.join()
    site.store._db.execute("UPDATE account SET seen = '2020-01-01T00:00:00+00:00'")
    fresh = site.join(name="New")
    assert site.store.forget_inactive(365) == 1
    assert fresh("GET", "/api/me").status_code == 200


def test_sound_and_words_never_reach_the_disk(tmp_path):
    path = tmp_path / "data" / "kuhu.db"
    settings = Settings(database=str(path), therapist_code=CODE)
    from tests.conftest import FakeSarvam
    fake = FakeSarvam(settings)
    fake.heard, fake.say = "a very private sentence", "a very private answer"
    with TestClient(create_app(settings, sarvam=fake)) as http:
        site = Site(http)
        person = site.join(send_audio=True)
        visit = person.visit()
        person.check_in(visit)
        person.begin(visit, "shop")
        assert person.turn(visit, spoken(level=0.08), scene="shop").json()["say"] == "a very private answer"
        assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    everything = b"".join(p.read_bytes() for p in tmp_path.rglob("*") if p.is_file())
    assert b"private" not in everything and b"RIFF" not in everything and len(everything) < 400_000


def test_an_old_database_is_not_silently_misread(tmp_path):
    import sqlite3
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE account (id INTEGER)")
    with pytest.raises(RuntimeError, match="another version"):
        Store(str(path))


def test_large_and_malformed_requests_are_turned_away_early(site):
    person = site.join()
    assert person("PATCH", "/api/me", content=b"x" * 20_000, headers={"Content-Type": "application/json"}).status_code == 413

    def endless():
        for _ in range(100):
            yield b"x" * 1000
    assert person("PATCH", "/api/me", content=endless(), headers={"Content-Type": "application/json"}).status_code == 413
    assert person("PATCH", "/api/me", content=b"{", headers={"Content-Type": "application/json"}).status_code == 422


def test_headers(site):
    page = site.http.get("/")
    policy = page.headers["content-security-policy"]
    assert "unsafe" not in policy and "frame-ancestors 'none'" in policy and "default-src 'none'" in policy
    assert "microphone=(self)" in page.headers["permissions-policy"]
    assert site.http.get("/api/status").headers["cache-control"] == "no-store"
    for path in ("/docs", "/openapi.json", "/redoc", "/api/nothing", "/../app/main.py", "/%2e%2e/%2e%2e/etc/passwd"):
        assert site.http.get(path).status_code == 404, path


def test_random_requests_never_crash_the_server(site):
    """A fuzzer: random values in every field of every route, signed in as each role."""
    rng = random.Random(3)
    junk = [None, True, -1, 0, 2**70, 1e308, "", " ", "x" * 50, "\u0000", "';--", "क\u094d", "../..", [], {}, [1], {"a": 1}, "fine", "en", "NaN"]
    person, therapist = site.join(), site.join("therapist")
    site.share(person, therapist)
    visit = person.visit()
    fields = ["comfort", "medicine", "lang", "send_audio", "utc_offset", "code", "therapist", "days", "text", "felt", "key", "name", "role", "agree",
              *practice.DEFAULT_LIMITS]
    queries = ["step", "take", "processing", "device", "turn", "clipped", "interrupted"]
    crashes = []
    for _ in range(700):
        route = rng.choice(_routes(site))
        method = rng.choice(sorted(route.methods))
        if (method, route.path) in {("DELETE", "/api/me"), ("DELETE", "/api/session"), ("POST", "/api/me/key"), ("DELETE", "/api/sessions")}:
            continue
        path = route.path
        for name in ("visit_id", "recording_id", "therapist_id", "person_id"):
            path = path.replace("{" + name + "}", str(rng.choice([1, visit["id"], -1, 10**30, "x"])))
        path = path.replace("{scene_id}", rng.choice(["shop", "x"])).replace("{lang}", rng.choice(["en", "zz"]))
        who = rng.choice([person, therapist])
        body = {rng.choice(fields): rng.choice(junk) for _ in range(rng.randint(0, 6))}
        params = {rng.choice(queries): str(rng.choice(junk)) for _ in range(rng.randint(0, 4))}
        content = rng.choice([json.dumps(body).encode(), b"\xff\xfe", b"RIFF" + bytes(rng.randrange(256) for _ in range(60))])
        kind = rng.choice(["application/json", "audio/wav", "text/plain"])
        try:
            r = who(method, path, params=params, content=content, headers={"Content-Type": kind})
            if r.status_code >= 500:
                crashes.append((method, path, body, params, r.status_code))
        except Exception as exc:  # noqa: BLE001 - the test client re-raises what the server raised
            crashes.append((method, path, body, params, repr(exc)[:200]))
    assert crashes == []
