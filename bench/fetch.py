"""Download recordings from their publishers.

    python -m bench.fetch                 what there is, and what is already here
    python -m bench.fetch fleurs noise    enough for most benchmarks (about 5 GB pass through, 0.3 GB stay)
    python -m bench.fetch mdvr            people with Parkinson's (0.6 GB)
    python -m bench.fetch avid            healthy people speaking softly to very loudly, with true levels (2.4 GB)
    python -m bench.fetch ucla bengali    measurements of 100 people on three days; people after a stroke, Bengali (0.3 GB)
    python -m bench.fetch torgo --academic   people with dysarthria (10 GB pass through; academic, non-profit use only)

Archives are opened with care: only sound files come out, under names made here, never outside
their own folder.  Read each set's licence at its source before using it for anything else.
"""

from __future__ import annotations

import hashlib
import re
import shutil
import sys
import tarfile
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath

from bench.common import DATA
from bench.recordings import SETS, chosen, recordings

FLEURS_EACH = 120
MDVR = ("https://zenodo.org/records/2867216/files/26_29_09_2017_KCL.zip?download=1", "98c51bdd2b092b93f8bb038dea4505fa")
AVID = "https://zenodo.org/records/10524873/files"
UCLA = "https://zenodo.org/records/3308312/files"
BENGALI = ("https://zenodo.org/records/21863777/files/Patient%20Data.zip?download=1", "c2b0b71f5599d0c2a0f64bd03ed9dcb0")
TORGO = [f"https://www.cs.toronto.edu/~complingweb/data/TORGO/{part}.tar.bz2" for part in ("F", "FC", "M", "MC")]
ITALIAN = "https://huggingface.co/datasets/birgermoell/Italian_Parkinsons_Voice_and_Speech"


def safe(name: str) -> Path | None:
    """The place for a sound file inside an archive, or None for anything else."""
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or path.suffix.lower() != ".wav" or path.name.startswith("._"):
        return None
    return Path(*(re.sub(r"[^\w .'()-]", "_", part) for part in path.parts))


def unpack_tar(stream, mode: str, folder: Path, want=lambda name: True, most: int | None = None) -> int:
    kept = 0
    with tarfile.open(fileobj=stream, mode=mode) as archive:
        for member in archive:
            place = safe(member.name) if member.isfile() else None
            if place and want(member.name):
                out = folder / place
                out.parent.mkdir(parents=True, exist_ok=True)
                with archive.extractfile(member) as source, out.open("wb") as target:
                    shutil.copyfileobj(source, target)
                kept += 1
                if kept == most:
                    break
    return kept


def unpack_zip(path: Path, folder: Path, to=lambda place: place) -> None:
    with zipfile.ZipFile(path) as archive:
        for member in archive.infolist():
            place = safe(member.filename)
            place = to(place) if place and not member.is_dir() else None
            if place:
                out = folder / place
                out.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(member) as source, out.open("wb") as target:
                    shutil.copyfileobj(source, target)


def download(url: str, path: Path, md5: str | None = None) -> Path:
    if not path.exists():
        part = path.with_suffix(".part")
        path.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(url, timeout=60) as source, part.open("wb") as target:
            shutil.copyfileobj(source, target, 1 << 20)
        part.rename(path)
    if md5:
        with path.open("rb") as file:
            found = hashlib.file_digest(file, "md5").hexdigest()
        if found != md5:
            raise SystemExit(f"{path} is damaged or was changed (md5 {found}). Delete it and try again.")
    return path


