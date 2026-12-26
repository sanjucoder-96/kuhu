"""Where every recording comes from, what it may prove, and how to get it.

Nothing here is part of the repository: ``python -m bench.fetch NAME`` downloads a set from its
own publisher into ``bench/data/NAME``.  ``evidence`` is what a result on that set can be
called, and no more: a healthy volunteer is never evidence about Parkinson's.

``restricted`` sets may be used for academic, non-profit work only.  They are never downloaded or
used unless ``--academic`` is given, nothing in ``app/`` may be chosen with them, and their results
go to ``bench/restricted``, which is not published.  docs/DATA.md holds the licence audit.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from app import acoustics
from bench.common import DATA, RATE, load


@dataclass(frozen=True)
class Set:
    name: str
    title: str
    evidence: str  #: volunteers or patients
    licence: str
    source: str
    about: str
    left_out: tuple[str, ...] = ()  #: what the benchmarks do not use, and why
    restricted: bool = False  #: academic, non-profit use only


SETS = {s.name: s for s in (
    Set("fleurs", "FLEURS, development part", "volunteers", "CC BY 4.0", "https://storage.googleapis.com/xtreme_translations/FLEURS102/{lang}.tar.gz",
        "Healthy volunteers reading sentences in Hindi, Telugu and English."),
    Set("noise", "MS-SNSD test noises", "volunteers", "code MIT, noises CC0 and CC BY-SA 3.0", "https://github.com/microsoft/MS-SNSD",
        "Real rooms and machines: air conditioner, vacuum cleaner, neighbours, crowd and more."),
    Set("mdvr", "MDVR-KCL", "patients", "CC BY 4.0", "https://zenodo.org/records/2867216",
        "People with early to advanced Parkinson's and controls in London, reading and talking on a phone (Moto G4), English.",
        ("The first 20 seconds of each call are left out: they are about 15 dB quieter, so the task had not begun.",
         "One limit in Kuhu was adjusted on the speakers with odd numbers. How often it answers, agrees and errs is reported for the even ones.")),
    Set("italian", "Italian Parkinson's Voice and Speech", "patients", "CC BY 4.0", "https://ieee-dataport.org/open-access/italian-parkinsons-voice-and-speech",
        "People with Parkinson's, and younger and older controls, Italian."),
    Set("torgo", "TORGO", "patients", "Free for academic, non-profit use", "https://www.cs.toronto.edu/~complingweb/data/TORGO/torgo.html",
        "Adults with dysarthria from cerebral palsy or ALS, and controls, reading English sentences into a head microphone.",
        ("Single words and recordings under 2.5 seconds are left out.",), restricted=True),
    Set("ucla", "UCLA speaker variability, measurements", "volunteers", "CC BY 4.0", "https://zenodo.org/records/3308312",
        "Published measurements, without sound, of 100 healthy speakers of American English on three days."),
    Set("bengali", "AphasiaBD", "patients", "CC BY 4.0", "https://zenodo.org/records/21863777",
        "People with Broca's or global aphasia after a stroke, Bengali, recorded on smartphones in Bangladesh. Aphasia is a language disorder: this is not dysarthria."),
    Set("avid", "AVID", "volunteers", "CC BY 4.0", "https://zenodo.org/records/10524873",
        "Healthy speakers reading at soft, normal, loud and very loud effort in two sessions, with calibrated levels, English."),
    Set("svd", "Saarbruecken Voice Database", "patients", "CC BY 4.0", "https://zenodo.org/records/16874898",
        "People with dysarthria, bulbar palsy, ALS, Parkinson's, spasmodic dysphonia or an ageing voice, and healthy speakers, saying one German greeting in a sound-treated room.",
        ("Only the greeting (about two seconds) and the row of long vowels are used, one visit for each person.",)),
    Set("emozionalmente", "Emozionalmente", "volunteers", "CC BY 4.0", "https://zenodo.org/records/12616095",
        "Amateur actors saying sentences in seven moods, from sad to angry, recorded at home on their own devices, Italian."),
    Set("svd2", "Saarbruecken Voice Database, other people", "patients", "CC BY 4.0", "https://zenodo.org/records/16874898",
        "People with a weak voice (a paralysed vocal fold, or too little tension in the voice) and healthy speakers, saying one German greeting in a sound-treated room. None of them is in the first group of this database.",
        ("Only the greeting (about two seconds) and the row of long vowels are used, one visit for each person.",)),
    Set("emozionalmente2", "Emozionalmente, other actors", "volunteers", "CC BY 4.0", "https://zenodo.org/records/12616095",
        "The actors its authors set aside for development: sentences in seven moods, recorded at home on their own devices, Italian."),
    Set("subesco", "SUBESCO", "volunteers", "CC BY 4.0", "https://zenodo.org/records/4526477",
        "Twenty professional actors saying ten sentences in seven moods, Bengali."),
    Set("hesd", "HESD", "volunteers", "CC BY 4.0", "https://zenodo.org/records/22674064",
        "Eight older speakers of Central Henan Mandarin saying the same sentences calmly, happily, anxiously, sadly, irritably and asking for help."),
)}


@dataclass(frozen=True)
class Recording:
    set: str
    group: str  #: "volunteer", "parkinson", "dysarthria", "voice disorder", "weak voice", "aphasia" or "control"
    speaker: str
    task: str  #: "reading" or "talk", for the Saarbruecken voices "phrase" or "vowels"
    lang: str
    path: Path


def recordings(name: str, data: Path = DATA) -> Iterator[Recording]:
    """The set as it lies on the disk; nothing when it was not downloaded."""
    folder = data / name
    if name == "fleurs":
        for lang in ("hi_in", "te_in", "en_us"):
            for f in sorted((folder / lang).glob("*.wav")):
                yield Recording(name, "volunteer", f.stem, "reading", lang[:2], f)
    elif name == "mdvr":
        # .../ReadText/PD/ID02_pd_2_0_0.wav and .../SpontaneousDialogue/HC/ID00_hc_0_0_0.wav
        for f in sorted(folder.rglob("*.wav")):
            found = re.match(r"(ID\d+)_?(hc|pd)_", f.name, re.I)
            if found and not f.name.startswith("._"):
                yield Recording(name, "parkinson" if found[2].lower() == "pd" else "control", found[1], "reading" if "ReadText" in f.parts else "talk", "en", f)
    elif name == "italian":
        # ".../28 People with Parkinson's disease/1-5/NAME/B1....wav"; B1 and B2 are the read text
        for f in sorted(folder.rglob("*.wav")):
            if re.match(r"B[12]", f.name):
                ill = any("people with parkinson" in part.lower() for part in f.relative_to(folder).parts)
                yield Recording(name, "parkinson" if ill else "control", f.parent.name, "reading", "it", f)
    elif name == "torgo":
        # F01/Session1/wav_headMic/0001.wav; speakers with C are controls
        for f in sorted(folder.rglob("wav_headMic/*.wav")):
            speaker = f.parts[-4]
            yield Recording(name, "control" if "C" in speaker else "dysarthria", speaker, "reading", "en", f)
    elif name == "bengali":
        # "Patient Data/Patient 12 Audio 3.wav"
        for f in sorted(folder.rglob("*.wav")):
            if found := re.match(r"Patient (\d+) Audio \d+", f.name):
                yield Recording(name, "aphasia", f"P{int(found[1]):02}", "talk", "bn", f)
    elif name == "avid":
        # SENT/sp12_s1_sen4_loud.wav and PARA/sp12_s1_para2_loud.wav
        for f in sorted(folder.glob("*/sp*.wav")):
            yield Recording(name, "volunteer", f.name.split("_")[0], "reading", "en", f)
    elif name in ("svd", "svd2"):
        # dysarthria/S0123_phrase.wav, as bench.fetch names them
        for f in sorted(folder.glob("*/S*_*.wav")):
            yield Recording(name, f.parent.name, f.stem.split("_")[0], f.stem.split("_")[1], "de", f)
    elif name in ("emozionalmente", "emozionalmente2", "subesco", "hesd"):
        # A012/anger_<number>.wav, a folder for each actor, as bench.fetch names them
        for f in sorted(folder.glob("*/*_*.wav")):
            yield Recording(name, "volunteer", f.parent.name, "reading", {"subesco": "bn", "hesd": "zh"}.get(name, "it"), f)


def chosen(arguments: list[str], usual: tuple[str, ...]) -> list[str]:
    """The sets to work on: those named, or the usual ones that are here.  Restricted ones only with --academic."""
    academic = "--academic" in arguments
    names = [a for a in arguments if a != "--academic"] or [n for n in usual if any(recordings(n)) and (academic or not SETS[n].restricted)]
    for name in names:
        if name not in SETS:
            raise SystemExit(f"Unknown: {name}. There are: {', '.join(SETS)}")
        if SETS[name].restricted and not academic:
            raise SystemExit(f"{SETS[name].title} is for academic, non-profit use only. If that is your use, add --academic. Its results are kept out of everything that is published.")
    return names


PIECE_S = 14


@dataclass(frozen=True)
class Piece:
    """About as much speech as one exercise in Kuhu: a cut from a long recording, or short ones in a row."""

    group: str
    speaker: str
    task: str
    lang: str
    source: str  #: pieces with the same source were recorded in one sitting
    parts: tuple[tuple[Path, float, float | None], ...]  #: file, from second, to second

    def load(self) -> np.ndarray:
        """At the original level, with real room sound around it, as Kuhu's recorder keeps.

        Long recordings are cut in their own pauses, not in the middle of a word.  Short ones are
        joined with a soft edge.
        """
        wholes = [load(path, peak=None) for path, _, _ in self.parts]
        sounds = []
        for x, (_, start, stop) in zip(wholes, self.parts, strict=True):
            if stop is not None:
                x = x[_quiet_near(x, start) : _quiet_near(x, stop)]
            if len(x) > 320:
                edge = np.linspace(0, 1, 160)
                x = np.r_[x[:160] * edge, x[160:-160], x[-160:] * edge[::-1]]
            sounds.append(x)
        room = _room_sound(wholes)
        return np.concatenate([_repeat(room, 0.7), *sounds, _repeat(room, 1.5)])


def _quiet_near(x: np.ndarray, at: float, reach: float = 1.2) -> int:
    first = max(0, int((at - reach) * RATE))
    level = np.convolve(x[first : int((at + reach) * RATE)] ** 2, np.ones(1600), "valid")
    return first + int(level.argmin()) + 800 if len(level) else int(at * RATE)


def _room_sound(wholes: list[np.ndarray]) -> np.ndarray:
    """Half a second in which nobody speaks: the middle one of those close to the quietest, and without a voice.

    Up to v0.3 any half second 20 dB below the voice would do.  In a row that holds a soft and a very loud sentence that
    can be the soft one, and then the "quiet moment" before the recording held the person's own voice.
    """
    size = RATE // 2
    windows = [w[i : i + size] for w in wholes for i in range(0, len(w) - size, size // 4)]
    loudest = np.array([10 * np.log10((w[: size // 480 * 480].reshape(-1, 480) ** 2).mean(1).max() + 1e-12) for w in windows])
    voice = np.percentile(loudest, 90) if len(loudest) else 0
    quiet = np.flatnonzero((loudest < voice - 20) & (loudest > -95))
    if len(quiet):
        quiet = quiet[loudest[quiet] < loudest[quiet].min() + 6]
        quiet = quiet[np.argsort(loudest[quiet])]
        for i in sorted(range(len(quiet)), key=lambda i: abs(i - len(quiet) // 2)):
            pitch, clear = acoustics.pitch_track(windows[quiet[i]])
            if (np.isfinite(pitch) & (clear > 0.6)).sum() < 8:
                return windows[quiet[i]]
    # nobody paused for half a second: noise as strong as the quietest moments
    level = 10 ** (float(np.clip(min(np.percentile(acoustics._power_db(w), 3) for w in wholes), -85, -50)) / 20)
    return np.random.default_rng(0).normal(0, level, size)


def _repeat(room: np.ndarray, seconds: float) -> np.ndarray:
    """Forwards and backwards, so that the joins do not click."""
    both = np.r_[room, room[::-1]]
    return np.tile(both, int(np.ceil(seconds * RATE / len(both))))[: int(seconds * RATE)]


def held_out(name: str, speaker: str) -> bool:
    """Was this person's voice kept away from every choice made in ``app/acoustics.py``?"""
    return name != "mdvr" or int(speaker[2:]) % 2 == 0


