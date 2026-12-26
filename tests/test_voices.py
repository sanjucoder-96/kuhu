"""One person whose strength comes and goes is one person; two people are two; and the app knows its own voice.

The people here are made by computer: syllables with a pitch that moves and a mouth of a certain size.  Real voices
are in bench/voices.py and bench/alone.py; these tests keep what was learnt there from being lost.
"""

import numpy as np
import pytest

from app import acoustics, voices
from bench.legacy import acoustics_v03

from .conftest import RATE, quiet, room

VOWELS = ((730, 1090, 2440), (270, 2290, 3010), (300, 870, 2240), (530, 1840, 2480), (570, 840, 2410))
#: a man, and a woman with a shorter throat
HIM, HER = {"pitch": 120, "mouth": 1.0}, {"pitch": 205, "mouth": 1.18}


def syllable(vowel, seconds, pitch, glide=-1.0, mouth=1.0):
    """The mouth moves from one vowel to the next.  Always of the same strength.  ``glide`` in semitones from start to end."""
    t = np.linspace(0, 1, int(seconds * RATE))
    hz = pitch * 2 ** (glide * t / 12)
    phase, x = 2 * np.pi * np.cumsum(hz) / RATE, np.zeros(len(t))
    formants = [(1 - t) * a + t * b for a, b in zip(VOWELS[vowel % 5], VOWELS[(vowel + 1) % 5], strict=True)]
    for k in range(1, int(5000 / hz.max())):
        shape = sum(w / (1 + ((k * hz - f * mouth) / b) ** 2) for f, b, w in zip(formants, (110, 150, 220), (1, 0.6, 0.3), strict=True))
        x += k**-1.1 * (shape + 0.02) * np.sin(k * phase)
    edge = np.minimum(1, np.minimum(np.arange(len(t)), len(t) - np.arange(len(t))) / 400)
    return x / np.sqrt(np.mean(x**2)) * edge


def says(changes, pitch=120, mouth=1.0, level=0.05, first=0, lower=0.0):
    """A phrase: one syllable for each entry of ``changes``, which says by how many decibels it is stronger or weaker.

    ``lower``: semitones by which the voice sinks with every decibel."""
    parts = []
    for i, change in enumerate(changes):
        seconds = (0.2, 0.16, 0.26, 0.18)[(i + first) % 4]
        own = pitch * 2 ** (((1.2, -0.8, 0.4, -1.4)[(i + first) % 4] - 0.25 * i + lower * change) / 12)
        parts += [level * 10 ** (change / 20) * syllable(i + first, seconds, own, mouth=mouth), quiet(0.05)]
    return np.concatenate(parts[:-1])


def recording(*parts, noise=0.0002):
    return room(np.concatenate([quiet(0.7), *parts, quiet(1.2)]), noise)


def measure(x, **more):
    return acoustics.measure(x, task="speech", processing="off", **more)


STEADY = (0, -1, 1, 0, -2, 0, 1, -1)
TRUTH = measure(recording(says(STEADY), quiet(0.7), says(STEADY, first=3)))


def alone(result, truth=TRUTH):
    """Nobody else was heard, and no number is missing or wrong because of it."""
    assert not {"other_voice", "unclear_voice"} & {*result.problems, *result.noticed}, result.problems
    for name, line in (("pause_share", 0.05), ("longest_pause_s", 0.15), ("pauses", 0)):
        assert result.values[name] == pytest.approx(truth.values[name], abs=line), name


# ------------------------------------------------------------------ one person, changing strength
def test_the_reported_false_alarm():
    """One simulated speaker with quieter syllables, almost 50 dB above the room.  v0.3 heard another voice in it."""
    x = recording(says((0, 1, -1, 0, -20, -21, -19, 0, 1, 0)), quiet(0.7), says(STEADY, first=2), noise=0.00016)
    before, now = acoustics_v03.measure(x, task="speech", processing="off"), measure(x)
    assert "other_voice" in before.problems and before.values["pause_share"] is None
    assert now.speech_to_noise > 45 and now.problems == [] and now.noticed == []
    assert all(v is not None for name, v in now.values.items() if name != "syllable_rate")


@pytest.mark.parametrize("weaker", [10, 14, 18, 22, 26])
@pytest.mark.parametrize("voice", [HIM, HER], ids=["low", "high"])
def test_weak_syllables_are_the_persons_own(weaker, voice):
    truth = measure(recording(says(STEADY, **voice), quiet(0.7), says(STEADY, first=3, **voice)))
    weak = [0, -1, 1, -weaker, -weaker - 1, 0, 1, -1]
    result = measure(recording(says(weak, **voice), quiet(0.7), says(STEADY, first=3, **voice)))
    alone(result, truth)  # and the weak syllables are speech, not a pause
    assert result.values["pitch_sd_st"] == pytest.approx(truth.values["pitch_sd_st"], abs=0.6)


