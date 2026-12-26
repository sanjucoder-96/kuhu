"""What happens when things break: the power, the disk, the record file, the connection."""
import os
import random
import signal
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.request
from contextlib import contextmanager

import httpx
import pytest
from fastapi.testclient import TestClient

from app import records
from app.config import ROOT, Settings
from app.main import create_app
from app.store import Store
from tests.conftest import CODE, Site, Someone, spoken, wav


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextmanager
def running(database, port):
    """The real program, as ``python -m app`` starts it."""
    env = os.environ | {"KUHU_DATABASE": str(database), "PORT": str(port), "KUHU_THERAPIST_CODE": CODE, "SARVAM_API_KEY": ""}
    process = subprocess.Popen([sys.executable, "-m", "app"], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=1)
                break
            except OSError:
                time.sleep(0.1)
        else:
            raise AssertionError("the server did not start")
        yield process
    finally:
        if process.poll() is None:
            process.kill()
        process.wait(10)


def test_the_power_goes_out_in_the_middle_of_a_visit(tmp_path):
    database, port = tmp_path / "kuhu.db", free_port()
    with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=20) as http:
        person = Someone(http)
        with running(database, port) as server:
            assert person("POST", "/api/accounts", json={"role": "person", "name": "Asha", "lang": "en", "agree": True}).status_code == 201
            visit = person.visit()
            first = person.record(visit, "reading", spoken(), take="take-before-the-cut").json()
            server.send_signal(signal.SIGKILL)  # no goodbye
            server.wait(10)
        assert records.problems(database) is None
        with running(database, port):
            assert person("GET", "/api/me").json()["name"] == "Asha"  # still signed in
            assert person("GET", "/api/visits/next").json()["resume"] == visit["id"]
            assert person("POST", f"/api/visits/{visit['id']}/resume").json()["done"] == ["reading"]
            # the phone never heard the answer and sends the same take again: same answer, counted once
            assert person.record(visit, "reading", spoken(), take="take-before-the-cut").json() == first
            assert person.finish(visit).json()["recordings"] == 1


def test_the_power_goes_out_at_any_moment(tmp_path):
    """Killed again and again while recordings arrive.  Whatever was confirmed is there, and every repeat is answered."""
    database, port, rng = tmp_path / "kuhu.db", free_port(), random.Random(5)
    with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=20) as http:
        person, confirmed, visit = Someone(http), {}, None
        for cut in range(int(os.environ.get("KUHU_CUTS", "4"))):
            with running(database, port) as server:
                if visit is None:
                    person("POST", "/api/accounts", json={"role": "person", "name": "Asha", "lang": "en", "agree": True})
                    visit = person.visit()
                for take, answer in confirmed.items():
                    assert person.record(visit, "reading", spoken(), take=take).json() == answer
                power = threading.Timer(rng.uniform(0, 0.25), server.kill)
                power.start()
                sent = f"take-number-{cut}"
                try:
                    answer = person.record(visit, "reading" if cut < 8 else "hold", spoken(), take=sent)
                    if answer.status_code == 201 and cut < 8:
                        confirmed[sent] = answer.json()
                except httpx.TransportError:
                    pass  # the phone does not know whether it arrived
                power.join()
                server.wait(10)
            assert records.problems(database) is None
            db = sqlite3.connect(database)
            assert db.execute("SELECT COUNT(*) FROM recording WHERE answer IS NULL").fetchone()[0] == 0
            assert set(confirmed) <= {row[0] for row in db.execute("SELECT take FROM recording")}
            db.close()


def test_a_polite_stop_ends_quickly(tmp_path):
    with running(tmp_path / "kuhu.db", free_port()) as server:
        server.terminate()
        assert server.wait(8) in (0, -signal.SIGTERM)


@pytest.fixture
def on_disk(tmp_path):
    settings = Settings(database=str(tmp_path / "kuhu.db"), therapist_code=CODE)
    with TestClient(create_app(settings), raise_server_exceptions=False) as http:
        yield Site(http), tmp_path / "kuhu.db"


