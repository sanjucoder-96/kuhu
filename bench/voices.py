"""Whose voice was it?  How often one person is taken for two, and how often a real second voice is missed.

    python -m bench.voices tune     the voices the rules were made on: FLEURS, first half
    python -m bench.voices          other voices: FLEURS, second half

One person: real recordings, as they are, and with a strength that comes and goes.  Softer is also made
duller, as it is in a real voice, and whole phrases lower too; the timing stays the same, so the pauses of the
untouched recording are the truth.  Two people: another real voice is added, through a simulated room for every second person, all the
time like a television or as one short remark.  The app's own voice: a voice that ends just before the
recording and is still dying away in the quiet moment.

"Before" is Kuhu v0.3, whose measuring is kept in bench/legacy.
"""
import sys
import time

import numpy as np

from app import acoustics
from bench.common import DATA, LANGS, RATE, active_rms, each, load, save, slice_noise, volunteers, with_room
from bench.legacy import acoustics_v03
from bench.rules import interval

ALONE = ("as recorded", "weak syllables", "voice dies away", "weak syllables, dies away", "some phrases softer", "some phrases softer and lower")
SECOND = (("television", 30), ("television", 20), ("television", 15), ("television", 10), ("a remark in a pause", 20), ("a remark in a pause", 12), ("a remark after the end", 20), ("a remark after the end", 12))
ECHO = (("the app's own voice", 12), ("the app's own voice", 24))
#: by how much a softer voice is lower, for every decibel (the middle of what studies find)
LOWER_ST = 0.4
#: beyond these a number would mislead someone (the lines of bench/noise.py)
WRONG = {"loudness_db": 1.5, "pause_share": 0.05, "pitch_sd_st": 0.6}