@pytest.mark.parametrize("fall", [15, 25, 35])
def test_a_voice_that_dies_away_is_the_persons_own(fall):
    t = np.linspace(0, 1, int(1.1 * RATE))
    tail = 0.04 * syllable(4, 1.1, 112, glide=-3) * 10 ** (-fall * t / 20)
    result = measure(recording(says(STEADY), quiet(0.7), says(STEADY, first=3), tail))
    assert result.problems == [] and result.noticed == []
    assert result.values["pauses"] == TRUTH.values["pauses"] and result.values["longest_pause_s"] == pytest.approx(TRUTH.values["longest_pause_s"], abs=0.15)


def test_a_phrase_that_fades_from_word_to_word():
    fading = [-22 * i / 7 for i in range(8)]
    alone(measure(recording(says(fading), quiet(0.7), says(STEADY, first=3))))


@pytest.mark.parametrize("softer", [10, 14, 18])
def test_a_softer_phrase_is_also_lower(softer):
    """By up to seven semitones here.  A softer voice sinks, so that speaks for the person and not against them."""
    soft = says([c - softer for c in STEADY], lower=0.4)
    result = measure(recording(says(STEADY), quiet(0.7), soft, quiet(0.5), says(STEADY, first=1)))
    alone(result, measure(recording(says(STEADY), quiet(0.7), says(STEADY), quiet(0.5), says(STEADY, first=1))))


def test_a_hesitant_sound_in_a_pause_is_not_somebody_else():
    mm = 0.05 * 10 ** (-20 / 20) * syllable(2, 0.45, 114)
    result = measure(recording(says(STEADY), quiet(0.4), mm, quiet(0.4), says(STEADY, first=3)))
    assert "other_voice" not in result.problems + result.noticed


@pytest.mark.parametrize("seed", range(24))
def test_chance_makes_no_second_person(seed):
    """Any voice, any strength from word to word, phrases that fade, any pauses: still one mouth."""
    rng = np.random.default_rng(seed)
    voice, parts = {"pitch": rng.uniform(90, 230), "mouth": rng.uniform(0.95, 1.2)}, []
    for _ in range(3):
        many = int(rng.integers(5, 9))
        fades, weak = rng.choice([0, 1]) * np.linspace(0, rng.uniform(5, 20), many), (rng.random(many) < 0.25) * rng.uniform(12, 24)
        weak[0] = 0
        parts += [says(rng.normal(0, 1.5, many) - np.maximum(fades, weak), first=int(rng.integers(20)), **voice), quiet(rng.uniform(0.3, 0.9))]
    assert "other_voice" not in measure(recording(*parts)).noticed


# ------------------------------------------------------------------ somebody else is really there
def television(length, below, voice=HER, at=0.0):
    """Another person who never stops, from before the recording begins until after it ends."""
    talk = np.concatenate([np.r_[says(STEADY, first=k, **voice), quiet(0.25)] for k in range(1 + int(length / RATE / 1.5))])
    return 10 ** (-below / 20) * np.r_[np.zeros(int(at * RATE)), talk][:length]


@pytest.mark.parametrize("below", [10, 15, 20])
@pytest.mark.parametrize("person,other", [(HIM, HER), (HER, HIM)], ids=["her television", "his television"])
def test_a_television_is_noticed(person, other, below):
    """His voice at a distance might be her own soft one, so that stays in doubt.  It costs the same numbers."""
    clean = recording(says(STEADY, **person), quiet(0.9), says(STEADY, first=3, **person))
    truth, result = measure(clean), measure(clean + television(len(clean), below, other))
    assert ("other_voice" if other is HER else "unclear_voice") in result.noticed and result.problems
    assert result.values["pause_share"] is None or result.values["pause_share"] == pytest.approx(truth.values["pause_share"], abs=0.05)


@pytest.mark.parametrize("below", [8, 12, 18])
@pytest.mark.parametrize("where", ["in a pause", "after the end"])
def test_a_remark_is_never_counted_as_the_persons_speech(where, below):
    remark = 10 ** (-below / 20) * says((0, 1, -1, 0), **HER)
    gap = [quiet(0.5), remark, quiet(0.5)]
    parts = [says(STEADY), *gap, says(STEADY, first=3)] if where == "in a pause" else [says(STEADY), quiet(1.0), says(STEADY, first=3), quiet(0.6), remark]
    silent = [np.zeros(len(p)) if p is remark else p for p in parts]
    result, truth = measure(recording(*parts)), measure(recording(*silent))
    assert {"other_voice", "unclear_voice"} & set(result.problems)
    for name, line in (("pause_share", 0.05), ("longest_pause_s", 0.2)):
        assert result.values[name] is None or result.values[name] == pytest.approx(truth.values[name], abs=line)