def fleurs() -> None:
    for lang in ("hi_in", "te_in", "en_us"):
        folder = DATA / "fleurs" / lang
        if len(list(folder.glob("*.wav"))) >= FLEURS_EACH:
            continue
        temporary = DATA / "fleurs" / f"{lang}.new"
        # the archive is read as it arrives and dropped as soon as there are enough recordings
        with urllib.request.urlopen(SETS["fleurs"].source.format(lang=lang), timeout=60) as stream:
            unpack_tar(stream, "r|gz", temporary, lambda name: "/dev/" in name or "dev_" in name, FLEURS_EACH)
        folder.mkdir(parents=True, exist_ok=True)
        for f in temporary.rglob("*.wav"):
            f.replace(folder / f"dev_{f.name.removeprefix('dev_')}")
        shutil.rmtree(temporary)


def from_github(name: str, place: str, files: list[str]) -> None:
    for file in files:
        download(f"https://raw.githubusercontent.com/{place}/{file}", DATA / name / file)


def noise() -> None:
    kinds = {"AirConditioner": range(1, 11), "AirportAnnouncements": range(1, 5), "Babble": range(1, 9), "CopyMachine": (1, 2), "Munching": range(1, 9),
             "Neighbor": (1, 2, 3, 4, 5, 6, 7, 9), "ShuttingDoor": range(1, 9), "Typing": (1, 2), "VacuumCleaner": (1,)}
    from_github("noise", "microsoft/MS-SNSD/fe61c4ba0d9ac8dd7e23d719cc79f8947e1dc742/noise_test", [f"{kind}_{n}.wav" for kind, numbers in kinds.items() for n in numbers])


def mdvr() -> None:
    unpack_zip(download(MDVR[0], DATA / "archives" / "mdvr.zip", MDVR[1]), DATA / "mdvr")


def torgo() -> None:
    def part(url: str) -> None:
        done = DATA / "torgo" / f"{url.split('/')[-1]}.done"
        if not done.exists():
            with urllib.request.urlopen(url, timeout=60) as stream:
                unpack_tar(stream, "r|bz2", DATA / "torgo", lambda name: "wav_headMic" in name or "wav_arrayMic" in name)
            done.touch()

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(part, TORGO))


def avid() -> None:
    """2.4 GB.  The levels come in separate tables."""
    archive = download(f"{AVID}/Repositoty%202,full%20band.zip?download=1", DATA / "archives" / "avid.zip", "c6bb942c1991f2f5c0f692d5b843ac32")
    unpack_zip(archive, DATA / "avid", lambda place: Path(place.parent.name, place.name) if place.parent.name in ("SENT", "PARA") else None)
    for part in ("SENT", "PARA"):
        download(f"{AVID}/Metadata_with_labels_{part}_fullband.csv?download=1", DATA / "avid" / f"{part}.csv")


def ucla() -> None:
    for name, md5 in (("Females", "f7e6257238a2dfe50373d0d78b0c1ade"), ("Males", "708a595491dd845efc84a33eced5313a")):
        download(f"{UCLA}/50%20{name}%20Reading%20Data.txt?download=1", DATA / "ucla" / f"{name}.txt", md5)


def bengali() -> None:
    unpack_zip(download(BENGALI[0], DATA / "archives" / "aphasiabd.zip", BENGALI[1]), DATA / "bengali")


def by_hand(name: str, how: str):
    return lambda: print(f"{SETS[name].title}: {how}\n  Put the sound files under {DATA / name}, keeping the folders as they are.")


GET = {"fleurs": fleurs, "noise": noise, "mdvr": mdvr, "torgo": torgo,
       "italian": by_hand("italian", f"download it from {ITALIAN} or {SETS['italian'].source}"), "avid": avid, "ucla": ucla, "bengali": bengali}


def main(names: list[str]) -> None:
    for name in chosen(names, ()):
        print(f"{SETS[name].title} ({SETS[name].licence}) from {SETS[name].source}")
        GET[name]()
    for name, one in SETS.items():
        here = sum(1 for _ in recordings(name)) or len(list((DATA / name).glob("*.wav")))
        print(f"{name:9} {f'{here} files here' if here else 'not here':16} {one.evidence:11} {one.licence:34} {one.about}")


if __name__ == "__main__":
    main(sys.argv[1:])
