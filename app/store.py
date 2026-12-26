"""Records in SQLite.  Audio and what was said are never written here."""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import sqlite3
import threading
from collections.abc import Callable
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 2
SCHEMA = """
CREATE TABLE IF NOT EXISTS setting (name TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS account (
  id INTEGER PRIMARY KEY, key_hash TEXT UNIQUE NOT NULL, role TEXT NOT NULL CHECK (role IN ('person', 'therapist')),
  name TEXT NOT NULL, lang TEXT NOT NULL, created TEXT NOT NULL, seen TEXT NOT NULL, utc_offset INTEGER NOT NULL DEFAULT 330,
  send_audio INTEGER NOT NULL DEFAULT 0, invite TEXT UNIQUE, enrolled INTEGER NOT NULL DEFAULT 0,
  simulated INTEGER NOT NULL DEFAULT 0, limits TEXT, limits_by INTEGER REFERENCES account(id) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS session (
  token_hash TEXT PRIMARY KEY, account INTEGER NOT NULL REFERENCES account(id) ON DELETE CASCADE,
  created TEXT NOT NULL, ends TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS share (
  person INTEGER NOT NULL REFERENCES account(id) ON DELETE CASCADE,
  therapist INTEGER NOT NULL REFERENCES account(id) ON DELETE CASCADE,
  created TEXT NOT NULL, ends TEXT NOT NULL, PRIMARY KEY (person, therapist)
);
CREATE TABLE IF NOT EXISTS consent (
  id INTEGER PRIMARY KEY, person INTEGER NOT NULL REFERENCES account(id) ON DELETE CASCADE,
  what TEXT NOT NULL, given INTEGER NOT NULL, wording TEXT NOT NULL, lang TEXT NOT NULL, at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS opened (
  id INTEGER PRIMARY KEY, person INTEGER NOT NULL REFERENCES account(id) ON DELETE CASCADE,
  who TEXT NOT NULL, what TEXT NOT NULL, at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS visit (
  id INTEGER PRIMARY KEY, person INTEGER NOT NULL REFERENCES account(id) ON DELETE CASCADE,
  started TEXT NOT NULL, finished TEXT, level INTEGER NOT NULL, before TEXT NOT NULL, after TEXT,
  medicine TEXT, plan TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS recording (
  id INTEGER PRIMARY KEY, visit INTEGER NOT NULL REFERENCES visit(id) ON DELETE CASCADE,
  take TEXT NOT NULL, step TEXT NOT NULL, kind TEXT NOT NULL, device TEXT NOT NULL, made TEXT NOT NULL,
  measured TEXT NOT NULL, problems TEXT NOT NULL, met INTEGER, felt INTEGER, caught INTEGER, words INTEGER, answer TEXT,
  UNIQUE (visit, take)
);
CREATE TABLE IF NOT EXISTS note (
  id INTEGER PRIMARY KEY, person INTEGER NOT NULL REFERENCES account(id) ON DELETE CASCADE,
  therapist TEXT NOT NULL, made TEXT NOT NULL, text TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS visit_person ON visit(person);
CREATE INDEX IF NOT EXISTS recording_visit ON recording(visit);
CREATE INDEX IF NOT EXISTS opened_person ON opened(person);
CREATE INDEX IF NOT EXISTS session_account ON session(account);
"""

LETTERS = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"  # nothing that looks like something else


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def after(**span: float) -> str:
    return (datetime.now(UTC) + timedelta(**span)).isoformat(timespec="seconds")


def _hash(secret: str) -> str:
    # The secrets are long and random, so a plain hash cannot be guessed back.
    return hashlib.sha256(secret.encode()).hexdigest()


def _code() -> str:
    return "".join(secrets.choice(LETTERS) for _ in range(10))


def _key() -> str:
    return "-".join(secrets.token_hex(2) for _ in range(6))


