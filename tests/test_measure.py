import re

import numpy as np
import pytest

from app import words
from app.acoustics import BadRecording, measure, read_wav
from app.frames import pitch_track, quick_length
from bench.legacy import acoustics_v03
from tests.conftest import RATE, quiet, room, spoken, tone, wav


def speech(x, processing="off", **k):
    return measure(x, task="speech", processing=processing, **k)


@pytest.mark.parametrize("drop", [3, 6, 12])
@pytest.mark.parametrize("noise", [0.0001, 0.004])
def test_known_loudness_change_is_recovered(drop, noise):
    a = measure(room(np.r_[quiet(0.7), tone(3), quiet(1)], noise), task="hold", processing="off").values["loudness_db"]
    b = measure(room(np.r_[quiet(0.7), tone(3, 0.1 * 10 ** (-drop / 20)), quiet(1)], noise), task="hold", processing="off").values["loudness_db"]
    if b is None:
        pytest.skip("refused as too noisy, which is allowed")
    assert a - b == pytest.approx(drop, abs=0.5)


def test_silence_around_the_speech_does_not_change_loudness():
    short, long = spoken(), room(np.r_[quiet(3), spoken(noise=0), quiet(4)])
    assert speech(short).values["loudness_db"] == pytest.approx(speech(long).values["loudness_db"], abs=0.2)


@pytest.mark.parametrize("processing,reason", [("on", "processed"), ("unknown", "processing_unknown")])
def test_loudness_is_refused_unless_processing_is_known_to_be_off(processing, reason):
    result = speech(spoken(), processing)
    assert result.values["loudness_db"] is None and reason in result.problems
    assert result.values["pitch_hz"] is not None


def test_a_few_cut_peaks_do_not_cost_the_number():
    """Loudness is read below the loudest moments, so a tiny overload is no reason to refuse (bench/overload.py)."""
    whole, nearly, over = (speech(spoken(), clipped=share) for share in (0, 0.002, 0.004))
    assert nearly.values["loudness_db"] == whole.values["loudness_db"] and "clipped" not in nearly.problems
    assert whole.values["balance_db"] is not None and nearly.values["balance_db"] is None  # the balance suffers sooner
    assert over.values["loudness_db"] is None and "clipped" in over.problems


def test_clipped_noisy_and_silent_recordings_are_refused():
    clipped = speech(np.clip(spoken(level=2.0), -1, 1))
    assert clipped.values["loudness_db"] is None and "clipped" in clipped.problems
    loud_room = speech(spoken(noise=0.05))
    assert all(v is None for v in loud_room.values.values()) and "very_noisy" in loud_room.problems
    for nothing in (quiet(3), room(quiet(3))):
        assert speech(nothing).values["loudness_db"] is None and "no_speech" in speech(nothing).problems


def test_some_noise_refuses_pauses_but_keeps_pitch():
    result = speech(spoken(noise=0.012))
    assert result.values["pause_share"] is None and result.values["pitch_hz"] and "noisy" in result.problems


@pytest.mark.parametrize("pitch", [90, 140, 210, 300])
def test_pitch(pitch):
    assert speech(spoken(pitch=pitch)).values["pitch_hz"] == pytest.approx(pitch, rel=0.02)


@pytest.mark.parametrize("x", [spoken(), spoken(noise=0.02), spoken(0.02) + 0.3 * np.roll(spoken(), 700), room(quiet(2), 0.05), quiet(1), tone(0.05)])
def test_pitch_is_the_same_as_in_v03_to_the_last_digit(x):
    """The way through the candidates was written anew, for speed only."""
    for new, old in zip(pitch_track(x), acoustics_v03.pitch_track(x), strict=True):
        np.testing.assert_array_equal(new, old)


def test_a_quick_length_is_long_enough_and_has_only_small_factors():
    for count in (*range(1, 3000), 96_037, 163_211, 403_201, 960_001):
        size = left = quick_length(count)
        for factor in (2, 3, 5):
            while left % factor == 0:
                left //= factor
        assert left == 1 and count <= size <= 1.25 * count


def test_pauses_rate_and_hold():
    v = speech(spoken(), syllables=13).values
    assert v["pauses"] == 1 and v["pause_share"] == pytest.approx(0.5 / 3.1, abs=0.02)
    assert v["syllable_rate"] == pytest.approx(5, abs=0.2)
    held = measure(room(np.r_[quiet(0.7), tone(6), quiet(1)]), task="hold", processing="off")
    assert held.values["hold_s"] == pytest.approx(6, abs=0.1)


@pytest.mark.parametrize("rate", [3, 5, 7])
def test_syllable_train(rate):
    one = np.r_[quiet(0.35 / rate), tone(0.65 / rate)]
    v = measure(room(np.r_[quiet(0.7), np.tile(one, 20), quiet(1)]), task="train", processing="off").values
    assert v["ddk_rate"] == pytest.approx(rate, rel=0.03) and v["ddk_irregularity"] < 0.06


def test_bad_uploads():
    for data in (b"", b"not audio", wav(quiet(0.1)), wav(quiet(3))[:30]):
        with pytest.raises(BadRecording):
            read_wav(data, max_seconds=60)
    with pytest.raises(BadRecording):
        read_wav(wav(quiet(3)), max_seconds=2)
    assert len(read_wav(wav(quiet(1)), max_seconds=2)) == RATE


