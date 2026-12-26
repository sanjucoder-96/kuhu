"""Pack what may be published, and refuse when something in it may not be.

    python scripts/release.py kuhu.zip

Only files that git knows at the last commit are packed.  ``problems`` is also run by the tests.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SOUND = {".wav", ".mp3", ".flac", ".ogg", ".opus", ".m4a", ".aac", ".webm", ".sph", ".aiff", ".raw", ".pcm", ".f32", ".npy", ".npz"}
RECORDS = {".db", ".sqlite", ".sqlite3", ".db-journal", ".pem", ".key"}
#: all that belongs beside the folders; anything else at the top was left there by mistake
TOP = {"README.md", "LICENSE", ".env.example", ".gitignore", "pyproject.toml", "requirements.txt", "requirements-dev.txt", "requirements-bench.txt"}
KEY = re.compile(rb"\bsk_[A-Za-z0-9_-]{16,}|SARVAM_API_KEY[ \t]*=[ \t]*[\"']?[A-Za-z0-9_-]{16,}|-----BEGIN [A-Z ]*PRIVATE KEY")


def tracked() -> list[str]:
    return subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip("\0").split("\0")


def problems(names: list[str], root: Path = ROOT) -> list[str]:
    """Why these files may not be published, one line each."""
    from bench.recordings import SETS

    closed = {s.title for s in SETS.values() if s.restricted}
    found = []
    for name in names:
        path, content = Path(name), (root / name).read_bytes()
        if len(path.parts) == 1 and name not in TOP:
            found.append(f"{name}: does not belong at the top of the project")
        if path.suffix.lower() in SOUND:
            found.append(f"{name}: a sound file; recordings stay with their publishers")
        if path.suffix.lower() in RECORDS or (path.name.startswith(".env") and path.name != ".env.example"):
            found.append(f"{name}: may hold somebody's records or a secret")
        if name.startswith("bench/restricted/"):
            found.append(f"{name}: rests on recordings for academic use only")
        if KEY.search(content):
            found.append(f"{name}: looks as if it holds a key")
        if path.suffix == ".json" and "results" in path.parts and path.name != "index.json":
            sets = json.loads(content).get("sets")
            if sets is None:
                found.append(f"{name}: does not say which recordings it rests on")
            elif used := closed & {s["name"] for s in sets}:
                found.append(f"{name}: rests on {', '.join(used)}, which is for academic use only")
    return found


def main(target: str) -> int:
    if subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, check=True, capture_output=True).stdout:
        print("Commit or put away your changes first: only committed files are packed.")
        return 1
    names = tracked()
    wrong = problems(names)
    if wrong:
        print("Nothing was packed:", *wrong, sep="\n  ")
        return 1
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as packed:
        for name in names:
            packed.write(ROOT / name, f"kuhu/{name}")
    print(f"{target}: {len(names)} files, {Path(target).stat().st_size / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
