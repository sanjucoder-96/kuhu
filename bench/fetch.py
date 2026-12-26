"""Download recordings from their publishers.

    python -m bench.fetch                 what there is, and what is already here
    python -m bench.fetch fleurs noise    enough for most benchmarks (about 5 GB pass through, 0.3 GB stay)
    python -m bench.fetch mdvr            people with Parkinson's (0.6 GB)
    python -m bench.fetch avid            healthy people speaking softly to very loudly, with true levels (2.4 GB)
    python -m bench.fetch ucla bengali    measurements of 100 people on three days; people after a stroke, Bengali (0.3 GB)
    python -m bench.fetch svd emozionalmente   dysarthria and other voice disorders; moods, recorded at home (0.7 GB)
    python -m bench.fetch svd2 emozionalmente2 subesco hesd   other people from the same two sets, and two more: moods in Bengali,
                                          and older speakers in Henan (3 GB pass through, 1 GB stays)
    python -m bench.fetch torgo --academic   people with dysarthria (10 GB pass through; academic, non-profit use only)

Archives are opened with care: only sound files come out, under names made here, never outside
their own folder.  Read each set's licence at its source before using it for anything else.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
import shutil
import sys
import tarfile
import time
import unicodedata
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath

import numpy as np

from bench.common import DATA
from bench.recordings import SETS, chosen, recordings

FLEURS_EACH = 120
MDVR = ("https://zenodo.org/records/2867216/files/26_29_09_2017_KCL.zip?download=1", "98c51bdd2b092b93f8bb038dea4505fa")
AVID = "https://zenodo.org/records/10524873/files"
UCLA = "https://zenodo.org/records/3308312/files"
BENGALI = ("https://zenodo.org/records/21863777/files/Patient%20Data.zip?download=1", "c2b0b71f5599d0c2a0f64bd03ed9dcb0")
TORGO = [f"https://www.cs.toronto.edu/~complingweb/data/TORGO/{part}.tar.bz2" for part in ("F", "FC", "M", "MC")]
ITALIAN = "https://huggingface.co/datasets/birgermoell/Italian_Parkinsons_Voice_and_Speech"
SVD = "https://zenodo.org/records/16874898/files"
#: archive in the Saarbruecken database -> (group here, most people to take)
SVD_PARTS = {
    "Dysarthrophonie": ("dysarthria", 100), "Amyotrophe Lateralsklerose": ("dysarthria", 100), "Bulbärparalyse": ("dysarthria", 100), "Morbus Parkinson": ("parkinson", 100),
    "Spasmodische Dysphonie": ("voice disorder", 100), "Zentral-laryngale Bewegungsstörung": ("voice disorder", 100), "Vox senilis": ("voice disorder", 60), "healthy": ("control", 80),
}
#: other people of the same database, for a second test: weak voices, and healthy ones
SVD2_PARTS = {
    "Hypofunktionelle Dysphonie": ("weak voice", 100), "Hypotone Dysphonie": ("weak voice", 100), "Phonasthenie": ("weak voice", 100), "Internusschwäche": ("weak voice", 100),
    "Psychogene Mikrophonie": ("weak voice", 100), "Rekurrensparese": ("weak voice", 60), "healthy": ("control", 80),
}
SUBESCO = ("https://zenodo.org/records/4526477/files/SUBESCO.zip?download=1", "13d702cf944bf54d70d66bffc036ed7a")
HESD = ("https://zenodo.org/records/22674064/files/HESD_v1.0.zip?download=1", "976dfd83abfc03875cbc40d4e14a2380")
EMOZIONALMENTE = ("https://zenodo.org/records/12616095/files/emozionalmente.zip?download=1", "398c6502dd2b0e1e810f927c12897547")


def safe(name: str, kinds: tuple[str, ...] = (".wav",)) -> Path | None:
    """The place for a sound file inside an archive, or None for anything else."""
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or path.suffix.lower() not in kinds or path.name.startswith("._"):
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


def unpack_zip(path: Path, folder: Path, to=lambda place: place, kinds: tuple[str, ...] = (".wav",)) -> None:
    with zipfile.ZipFile(path) as archive:
        for member in archive.infolist():
            place = safe(member.filename, kinds)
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


def of_avid(place: Path) -> Path | None:
    """Where a file of the archive belongs: the recordings by part, and the two tables with their true levels."""
    if place.parent.name in ("SENT", "PARA"):
        return Path(place.parent.name, place.name)
    return next((Path(f"{part}.csv") for part in ("SENT", "PARA") if place.name == f"Metadata_with_labels_{part}_fullband.csv"), None)


def avid() -> None:
    """2.4 GB."""
    unpack_zip(download(f"{AVID}/Repositoty%202,full%20band.zip?download=1", DATA / "archives" / "avid.zip", "c6bb942c1991f2f5c0f692d5b843ac32"), DATA / "avid", of_avid, (".wav", ".csv"))


def ucla() -> None:
    for name, md5 in (("Females", "f7e6257238a2dfe50373d0d78b0c1ade"), ("Males", "708a595491dd845efc84a33eced5313a")):
        download(f"{UCLA}/50%20{name}%20Reading%20Data.txt?download=1", DATA / "ucla" / f"{name}.txt", md5)


def bengali() -> None:
    unpack_zip(download(BENGALI[0], DATA / "archives" / "aphasiabd.zip", BENGALI[1]), DATA / "bengali")


class Remote(io.RawIOBase):
    """A file on a web server, read piece by piece, so that a few recordings can be taken out of a large archive."""

    def __init__(self, url: str):
        self.url, self.at, self.size = url, 0, 0
        self._ask(0, 0)

    def _ask(self, first: int, last: int) -> bytes:
        for pause in (2, 10, 30, 0):  # a busy server answers late or not at all
            try:
                with urllib.request.urlopen(urllib.request.Request(self.url, headers={"Range": f"bytes={first}-{last}"}), timeout=30) as answer:
                    self.size = int(answer.headers["Content-Range"].split("/")[1])
                    return answer.read()
            except OSError:
                if not pause:
                    raise
                time.sleep(pause)
        raise OSError(self.url)

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self.at

    def seek(self, offset: int, whence: int = 0) -> int:
        self.at = offset + (0, self.at, self.size)[whence]
        return self.at

    def readinto(self, buffer) -> int:
        length = min(len(buffer), self.size - self.at)
        if length <= 0:
            return 0
        data = self._ask(self.at, self.at + length - 1)
        buffer[: len(data)] = data
        self.at += len(data)
        return len(data)


def read_nsp(data: bytes) -> tuple[np.ndarray, int]:
    """First channel of a recording in Kay Elemetrics' format: "FORMDS16", then parts of name, length and content."""
    if data[:8] != b"FORMDS16":
        raise ValueError("not an NSP file")
    at, rate = 12, 0
    while at + 8 <= len(data):
        name, size = data[at : at + 4], int.from_bytes(data[at + 4 : at + 8], "little")
        if name in (b"HEDR", b"HDR8"):
            rate = int.from_bytes(data[at + 28 : at + 32], "little")
        elif name in (b"SDA_", b"SD_A", b"SDAB"):
            sound = np.frombuffer(data[at + 8 : at + 8 + size // 2 * 2], "<i2")
            return (sound[::2] if name == b"SDAB" else sound), rate
        at += 8 + size + size % 2
    raise ValueError("no sound in the file")


def svd(name: str = "svd", parts: dict = SVD_PARTS, without: str = "") -> None:
    """The greeting and the row of vowels of each person's first visit; the archives hold 38 GB.

    ``without`` names a set whose people are left out.
    """
    import soundfile

    known = {f.name.split("_")[0] for f in (DATA / without).glob("*/S*.wav")} if without else set()

    def part(item) -> None:
        archive_name, (group, most) = item
        done = DATA / name / f"{archive_name}.done"
        if done.exists():
            return
        address = f"{SVD}/{urllib.parse.quote(unicodedata.normalize('NFD', archive_name))}.zip?download=1"
        def opened() -> zipfile.ZipFile:
            return zipfile.ZipFile(io.BufferedReader(Remote(address), 1 << 18))

        with opened() as archive:
            inside = {PurePosixPath(n).name: n for n in archive.namelist() if n.endswith(".nsp")}
            people = {}
            for row in csv.DictReader(io.StringIO(archive.read("overview.csv").decode("utf-8-sig"))):
                if f"{row['AufnahmeID']}-phrase.nsp" in inside:
                    people.setdefault(int(row["SprecherID"]), int(row["AufnahmeID"]))
        some = sorted((person, visit) for person, visit in people.items() if f"S{person:04}" not in known)
        wanted = []
        for person, visit in [some[i] for i in sorted(set(np.linspace(0, len(some) - 1, min(most, len(some))).round().astype(int)))]:
            for ours, theirs in (("phrase", "phrase"), ("vowels", "iau")):
                out = DATA / name / group / f"S{person:04}_{ours}.wav"
                # somebody with two diagnoses lies in two archives: the first one counts
                if f"{visit}-{theirs}.nsp" in inside and not list((DATA / name).glob(f"*/{out.name}")):
                    wanted.append((out, inside[f"{visit}-{theirs}.nsp"]))

        def take(files) -> None:
            with opened() as archive:
                for out, theirs in files:
                    out.parent.mkdir(parents=True, exist_ok=True)
                    sound, rate = read_nsp(archive.read(theirs))
                    soundfile.write(out, sound, rate, subtype="PCM_16")

        with ThreadPoolExecutor(4) as pool:
            list(pool.map(take, [wanted[i::4] for i in range(4) if wanted[i::4]]))
        done.touch()

    (DATA / name).mkdir(parents=True, exist_ok=True)
    for item in parts.items():
        part(item)


def svd2() -> None:
    svd()
    svd("svd2", SVD2_PARTS, without="svd")


def emozionalmente(name: str = "emozionalmente", split: str = "test") -> None:
    """The part its authors set aside for tests (or for development), one folder for each actor."""
    archive = download(EMOZIONALMENTE[0], DATA / "archives" / "emozionalmente.zip", EMOZIONALMENTE[1])
    with zipfile.ZipFile(archive) as inside:
        rows = list(csv.DictReader(io.StringIO(inside.read(f"emozionalmente/metadata/split/{split}.csv").decode("utf-8-sig"))))
        number = {actor: n for n, actor in enumerate(sorted({r["actor"] for r in rows}))}
        for r in rows:
            place = safe(f"A{number[r['actor']]:03}/{r['emotion_expressed']}_{r['file_name']}")
            if place:
                out = DATA / name / place
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(inside.read(f"emozionalmente/audio/{r['file_name']}"))


def subesco() -> None:
    """The first take of every sentence in every mood, 20 actors; F_01_NAME_S_10_ANGRY_1.wav becomes F01/angry_10.wav."""
    def ours(place: Path) -> Path | None:
        found = re.fullmatch(r"([FM])_(\d+)_\w+?_S_(\d+)_([A-Z]+)_1\.wav", place.name)
        return Path(f"{found[1]}{found[2]}", f"{found[4].lower()}_{int(found[3]):02}.wav") if found else None

    unpack_zip(download(SUBESCO[0], DATA / "archives" / "subesco.zip", SUBESCO[1]), DATA / "subesco", ours)


def hesd() -> None:
    """The first 20 sentences in every mood, 8 older speakers; S001/ANX/1_ANX_Q001.wav becomes S001/anx_001.wav."""
    def ours(place: Path) -> Path | None:
        found = re.fullmatch(r"\d_([A-Z]+)_Q(\d+)\.wav", place.name)
        return Path(place.parts[-3], f"{found[1].lower()}_{found[2]}.wav") if found and int(found[2]) <= 20 else None

    unpack_zip(download(HESD[0], DATA / "archives" / "hesd.zip", HESD[1]), DATA / "hesd", ours)


def by_hand(name: str, how: str):
    return lambda: print(f"{SETS[name].title}: {how}\n  Put the sound files under {DATA / name}, keeping the folders as they are.")


GET = {"fleurs": fleurs, "noise": noise, "mdvr": mdvr, "torgo": torgo,
       "italian": by_hand("italian", f"download it from {ITALIAN} or {SETS['italian'].source}"), "avid": avid, "ucla": ucla, "bengali": bengali, "svd": svd, "emozionalmente": emozionalmente,
       "svd2": svd2, "emozionalmente2": lambda: emozionalmente("emozionalmente2", "dev"), "subesco": subesco, "hesd": hesd}


def main(names: list[str]) -> None:
    for name in chosen(names, ()):
        print(f"{SETS[name].title} ({SETS[name].licence}) from {SETS[name].source}")
        GET[name]()
    for name, one in SETS.items():
        here = sum(1 for _ in recordings(name)) or len(list((DATA / name).glob("*.wav")))
        print(f"{name:9} {f'{here} files here' if here else 'not here':16} {one.evidence:11} {one.licence:34} {one.about}")


if __name__ == "__main__":
    main(sys.argv[1:])
