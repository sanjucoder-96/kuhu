"""Look after the file with everybody's records.

    python -m app.records check                 is it whole?
    python -m app.records backup FILE           a copy that is safe to make while Kuhu runs ("-" writes to the screen's pipe)
    python -m app.records restore FILE          put a copy back; Kuhu must be stopped, and the present file is kept beside it

A backup is health data: encrypt it, and delete old ones.  Someone who deletes their account is still in the
backups made before that, so do not keep them longer than the time you promise.
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from .config import load
from .store import SCHEMA_VERSION


def problems(path: str | Path) -> str | None:
    """What is wrong with this file, or None."""
    if not Path(path).is_file():
        return "there is no such file"
    db = sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True)
    try:
        if db.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
            return "it was not made by this version of Kuhu"
        found = db.execute("PRAGMA integrity_check(1)").fetchone()[0]
        if found != "ok":
            return "it is damaged"
        return "some records point nowhere" if db.execute("PRAGMA foreign_key_check").fetchone() else None
    except sqlite3.DatabaseError:
        return "it is damaged, or it is no record file"
    finally:
        db.close()


def backup(source: str | Path, target: Path) -> None:
    """A whole copy, even when someone is practising at this moment."""
    os.close(os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))  # never over an older one
    a, b = sqlite3.connect(source), sqlite3.connect(target)
    try:
        a.backup(b)
    finally:
        a.close(), b.close()


def restore(copy: Path, place: Path) -> Path | None:
    """Returns where the file that was there before has gone."""
    kept = None
    part = place.with_name(place.name + ".new")
    shutil.copyfile(copy, part)
    os.chmod(part, 0o600)
    if place.exists():
        kept = place.with_name(f"{place.name}.before-{datetime.now(UTC):%Y%m%d-%H%M%S}")
        place.rename(kept)
    journal = place.with_name(place.name + "-journal")
    if journal.exists():  # it belongs to the old file and would spoil the new one
        journal.rename(f"{kept or place}-journal")
    part.rename(place)
    return kept


def main(words: list[str]) -> int:
    here = Path(load().database)
    if words == ["check"]:
        wrong = problems(here)
        print(f"{here}: {wrong or 'whole'}")
        return 1 if wrong else 0
    if len(words) != 2 or words[0] not in ("backup", "restore"):
        print(__doc__)
        return 2
    if words[0] == "backup":
        if not here.is_file():
            print(f"{here}: there is no such file", file=sys.stderr)
            return 1
        if words[1] == "-":
            with tempfile.TemporaryDirectory() as folder:
                backup(here, Path(folder) / "copy")
                sys.stdout.buffer.write((Path(folder) / "copy").read_bytes())
            return 0
        try:
            backup(here, Path(words[1]))
        except FileExistsError:
            print(f"{words[1]} exists already; choose another name", file=sys.stderr)
            return 1
        wrong = problems(words[1])
        print(f"{words[1]}: {wrong or 'whole'}")
        return 1 if wrong else 0
    wrong = problems(words[1])
    if wrong:
        print(f"{words[1]} was not used: {wrong}", file=sys.stderr)
        return 1
    kept = restore(Path(words[1]), here)
    print(f"restored to {here}" + (f"; the file from before is {kept}" if kept else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