def pieces(name: str, most: int) -> list[Piece]:
    """At most ``most`` pieces for each person and task, spread over what there is."""
    import soundfile

    found = defaultdict(list)
    row: list = []
    for r in recordings(name):
        try:
            seconds = soundfile.info(r.path).duration
        except soundfile.SoundFileError:
            continue  # TORGO has a few empty files
        if seconds < 2.5:
            continue
        key, source = (r.group, r.speaker, r.task, r.lang), str(r.path.parent if name == "torgo" else r.path)
        if name == "torgo":  # single sentences: put neighbours together until they are as long as an exercise
            if row and row[0][0] != source:
                row = []
            row.append((source, seconds, (r.path, 0.0, None)))
            if sum(part[1] for part in row) >= PIECE_S - 2:
                found[key].append(Piece(*key, source, tuple(part[2] for part in row)))
                row = []
        elif seconds <= PIECE_S + 4:
            found[key].append(Piece(*key, source, ((r.path, 0.0, None),)))
        else:
            # the task has not begun in the first 20 s of the MDVR-KCL calls: they are about 15 dB quieter
            for start in np.arange(20 if name == "mdvr" else 1, seconds - PIECE_S - 0.5, PIECE_S):
                found[key].append(Piece(*key, source, ((r.path, float(start), float(start) + PIECE_S),)))
    return [every[i] for every in found.values() for i in sorted(set(np.linspace(0, len(every) - 1, min(most, len(every))).round().astype(int)))]
