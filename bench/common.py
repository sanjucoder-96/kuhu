"""Shared pieces of the benchmarks: finding recordings, mixing sound, and saving results.

Recordings are never part of this repository.  ``python -m bench.fetch`` downloads them from
their publishers into ``bench/data`` (or ``KUHU_BENCH_DATA``) and checks what it can.
"""

from __future__ import annotations

import json
import os
import platform
import subprocess
import sys
import time
import warnings
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("KUHU_BENCH_DATA") or ROOT / "bench" / "data")
RESULTS = ROOT / "app" / "static" / "evidence" / "results"
#: results from sets that are for academic use only; never published, never committed
RESTRICTED = ROOT / "bench" / "restricted"
RATE = 16000
LANGS = {"hi": "hi_in", "te": "te_in", "en": "en_us"}

warnings.filterwarnings("ignore", module="librosa")


def load(path: str | Path, peak: float | None = 0.3) -> np.ndarray:
    """One channel at 16 kHz.  ``peak`` rescales; None keeps the original level."""
    import soundfile

    x, rate = soundfile.read(path, always_2d=True)
    x = x.mean(1)
    if rate != RATE:
        import librosa

        x = librosa.resample(x, orig_sr=rate, target_sr=RATE)
    return x if peak is None else x * peak / max(1e-9, np.abs(x).max())


def volunteers(part: str, each: int) -> list[tuple[str, Path]]:
    """FLEURS recordings.  Thresholds were chosen on "tune" only; results use "test"."""
    chosen = []
    for lang, folder in LANGS.items():
        files = sorted((DATA / "fleurs" / folder).glob("*.wav"))
        half = len(files) // 2
        files = files[:half] if part == "tune" else files[half:]
        chosen += [(lang, f) for f in files[:each]]
    if not chosen:
        raise SystemExit("No recordings found. Run: python -m bench.fetch fleurs")
    return chosen


def with_room(x: np.ndarray, seed: int, before: float = 0.7, after: float = 1.5) -> np.ndarray:
    """Add the quiet moments that the app's recorder keeps before and after speech, at the
    recording's own background level."""
    from app.acoustics import _power_db

    rng = np.random.default_rng(seed)
    level = 10 ** (float(np.clip(np.percentile(_power_db(x), 3), -85, -50)) / 20)
    return np.r_[rng.normal(0, level, int(before * RATE)), x, rng.normal(0, level, int(after * RATE))]


def active_rms(x: np.ndarray) -> float:
    from app.acoustics import _power_db

    db = _power_db(x)
    return float(np.sqrt((10 ** (db[db > np.percentile(db, 97) - 25] / 10)).mean()))


def slice_noise(noise: np.ndarray, length: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    while len(noise) < length + RATE:
        noise = np.r_[noise, noise]
    at = int(rng.integers(0, len(noise) - length))
    return noise[at : at + length]


def spread(errors) -> dict[str, float | int]:
    e = np.abs(np.asarray([v for v in errors if v is not None], float))
    if not len(e):
        return {"n": 0}
    return {"n": len(e), "median": round(float(np.median(e)), 4), "p95": round(float(np.percentile(e, 95)), 4), "worst": round(float(e.max()), 4)}


def each(function, items, workers: int | None = None) -> list:
    with ProcessPoolExecutor(workers or min(4, os.cpu_count() or 1)) as pool:
        return list(pool.map(function, items, chunksize=max(1, len(items) // 64)))


def save(name: str, evidence: str, about: str, rows, *, started: float, limits: list[str], sets: tuple[str, ...] = (), **more) -> None:
    """``evidence`` says what kind of proof this is: simulated, synthetic, volunteers, patients or service (live Sarvam).
    ``sets`` are the recordings it rests on; one restricted set is enough to keep the result private."""
    from bench.recordings import SETS

    assert evidence in ("simulated", "synthetic", "volunteers", "patients", "service")
    folder = RESTRICTED if any(SETS[s].restricted for s in sets) else RESULTS
    folder.mkdir(parents=True, exist_ok=True)
    versions = {}
    from importlib.metadata import PackageNotFoundError, version

    for package in ("numpy", "praat-parselmouth", "librosa", "silero-vad", "pyroomacoustics", "sarvamai"):
        try:
            versions[package] = version(package)
        except PackageNotFoundError:
            pass
    data = {
        "name": name, "evidence": evidence, "about": about, "limits": limits,
        "sets": [{"name": SETS[s].title, "licence": SETS[s].licence, "source": SETS[s].source} for s in sets], **more, "rows": rows,
        "run": {"command": f"python -m bench.{Path(sys.argv[0]).stem}", "at": datetime.now(UTC).isoformat(timespec="minutes"),
                "seconds": round(time.time() - started, 1), "python": platform.python_version(), "packages": versions},
    }
    path = folder / f"{name}.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    index()
    print(f"saved {path.relative_to(ROOT)}")


def index() -> None:
    """The list that the evidence page starts from."""
    names = sorted(f.stem for f in RESULTS.glob("*.json") if f.stem != "index")
    (RESULTS / "index.json").write_text(json.dumps(names) + "\n", encoding="utf-8")


def chrome() -> str:
    return os.environ.get("CHROME", "/usr/bin/google-chrome")


def espeak(voice: str, speed: int, text: str) -> np.ndarray:
    import io

    import soundfile

    wav = subprocess.run(["espeak-ng", "-v", voice, "-s", str(speed), "--stdout", text], check=True, capture_output=True).stdout
    x, rate = soundfile.read(io.BytesIO(wav))
    return np.interp(np.arange(0, len(x) / rate, 1 / RATE), np.arange(len(x)) / rate, x)