@pytest.mark.parametrize("task", ["hold", "train", "speech"])
@pytest.mark.parametrize("sound", [lambda s: tone(s, 0.1), lambda s: tone(s, 0.01, 210), lambda s: 0.05 * np.random.default_rng(1).normal(0, 1, int(s * RATE))], ids=["voice", "soft voice", "breath"])
def test_a_tap_on_done_at_once_is_too_short_and_no_accident(task, sound):
    for hundredths in range(30, 61, 2):
        result = measure(room(sound(hundredths / 100)), task=task, processing="off")
        assert result.problems and all(v is None for v in result.values.values()), hundredths
        assert hundredths > 40 or {"too_short", "no_speech"} & set(result.problems), hundredths


def test_an_iphone_is_scored_only_while_its_room_level_holds_still():
    """Safari cannot say whether gain control is on, so the room is used as the witness."""
    steady = spoken()
    assert speech(steady, "unverified").values["loudness_db"] == speech(steady).values["loudness_db"]
    # gain control: the room creeps up after the person stops
    pumped = np.r_[quiet(0.7), tone(3), quiet(1.2)] + np.random.default_rng(0).normal(0, 0.0004, int(4.9 * RATE)) * np.r_[np.ones(int(3.7 * RATE)), np.full(int(1.2 * RATE), 2.0)]
    result = speech(pumped, "unverified")
    assert result.values["loudness_db"] is None and "room_changed" in result.problems


@pytest.mark.parametrize(("level", "pitch_given"), [(0.012, True), (0.02, False), (0.03, False)])
def test_another_voice_before_and_after_is_noticed(level, pitch_given):
    tv = np.r_[tone(0.7, level, 210), quiet(3.1), tone(1.0, level, 210)]
    result = speech(spoken() + tv)
    assert "other_voice" in result.problems and result.values["pause_share"] is None
    # 18 dB below the voice, and never in its pauses, it cannot have touched the pitch
    assert result.values["pitch_sd_st"] == (pytest.approx(speech(spoken()).values["pitch_sd_st"], abs=0.05) if pitch_given else None)


def test_a_bang_in_a_pause_does_not_hide_the_pause():
    x = spoken(pause=1.2)
    at = int(2.6 * RATE)
    x[at : at + 800] += np.random.default_rng(1).normal(0, 0.3, 800) * np.hanning(800)
    result = speech(x)
    assert "sudden_noise" in result.problems and result.values["pause_share"] is None


@pytest.mark.parametrize(("below", "given"), [(28, True), (8, False)])
def test_breath_in_a_pause_is_fine_but_a_rustle_is_not(below, given):
    x = spoken(pause=1.6)
    at, size = int(2.6 * RATE), int(0.6 * RATE)
    voice = np.sqrt(np.mean(tone(1.4) ** 2))
    x[at : at + size] += np.random.default_rng(1).normal(0, voice * 10 ** (-below / 20), size)
    result = speech(x)
    assert ("sudden_noise" in result.problems) is not given
    assert result.values["pauses"] == (1 if given else None)
    if given:
        assert result.values["longest_pause_s"] == pytest.approx(1.6, abs=0.1)


def test_what_the_recorder_noticed_counts():
    assert speech(spoken(), clipped=0.02).values["loudness_db"] is None
    cut = speech(spoken(), interrupted=True)
    assert cut.values["pause_share"] is None and "interrupted" in cut.problems


@pytest.mark.parametrize("task", ["hold", "train", "speech"])
@pytest.mark.parametrize("seed", range(4))
def test_strange_sound_never_crashes_and_never_gives_nonsense(task, seed):
    rng = np.random.default_rng(seed)
    n = int(rng.integers(RATE // 3, RATE * 4))
    shapes = [rng.normal(0, 0.3, n), np.ones(n) * 0.5, np.sign(np.sin(np.arange(n) / 7)), np.where(rng.random(n) < 0.001, 1.0, 0.0),
              np.r_[np.zeros(n // 2), rng.normal(0, 0.2, n - n // 2)], np.sin(np.arange(n) * 0.02) * np.linspace(0, 1, n)]
    for x in shapes:
        result = measure(np.clip(x, -1, 1), task=task, processing="off")
        for name, v in result.values.items():
            assert v is None or np.isfinite(v), name
        for name, (low, high) in {"pause_share": (0, 1), "pitch_hz": (60, 430), "loudness_db": (-90, 3), "ddk_rate": (0, 13)}.items():
            v = result.values.get(name)
            assert v is None or low <= v <= high, (name, v)


def test_words_and_syllables():
    assert words.caught("Good morning!", "good MORNING.") == (2, 2)
    assert words.caught("पानी दीजिए।", "पानी दीजिए") == (2, 2)
    assert words.caught("a b c", "") == (0, 3)
    assert [words.syllables(w, "en") for w in ("tea", "kettle", "morning", "make")] == [1, 2, 2, 1]
    assert [words.syllables(w, "hi") for w in ("नमस्ते", "घर", "पानी")] == [3, 1, 2]
    assert words.syllables("నమస్కారం", "te") == 4


def test_languages_have_the_same_shape():
    def shape(x):
        if isinstance(x, dict):
            return {k: shape(v) for k, v in x.items() if k != "reviewed_by"}
        return [shape(v) for v in x] if isinstance(x, list) else type(x).__name__

    en = words.content("en")
    for lang in ("hi", "te"):
        other = words.content(lang)
        assert shape(other) == shape(en)
        for key, text in en["ui"].items():
            if isinstance(text, str):
                names = lambda s: sorted(re.findall(r"\{\w+\}", s))  # noqa: E731
                assert names(text) == names(other["ui"][key]), key