def test_a_full_disk_loses_nothing_and_ends(on_disk):
    site, _ = on_disk
    person = site.join()
    visit = person.visit()
    db = site.store._db
    pages = db.execute("PRAGMA page_count").fetchone()[0]
    db.execute(f"PRAGMA max_page_count = {pages}")
    answers = [person.record(visit, step, spoken()) for step in ("hold", "train", "reading") for _ in range(3)]
    refused = [a for a in answers if a.status_code == 503]
    assert refused and all(a.json() == {"detail": "records_busy"} for a in refused)
    kept = len(site.store.recordings(person.info["id"]))
    assert kept == sum(a.status_code == 201 for a in answers)  # what was confirmed is there, and nothing half-written
    db.execute("PRAGMA max_page_count = 1000000")
    assert site.http.get("/api/health").status_code == 200
    assert person.finish(visit).status_code == 200


def test_records_held_by_another_program(on_disk):
    site, path = on_disk
    person = site.join()
    site.store._db.execute("PRAGMA busy_timeout = 100")
    other = sqlite3.connect(path, isolation_level=None)
    other.execute("BEGIN IMMEDIATE")
    assert person("POST", "/api/visits", json={"comfort": "fine"}).status_code == 503
    assert site.http.get("/api/health").status_code == 503  # so that the machine notices
    other.execute("ROLLBACK")
    assert person.visit()["id"] and site.http.get("/api/health").status_code == 200


@pytest.mark.parametrize("harm", ["not a record file", "cut in half", "overwritten in the middle"])
def test_a_damaged_file_is_left_alone_and_said_plainly(tmp_path, harm):
    path = tmp_path / "kuhu.db"
    store = Store(str(path))
    for i in range(200):
        store.create_account("person", f"Person {i}", "en")
    store.close()
    whole = path.read_bytes()
    broken = {"not a record file": b"hello " * 2000, "cut in half": whole[: len(whole) // 2], "overwritten in the middle": whole[:4096] + b"\xff" * 12000 + whole[16096:]}[harm]
    path.write_bytes(broken)
    with pytest.raises(RuntimeError, match="records restore"):
        Store(str(path))
    assert path.read_bytes() == broken


def test_backup_while_people_practise_and_putting_it_back(on_disk, tmp_path, monkeypatch, capsys):
    site, path = on_disk
    monkeypatch.setenv("KUHU_DATABASE", str(path))
    person = site.join(name="Before")
    copy = tmp_path / "copy.db"
    assert records.main(["backup", str(copy)]) == 0 and oct(copy.stat().st_mode & 0o777) == "0o600"
    assert records.main(["backup", str(copy)]) == 1  # an older backup is never written over
    site.join(name="After")
    site.store.close()
    bad = tmp_path / "bad.db"
    bad.write_bytes(copy.read_bytes()[:3000])
    assert records.main(["restore", str(bad)]) == 1 and records.main(["check"]) == 0  # a broken backup is not put in place
    assert records.main(["restore", str(copy)]) == 0
    again = Store(str(path))
    assert again.account(person.info["id"])["name"] == "Before"
    assert again._one("SELECT COUNT(*) AS n FROM account")["n"] == 1
    kept = list(tmp_path.glob("kuhu.db.before-*"))
    assert len(kept) == 1 and records.problems(kept[0]) is None
    again.close()


def test_a_connection_that_drops_while_sending_leaves_nothing_behind(tmp_path):
    database, port = tmp_path / "kuhu.db", free_port()
    with running(database, port), httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=20) as http:
        person = Someone(http)
        person("POST", "/api/accounts", json={"role": "person", "name": "Asha", "lang": "en", "agree": True})
        visit, sound = person.visit(), wav(spoken())
        head = (f"POST /api/visits/{visit['id']}/recordings?step=reading&processing=off&take=take-cut-short HTTP/1.1\r\nHost: x\r\nX-Kuhu: 1\r\n"
                f"Cookie: kuhu_session={person.cookie}\r\nContent-Type: audio/wav\r\nContent-Length: {len(sound)}\r\n\r\n").encode()
        with socket.create_connection(("127.0.0.1", port)) as line:
            line.sendall(head + sound[: len(sound) // 3])
        time.sleep(0.3)
        assert person("GET", "/api/health").status_code == 200
        assert person("GET", "/api/me/export").json()["recordings"] == []
        assert person.record(visit, "reading", spoken(), take="take-cut-short").status_code == 201


def test_an_answer_never_carries_the_inside_of_an_error(on_disk, monkeypatch):
    site, _ = on_disk
    person = site.join()

    def broken(*_):
        raise ZeroDivisionError("a secret detail")
    monkeypatch.setattr(site.store, "visits", broken)
    answer = person("GET", "/api/visits/next")
    assert answer.status_code == 500 and "secret" not in answer.text and "Traceback" not in answer.text