# ------------------------------------------------------------------ one person whose strength changes
def soften(x: np.ndarray, change_db: np.ndarray, dull: float = 0.03) -> np.ndarray:
    """Change the strength over time, one value for every 10 ms.  A voice that is softer is also duller."""
    size, hop = 512, 160
    window = np.sqrt(np.hanning(size + 1)[:-1])
    padded = np.pad(x, size)
    starts = np.arange(0, len(padded) - size, hop)
    pieces = np.lib.stride_tricks.sliding_window_view(padded, size)[starts] * window
    change = change_db[np.clip((starts - size // 2) // hop, 0, len(change_db) - 1)][:, None]
    hz = np.fft.rfftfreq(size, 1 / RATE)
    pieces = np.fft.irfft(np.fft.rfft(pieces) * 10 ** (change / 20) * (1 + (hz / 500) ** 2) ** (dull * np.minimum(change, 0) / 2), size) * window
    out, weight = np.zeros(len(padded)), np.full(len(padded), 1e-9)
    for piece, at in zip(pieces, starts, strict=True):
        out[at : at + size] += piece
        weight[at : at + size] += window**2
    return (out / weight)[size : size + len(x)]


def weak_syllables(x: np.ndarray, seed: int, deep=(12, 30)) -> np.ndarray:
    """One to four syllables in a row are 12 to 30 dB weaker, now and then, and most phrases fade at their end."""
    rng = np.random.default_rng(seed)
    db = acoustics._power_db(x)
    top = np.percentile(db, 97)
    smooth = np.convolve(db, np.hanning(9) / np.hanning(9).sum(), "same")
    cuts = [0]
    for i in range(5, len(db) - 5):  # the valleys between syllables
        if smooth[i] == smooth[i - 5 : i + 6].min() and smooth[i] < top - 6 and i - cuts[-1] >= 10:
            cuts.append(i)
    cuts.append(len(db))
    change = np.zeros(len(db))
    i = 0
    while i < len(cuts) - 1:
        many = int(rng.integers(1, 5))
        if rng.random() < 0.1:
            change[cuts[i] : cuts[min(len(cuts) - 1, i + many)]] = -rng.uniform(*deep)
            i += many
        else:
            i += 1
    for end, _ in acoustics._runs(acoustics._tidy(db < top - 25, 1, 20)):
        if end > 60 and rng.random() < 0.6:
            start = max(0, end - int(rng.integers(25, 90)))
            change[start:end] = np.minimum(change[start:end], np.linspace(0, -rng.uniform(*deep), end - start))
    return soften(x, np.convolve(np.pad(change, 2, mode="edge"), np.ones(5) / 5, "valid"))


def softer_phrases(x: np.ndarray, seed: int, lower: float = 0.0, deep=(8, 22)) -> np.ndarray:
    """One phrase in three is 8 to 22 dB weaker, and ``lower`` semitones lower for every decibel."""
    rng = np.random.default_rng(1000 + seed)
    db = acoustics._power_db(x)
    phrases = acoustics._runs(acoustics._tidy(db > np.percentile(db, 97) - 25, 20, 20))
    if len(phrases) < 2:  # no pause at all: every 1.2 s
        phrases = [(i, i + 120) for i in range(0, len(db) - 60, 120)]
    some = [(max(0, phrases[k][0] - 5), min(len(db), phrases[k][1] + 5), -rng.uniform(*deep)) for k in rng.permutation(len(phrases))[: max(1, len(phrases) // 3)]]
    change = np.zeros(len(db))
    for a, b, by in some:
        change[a:b] = by
    if lower:  # Praat moves the pitch and leaves the vowels and the timing alone
        import parselmouth
        from parselmouth.praat import call

        whole = call(parselmouth.Sound(x, RATE), "To Manipulation", 0.01, 60, 450)
        tier = call(whole, "Extract pitch tier")
        for a, b, by in some:
            call(tier, "Multiply frequencies", a / 100, b / 100, 2 ** (lower * by / 12))
        call([tier, whole], "Replace pitch tier")
        made = call(whole, "Get resynthesis (overlap-add)").values[0][: len(x)]
        mix = np.convolve(np.pad(np.repeat(change < 0, 160), 80, mode="edge"), np.ones(161) / 161, "valid")[: len(x)]
        mix = np.pad(mix, (0, len(x) - len(mix)))
        x = x * (1 - mix) + np.pad(made, (0, len(x) - len(made))) * mix
    return soften(x, np.convolve(np.pad(change, 4, mode="edge"), np.ones(9) / 9, "valid"))


def dies_away(x: np.ndarray, seed: int) -> np.ndarray:
    """The last vowel goes on for 0.5 to 1.4 s while it sinks by 15 to 40 dB, with the wavering pitch of a real one."""
    rng = np.random.default_rng(seed)
    pitch, _ = acoustics.pitch_track(x)
    db = acoustics._power_db(x)[: len(pitch)]
    pitch = pitch[: len(db)]
    vowels = [r for r in acoustics._runs(np.isfinite(pitch) & (db > np.percentile(db, 97) - 12)) if r[1] - r[0] >= 6]
    if not vowels:
        return x
    a, b = vowels[-1]
    usual, length, sink = float(np.median(pitch[a:b])), int(rng.uniform(0.5, 1.4) * RATE), rng.uniform(15, 40)
    middle = x[max(0, (a + b) * 80 - 400) : (a + b) * 80 + 400]
    spectrum, hz = np.abs(np.fft.rfft(middle * np.hanning(len(middle)), 4096)), np.fft.rfftfreq(4096, 1 / RATE)
    t = np.arange(length) / length
    wander = -rng.uniform(0, 4) * t + 0.3 * np.sin(2 * np.pi * 5 * t * length / RATE) + 0.3 * np.cumsum(rng.normal(0, 0.004, length))
    phase = 2 * np.pi * np.cumsum(usual * 2 ** (wander / 12)) / RATE
    tail = sum(np.interp(k * usual, hz, spectrum) * (1 + (k * usual / 500) ** 2) ** (-0.015 * sink * t) * np.sin(k * phase + rng.uniform(0, 6.28)) for k in range(1, int(5000 / usual)))
    tail *= np.sqrt(np.mean(x[a * 160 : b * 160] ** 2) / np.mean(tail[:1600] ** 2)) * 10 ** (-(3 + sink * t) / 20)
    tail *= np.minimum(1, np.minimum(np.arange(length) / 160, (length - np.arange(length)) / 800))
    out = np.r_[x[: b * 160 - 80], np.zeros(length + 1600)]
    out[b * 160 - 80 :][:length] += tail
    return out


# ------------------------------------------------------------------ somebody else, and the app itself
_rooms: dict[int, np.ndarray] = {}


def across_a_room(x: np.ndarray, seed: int) -> np.ndarray:
    """The same sound from the other side of one of six ordinary rooms."""
    import pyroomacoustics

    n = seed % 6
    if n not in _rooms:
        rng = np.random.default_rng(100 + n)
        size = [rng.uniform(3, 5.5), rng.uniform(3, 5), rng.uniform(2.5, 3)]
        soak, order = pyroomacoustics.inverse_sabine(rng.uniform(0.3, 0.6), size)
        room = pyroomacoustics.ShoeBox(size, fs=RATE, materials=pyroomacoustics.Material(soak), max_order=min(order, 17), air_absorption=True)
        room.add_source([0.5, 0.6, 1.1])
        room.add_microphone([size[0] - 0.7, size[1] - 0.8, 0.8])
        room.compute_rir()
        _rooms[n] = np.asarray(room.rir[0][0])[: int(0.6 * RATE)]
    length = 1 << int(np.ceil(np.log2(len(x) + len(_rooms[n]))))
    return np.fft.irfft(np.fft.rfft(x, length) * np.fft.rfft(_rooms[n], length), length)[: len(x)]


def longest_pause(x: np.ndarray) -> tuple[int, int]:
    db = acoustics._power_db(x)
    quiet = db < np.percentile(db, 97) - 20
    quiet[:75], quiet[-155:] = False, False
    return max(acoustics._runs(quiet), key=lambda r: r[1] - r[0], default=(75, 75))


def with_second(x: np.ndarray, kind: str, below: float, voice: np.ndarray, seed: int) -> np.ndarray:
    """``x`` and another voice ``below`` dB weaker."""
    loud = active_rms(x) * 10 ** (-below / 20)
    if kind == "television":
        other = slice_noise(voice, len(x), seed)
        other = across_a_room(other, seed) if seed % 2 else other
        return x + other * loud / (active_rms(other) + 1e-9)
    length = int(np.random.default_rng(seed).uniform(0.5, 1.4) * RATE)
    db = acoustics._power_db(voice)
    begins = int(np.flatnonzero(db > np.percentile(db, 97) - 10)[0]) * 160
    other = voice[begins : begins + length] * np.minimum(1, np.minimum(np.arange(length), length - np.arange(length)) / 320)[: len(voice[begins : begins + length])]
    other = (across_a_room(np.r_[other, np.zeros(RATE // 4)], seed) if seed % 2 else other)
    other = other * loud / (active_rms(other) + 1e-9)
    out = x.copy()
    if kind == "a remark in a pause":  # the pause is made long enough for it
        a, b = longest_pause(x)
        cut = (a + b) * 80
        room = np.random.default_rng(seed).normal(0, 10 ** (np.clip(np.percentile(acoustics._power_db(x), 3), -85, -50) / 20), len(other) + RATE // 3)
        out = np.r_[x[:cut], room, x[cut:]]
        out[cut + RATE // 6 :][: len(other)] += other
    else:
        at = len(x) - int(1.5 * RATE) + RATE // 5
        out[at:][: len(other)] += other[: len(out) - at]
    return out


def after_playback(x: np.ndarray, below: float, voice: np.ndarray, seed: int) -> tuple[np.ndarray, float]:
    """The app's voice ended 0.1 to 0.4 s before the recording; wireless earphones and the room keep it alive."""
    rng = np.random.default_rng(seed)
    since, late = rng.uniform(0.1, 0.4), rng.uniform(0.15, 0.55)
    db = acoustics._power_db(voice)
    ends = (int(np.flatnonzero(db > np.percentile(db, 97) - 8)[-1]) + 1) * 160
    spoken = np.r_[voice[max(0, ends - 2 * RATE) : ends], np.zeros(2 * RATE)]
    ringing = across_a_room(spoken, seed)
    start = min(2 * RATE, ends) + int((since - late) * RATE)
    left = ringing[max(0, start) :][: int(1.2 * RATE)]
    out = x.copy()
    out[: len(left)] += left * active_rms(x) * 10 ** (-below / 20) / (active_rms(ringing) + 1e-9)
    return out, since


# ------------------------------------------------------------------ the comparison
def unheard(most: int) -> list:
    """Voices of the second half, without the first 20 of each language: bench/noise.py uses those as a television when limits are chosen."""
    people = volunteers("test", 1000)
    return sum(([v for v in people if v[0] == lang][20:][:most] for lang in LANGS), [])


def look(x: np.ndarray, truth: dict, since: float | None = None) -> dict:
    out = {}
    for name, result in (("before", acoustics_v03.measure(x, task="speech", processing="off")), ("after", acoustics.measure(x, task="speech", processing="off", since_playback=since))):
        out[name] = {"claimed": "other_voice" in result.problems, "doubted": "unclear_voice" in result.problems, "nothing_heard": "no_speech" in result.problems,
                     "error": {m: None if result.values[m] is None or truth[m] is None else abs(result.values[m] - truth[m]) for m in WRONG},
                     "missing": {m: result.values[m] is None and truth[m] is not None for m in WRONG}}
    return out


def one(job) -> list[dict]:
    """Everything for one person.  The truth is what v0.3 measured in the untouched recording."""
    index, lang, path, others = job
    x = load(path)[: 11 * RATE]
    clean = with_room(x, index)
    truth = acoustics_v03.measure(clean, task="speech", processing="off").values
    voice = load(others[index % len(others)])
    rows = []
    for kind in ALONE:
        y = weak_syllables(x, index) if "weak" in kind else softer_phrases(x, index, LOWER_ST if "lower" in kind else 0) if "phrases" in kind else x
        y = dies_away(y, index) if "dies" in kind else y
        # what was changed on purpose has no known value: loudness, with a longer last vowel also the pauses, with lower phrases the pitch
        known = truth | ({"loudness_db": None} if kind != ALONE[0] else {}) | ({"pause_share": None} if "dies" in kind else {}) | ({"pitch_sd_st": None} if "lower" in kind else {})
        rows.append({"kind": kind, "below": None, "lang": lang} | look(with_room(y, index), known))
    for kind, below in SECOND:
        y = with_second(clean, kind, below, voice, index)
        known = truth
        if kind == "a remark in a pause":  # the pause has grown: measure the same sound without the remark
            known = acoustics_v03.measure(with_second(clean, kind, 200, voice, index), task="speech", processing="off").values
        rows.append({"kind": kind, "below": below, "lang": lang} | look(y, known))
    for kind, below in ECHO:
        y, since = after_playback(clean, below, voice, index)
        rows.append({"kind": kind, "below": below, "lang": lang} | look(y, truth, since))
    return rows


def table(rows: list[dict]) -> list[dict]:
    out = []
    for kind, below in dict.fromkeys((r["kind"], r["below"]) for r in rows):
        some = [r for r in rows if (r["kind"], r["below"]) == (kind, below)]
        line = {"kind": kind, "below_the_voice_db": below, "n": len(some)}
        for version in ("before", "after"):
            of = [r[version] for r in some]
            line[version] = {"another_voice_claimed": sum(r["claimed"] for r in of), "claimed_interval_95": interval(sum(r["claimed"] for r in of), len(of)), "called_unclear": sum(r["doubted"] for r in of)}
            for m, limit in WRONG.items():
                asked = [r for r in of if r["missing"][m] or r["error"][m] is not None]
                if asked:
                    wrong, refused = sum(r["error"][m] is not None and r["error"][m] > limit for r in asked), sum(r["missing"][m] for r in asked)
                    line[version][m] = {"n": len(asked), "refused": round(refused / len(asked), 3), "wrong_unwarned": round(wrong / len(asked), 3), "right": round(1 - (wrong + refused) / len(asked), 3)}
        out.append(line)
    return out


def together(rows: list[dict]) -> dict:
    """The kinds of one sort in one number: what is lost to the question whose voice it was, and what is wrong without a warning."""
    sorts = {"one person, strength changed": lambda r: r["kind"] in ALONE[1:], "a second person": lambda r: (r["kind"], r["below"]) in SECOND, "the app's own voice": lambda r: (r["kind"], r["below"]) in ECHO}
    out = {}
    for sort, belongs in sorts.items():
        some = [r for r in rows if belongs(r)]
        out[sort] = {"n": len(some)}
        for version in ("before", "after"):
            of = [r[version] for r in some]
            out[sort][version] = {"lost_a_number": round(sum(r["claimed"] or r["doubted"] for r in of) / len(of), 4)}
            for m, limit in WRONG.items():
                asked = [r for r in of if r["missing"][m] or r["error"][m] is not None]
                if asked:  # nobody knows how loud a voice is whose strength was changed
                    out[sort][version][m] = {"n": len(asked), "refused": round(sum(r["missing"][m] for r in asked) / len(asked), 4),
                                             "wrong_unwarned": round(sum(r["error"][m] is not None and r["error"][m] > limit for r in asked) / len(asked), 4)}
    return out


def show(lines: list[dict]) -> None:
    print(f"{'':27}{'':>4} {'another voice claimed':>22} {'unclear':>9}   refused / wrong without a warning, before -> after")
    for r in lines:
        a, b = r["before"], r["after"]
        numbers = "  ".join(f"{m.split('_')[0]:8}{a[m]['refused']:4.0%}/{a[m]['wrong_unwarned']:4.0%} -> {b[m]['refused']:4.0%}/{b[m]['wrong_unwarned']:4.0%}" for m in WRONG if m in a)
        print(f"{r['kind']:27}{r['below_the_voice_db'] or '':>4} {a['another_voice_claimed'] / r['n']:9.1%} -> {b['another_voice_claimed'] / r['n']:6.1%} {b['called_unclear'] / r['n']:9.1%}   {numbers}")


def main(part: str = "test", most: str = "60") -> None:
    started = time.time()
    people = volunteers(part, int(most)) if part == "tune" else unheard(int(most))
    paths = [p for _, p in people]
    others = [paths[i] for i in np.random.default_rng(1).permutation(len(paths))]
    rows = sum(each(one, [(i, lang, path, others) for i, (lang, path) in enumerate(people)]), [])
    lines, overall = table(rows), together(rows)
    show(lines)
    for sort, found in overall.items():
        print(f"{sort} ({found['n']}):", {v: found[v] for v in ("before", "after")})
    if part == "test" and any((DATA / "fleurs").iterdir()):
        save("voices", "volunteers", f"{len(people)} volunteers reading in Hindi, Telugu and English: alone, with a strength that comes and goes, with a second real voice, and just after the app's own voice.",
             lines, started=started, overall=overall, wrong_when=WRONG, sets=("fleurs",),
             limits=["Healthy volunteers. The weak syllables, the fading vowels, the room and the mixing were made by computer.", "The second voice does not answer the first one, as a person in the room would."])


if __name__ == "__main__":
    main(*sys.argv[1:])