def test_two_signs_or_one_that_is_strong_enough_name_somebody_else():
    """One sign alone leaves it open whose voice it was.  Who is suspected of what is in the words, too."""
    soft, higher, far_higher = (says([c - 14 for c in STEADY], pitch=120 * 2 ** (up / 12)) for up in (-3, 3.5, 8))
    heard = {name: measure(recording(says(STEADY), quiet(0.9), voice, quiet(0.7), says(STEADY, first=1))).trace["voices"] for name, voice in (("soft", soft), ("higher", higher), ("far", far_higher))}
    assert [heard[name].verdict for name in ("soft", "higher", "far")] == ["own_quiet", "unclear_voice", "other_voice"]
    clean = recording(says(STEADY), quiet(0.9), says(STEADY, first=3))
    early = {up: measure(clean + television(len(clean), 16, {"pitch": 120 * 2 ** (up / 12), "mouth": 1.0})).trace["voices"].verdict for up in (-3, 4)}
    assert early == {-3: "unclear_voice", 4: "other_voice"}


def test_somebody_else_does_not_excuse_the_person():
    """Weak syllables are found also while a television runs, and the number of pauses is not made up from either."""
    clean = recording(says((0, 1, -18, -19, 0, 1)), quiet(0.9), says(STEADY, first=3))
    result = measure(clean + television(len(clean), 14))
    assert "other_voice" in result.problems and result.values["pauses"] is None


# ------------------------------------------------------------------ sounds that are nobody
def noises(kind, length):
    rng, t = np.random.default_rng(4), np.arange(length) / RATE
    hiss = rng.normal(0, 1, length)
    if kind == "fan":  # a hum with overtones, and air
        return 0.0016 * sum(np.sin(2 * np.pi * 97 * k * t) / k for k in range(1, 9)) + 0.0008 * np.convolve(hiss, np.ones(8) / 8, "same")
    if kind == "mains":
        return 0.0015 * sum(np.sin(2 * np.pi * 50 * k * t) / k for k in range(1, 7))
    if kind == "typing":
        out = np.zeros(length)
        for at in rng.integers(0, length - 800, 40):
            out[at : at + 800] += 0.01 * hiss[at : at + 800] * np.exp(-np.arange(800) / 120)
        return out
    if kind == "rain":
        return 0.0012 * hiss
    return 0.004 * np.convolve(hiss, np.ones(20) / 20, "same") * (0.5 + 0.5 * np.sin(2 * np.pi * 0.4 * t)) ** 2  # cars passing


@pytest.mark.parametrize("kind", ["fan", "mains", "typing", "rain", "traffic"])
def test_noise_is_not_a_person(kind):
    clean = recording(says(STEADY), quiet(0.7), says(STEADY, first=3))
    result = measure(clean + noises(kind, len(clean)))
    assert not {"other_voice", "unclear_voice"} & {*result.problems, *result.noticed}
    for name, line in (("loudness_db", 1.0), ("pause_share", 0.05), ("pitch_sd_st", 0.6)):  # right, or not given
        assert result.values[name] is None or result.values[name] == pytest.approx(TRUTH.values[name], abs=line)


# ------------------------------------------------------------------ the app's own voice
def ringing(seconds, below=8):
    """What the room still holds of the app's last word: it sinks by 60 dB in half a second."""
    t = np.arange(int(1.1 * RATE)) / RATE
    x = 0.05 * 10 ** (-below / 20) * np.resize(syllable(1, 0.4, 220, mouth=1.2), len(t)) * 10 ** (-np.maximum(0, t - seconds) * 120 / 20)
    return x


@pytest.mark.parametrize("seconds", [0.0, 0.15, 0.3])
def test_the_apps_own_voice_costs_nothing_when_it_is_known(seconds):
    clean = recording(quiet(0.3), says(STEADY), quiet(0.7), says(STEADY, first=3))
    x, truth = clean.copy(), measure(clean)
    left = ringing(seconds)
    x[: len(left)] += left
    result = measure(x, since_playback=0.1)
    kinds = {s.kind for s in result.trace["voices"].stretches}
    assert kinds <= {"own_playback", "own_quiet"} and not {"other_voice", "unclear_voice"} & set(result.problems)
    for name, line in (("loudness_db", 0.5), ("pause_share", 0.05), ("pitch_sd_st", 0.3)):
        assert result.values[name] == pytest.approx(truth.values[name], abs=line)


def test_only_a_sound_that_dies_away_is_the_apps_own():
    """The recorder's word that the app has just spoken does not excuse a television."""
    clean = recording(quiet(0.3), says(STEADY), quiet(0.7), says(STEADY, first=3))
    result = measure(clean + television(len(clean), 14), since_playback=0.1)
    assert "other_voice" in result.problems and result.values["pause_share"] is None
    level = np.full(70, -30.0)
    assert voices.ringing(level, 70, 0.1) == 0 and voices.ringing(np.r_[np.linspace(-20, -60, 30), np.full(60, -60.0)], 90, 0.1) > 20
    assert voices.ringing(np.r_[np.linspace(-20, -60, 30), np.full(60, -60.0)], 90, None) == 0