class Store:
    def __init__(self, path: str):
        if path != ":memory:":
            folder = Path(path).parent
            folder.mkdir(parents=True, exist_ok=True, mode=0o700)
            # only this user may read the records
            os.close(os.open(path, os.O_CREAT | os.O_RDWR, 0o600))
            os.chmod(path, 0o600)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.execute("PRAGMA secure_delete = ON")
        try:
            version = self._db.execute("PRAGMA user_version").fetchone()[0]
            whole = version == 0 or self._db.execute("PRAGMA quick_check(1)").fetchone()[0] == "ok"
        except sqlite3.OperationalError:
            raise
        except sqlite3.DatabaseError:
            whole = False
        if not whole:  # never write into it: what is left may still be rescued
            self._db.close()
            raise RuntimeError(f"{path} is damaged and was left as it is. Put a backup back with: python -m app.records restore FILE")
        if version not in (0, SCHEMA_VERSION) or (version == 0 and self._one("SELECT name FROM sqlite_master WHERE name = 'account'")):
            raise RuntimeError(f"{path} was made by another version of Kuhu. Move it away, or set KUHU_DATABASE to a new file.")
        self._db.executescript(SCHEMA)
        self._db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def check(self) -> None:
        """Raises when the records cannot be read or written."""
        with self._write() as db:
            db.execute("PRAGMA user_version").fetchone()
            db.execute("UPDATE setting SET value = value WHERE name = ''")

    @contextmanager
    def _write(self):
        with self._lock, self._db:
            yield self._db

    def _all(self, sql: str, *args: Any) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(row) for row in self._db.execute(sql, args)]

    def _one(self, sql: str, *args: Any) -> dict[str, Any] | None:
        rows = self._all(sql, *args)
        return rows[0] if rows else None

    # ------------------------------------------------------------ server settings
    def setting(self, name: str, make) -> str:
        """A value kept with the records, made on first use."""
        with self._write() as db:
            db.execute("INSERT OR IGNORE INTO setting VALUES (?,?)", (name, make()))
        return self._one("SELECT value FROM setting WHERE name = ?", name)["value"]

    def enrolment_code(self) -> str:
        return self.setting("enrolment_code", _code)

    # ------------------------------------------------------------ accounts
    def create_account(self, role: str, name: str, lang: str, *, utc_offset: int = 330, enrolled: bool = False, simulated: bool = False):
        """Returns the account and its secret key.  Only a hash of the key is kept."""
        key = _key()
        with self._write() as db:
            row = db.execute(
                "INSERT INTO account (key_hash, role, name, lang, created, seen, utc_offset, invite, enrolled, simulated) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (_hash(key), role, name, lang, now(), now(), utc_offset, _code() if role == "therapist" else None, enrolled, simulated),
            )
        return self.account(row.lastrowid), key

    def account(self, account_id: int):
        return self._one("SELECT * FROM account WHERE id = ?", account_id)

    def by_key(self, key: str):
        return self._one("SELECT * FROM account WHERE key_hash = ?", _hash(key.strip().lower()))

    def update_account(self, account_id: int, *, lang: str | None = None, utc_offset: int | None = None) -> None:
        with self._write() as db:
            db.execute("UPDATE account SET lang = COALESCE(?, lang), utc_offset = COALESCE(?, utc_offset) WHERE id = ?", (lang, utc_offset, account_id))

    def new_key(self, account_id: int) -> str:
        """A fresh key.  The old one and every signed-in phone stop working."""
        key = _key()
        with self._write() as db:
            db.execute("UPDATE account SET key_hash = ? WHERE id = ?", (_hash(key), account_id))
            db.execute("DELETE FROM session WHERE account = ?", (account_id,))
        return key

    def new_invite(self, therapist: int) -> str:
        code = _code()
        with self._write() as db:
            db.execute("UPDATE account SET invite = ? WHERE id = ?", (code, therapist))
        return code

    def delete_account(self, account_id: int) -> None:
        with self._write() as db:
            # a therapist's simulated people exist only for that therapist
            db.execute("DELETE FROM account WHERE simulated = 1 AND id IN (SELECT person FROM share WHERE therapist = ?)", (account_id,))
            # limits set by someone who is gone must not linger
            db.execute("UPDATE account SET limits = NULL, limits_by = NULL WHERE limits_by = ?", (account_id,))
            db.execute("DELETE FROM account WHERE id = ?", (account_id,))

    def forget_inactive(self, days: int) -> int:
        """Erase people and therapists who have not opened the app for ``days``, and what has run out."""
        gone = [r["id"] for r in self._all("SELECT id FROM account WHERE seen < ? AND simulated = 0", after(days=-days))]
        for account in gone:
            self.delete_account(account)
        with self._write() as db:
            db.execute("DELETE FROM session WHERE ends < ?", (now(),))
            db.execute("DELETE FROM opened WHERE at < ?", (after(days=-365),))
        for row in self._all("SELECT person, therapist FROM share WHERE ends < ?", now()):
            self.unshare(row["person"], row["therapist"])
        return len(gone)

    # ------------------------------------------------------------ signed-in phones
    def sign_in(self, account_id: int, hours: float) -> str:
        token = secrets.token_urlsafe(32)
        with self._write() as db:
            db.execute("INSERT INTO session VALUES (?,?,?,?)", (_hash(token), account_id, now(), after(hours=hours)))
        return token

    def by_session(self, token: str, hours: float | None = None):
        account = self._one("SELECT a.* FROM session s JOIN account a ON a.id = s.account WHERE s.token_hash = ? AND s.ends > ?", _hash(token), now())
        if account and account["seen"][:10] != now()[:10]:  # one write a day is enough
            with self._write() as db:
                db.execute("UPDATE account SET seen = ? WHERE id = ?", (now(), account["id"]))
        return account

    def sign_out(self, token: str) -> None:
        with self._write() as db:
            db.execute("DELETE FROM session WHERE token_hash = ?", (_hash(token),))

    def sign_out_others(self, account_id: int, token: str) -> int:
        with self._write() as db:
            return db.execute("DELETE FROM session WHERE account = ? AND token_hash != ?", (account_id, _hash(token))).rowcount

    # ------------------------------------------------------------ consent and who looked
    def consent(self, person: int, what: str, given: bool, wording: str, lang: str) -> None:
        with self._write() as db:
            db.execute("INSERT INTO consent (person, what, given, wording, lang, at) VALUES (?,?,?,?,?,?)", (person, what, given, wording, lang, now()))
            if what == "send_audio":
                db.execute("UPDATE account SET send_audio = ? WHERE id = ?", (given, person))

    def consents(self, person: int):
        return self._all("SELECT what, given, wording, lang, at FROM consent WHERE person = ? ORDER BY id", person)

    def log_open(self, person: int, who: str, what: str) -> None:
        with self._write() as db:
            recent = db.execute("SELECT 1 FROM opened WHERE person = ? AND who = ? AND what = ? AND at > ?", (person, who, what, after(hours=-1))).fetchone()
            if not recent:
                db.execute("INSERT INTO opened (person, who, what, at) VALUES (?,?,?,?)", (person, who, what, now()))

    def opened(self, person: int, most: int = 20):
        return self._all("SELECT who, what, at FROM opened WHERE person = ? ORDER BY id DESC LIMIT ?", person, most)

    # ------------------------------------------------------------ sharing
    def therapist_with(self, invite: str):
        return self._one("SELECT id, name, enrolled FROM account WHERE invite = ? AND role = 'therapist'", invite.replace("-", "").replace(" ", "").upper())

    def share(self, person: int, therapist: int, days: int) -> None:
        with self._write() as db:
            db.execute("INSERT INTO share VALUES (?,?,?,?) ON CONFLICT DO UPDATE SET ends = excluded.ends", (person, therapist, now(), after(days=days)))

    def unshare(self, person: int, therapist: int) -> None:
        with self._write() as db:
            db.execute("DELETE FROM share WHERE person = ? AND therapist = ?", (person, therapist))
            db.execute("UPDATE account SET limits = NULL, limits_by = NULL WHERE id = ? AND limits_by = ?", (person, therapist))

    def therapists_of(self, person: int):
        return self._all("SELECT a.id, a.name, s.ends FROM share s JOIN account a ON a.id = s.therapist WHERE s.person = ? AND s.ends > ?", person, now())

    def people_of(self, therapist: int):
        return self._all("SELECT a.* FROM share s JOIN account a ON a.id = s.person WHERE s.therapist = ? AND s.ends > ? ORDER BY a.name, a.id", therapist, now())

    def can_see(self, therapist: int, person: int) -> bool:
        return self._one("SELECT 1 AS yes FROM share WHERE therapist = ? AND person = ? AND ends > ?", therapist, person, now()) is not None

    def set_limits(self, person: int, therapist: int, limits: dict[str, Any]) -> None:
        with self._write() as db:
            db.execute("UPDATE account SET limits = ?, limits_by = ? WHERE id = ?", (json.dumps(limits), therapist, person))

    def limits_of(self, person: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
        """The therapist's limits and name, only while that therapist may still see the person."""
        if not person["limits"] or not person["limits_by"] or not self.can_see(person["limits_by"], person["id"]):
            return None, None
        return json.loads(person["limits"]), self.account(person["limits_by"])["name"]

    def add_note(self, person: int, therapist: str, text: str) -> None:
        with self._write() as db:
            db.execute("INSERT INTO note (person, therapist, made, text) VALUES (?,?,?,?)", (person, therapist, now(), text))

    def notes(self, person: int):
        return self._all("SELECT made, text, therapist FROM note WHERE person = ? ORDER BY id DESC", person)

    # ------------------------------------------------------------ visits
    def start_visit(self, person: int, level: int, before: str, medicine: str | None, plan: list, started: str | None = None) -> int:
        with self._write() as db:
            return db.execute(
                "INSERT INTO visit (person, started, level, before, medicine, plan) VALUES (?,?,?,?,?,?)",
                (person, started or now(), level, before, medicine, json.dumps(plan, ensure_ascii=False)),
            ).lastrowid

    def visit(self, visit_id: int):
        row = self._one("SELECT * FROM visit WHERE id = ?", visit_id)
        if row:
            row["plan"] = json.loads(row["plan"])
        return row

    def finish_visit(self, visit_id: int, comfort: str, finished: str | None = None) -> bool:
        with self._write() as db:
            return db.execute("UPDATE visit SET finished = ?, after = ? WHERE id = ? AND finished IS NULL", (finished or now(), comfort, visit_id)).rowcount == 1

    def visits(self, person: int):
        return self._all(
            "SELECT id, started, finished, level, before, after, medicine,"
            " (SELECT COUNT(*) FROM recording r WHERE r.visit = visit.id) AS recordings FROM visit WHERE person = ? ORDER BY started, id", person)

    # ------------------------------------------------------------ recordings
    def add_recording(self, visit: int, *, take: str | None = None, step: str, kind: str, device: str, measured: dict, problems: list[str],
                      met: bool | None = None, felt: int | None = None, caught: int | None = None, words: int | None = None,
                      made: str | None = None, answer: Callable[[int], dict[str, Any]] | None = None) -> int | None:
        """``None`` when this take is already stored (the phone sent it twice).

        ``answer`` works out what the phone is told.  It is kept in the same step as the recording, so a
        repeated upload gets the same answer, and a crash can never leave one without the other.
        """
        with self._write() as db:
            row = db.execute(
                "INSERT INTO recording (visit, take, step, kind, device, made, measured, problems, met, felt, caught, words)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT (visit, take) DO NOTHING",
                (visit, take or secrets.token_hex(8), step, kind, device, made or now(), json.dumps(measured), json.dumps(problems), met, felt, caught, words),
            )
            if row.rowcount != 1:
                return None
            recording = row.lastrowid
            if answer:
                db.execute("UPDATE recording SET answer = ? WHERE id = ?", (json.dumps(answer(recording), ensure_ascii=False), recording))
            return recording

    def answer_for(self, visit: int, take: str) -> dict[str, Any] | None:
        row = self._one("SELECT answer FROM recording WHERE visit = ? AND take = ?", visit, take)
        return json.loads(row["answer"]) if row and row["answer"] else None

    def tries(self, visit: int, step: str) -> int:
        return self._one("SELECT COUNT(*) AS n FROM recording WHERE visit = ? AND step = ?", visit, step)["n"]

    def set_felt(self, recording: int, person: int, felt: int) -> bool:
        with self._write() as db:
            return db.execute(
                "UPDATE recording SET felt = ? WHERE id = ? AND felt IS NULL AND visit IN (SELECT id FROM visit WHERE person = ?)",
                (felt, recording, person)).rowcount == 1

    def recordings(self, person: int):
        rows = self._all(
            "SELECT r.id, r.visit, r.step, r.kind, r.device, r.made, r.measured, r.problems, r.met, r.felt, r.caught, r.words, v.started"
            " FROM recording r JOIN visit v ON v.id = r.visit WHERE v.person = ? ORDER BY v.started, r.id", person)
        # which text was read aloud: another text gives other numbers, even from the same voice
        texts = {v["id"]: next((s["text"] for s in json.loads(v["plan"]) if s["id"] == "reading"), "")
                 for v in self._all("SELECT id, plan FROM visit WHERE person = ?", person)}
        for row in rows:
            row["reading"] = texts[row["visit"]]
            row["measured"], row["problems"] = json.loads(row["measured"]), json.loads(row["problems"])
        return rows
