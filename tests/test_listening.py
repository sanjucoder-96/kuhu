"""The copy that is sent to be recognised, and that it can never touch a number."""
import ast
from pathlib import Path

import numpy as np
import pytest

from app import acoustics, listening
from app.frames import power_db
from tests.conftest import RATE, quiet, room, spoken, tone, whisper


def copy_of(x, **more):
    return acoustics.read_wav(listening.prepared(x, **more), max_seconds=60)


def test_the_original_is_only_read():
    x = spoken()
    x.setflags(write=False)
    before = x.copy()
    listening.prepared(x)
    assert np.array_equal(x, before)


def test_the_measuring_does_not_know_this_path():
    """Nothing that a number is made of may import it."""
    app = Path(acoustics.__file__).parent
    known = {}
    for file in app.rglob("*.py"):
        names = set()
        for node in ast.walk(ast.parse(file.read_text())):
            if isinstance(node, ast.ImportFrom):
                names |= {node.module or "", *(a.name for a in node.names)}
            elif isinstance(node, ast.Import):
                names |= {a.name for a in node.names}
        known[file.relative_to(app).as_posix()] = names
    assert {name for name, imports in known.items() if any("listening" in i for i in imports)} == {"routes/talk.py"}


@pytest.mark.parametrize("level", [0.3, 0.03, 0.004])
def test_everybody_is_sent_at_the_same_level(level):
    out = copy_of(spoken(level=level, noise=0.00005))
    assert np.percentile(power_db(out), 95) == pytest.approx(listening.LEVEL_DB, abs=1.5) and np.abs(out).max() <= 1


def test_nothing_is_cut_from_a_soft_beginning_or_end():
    x = np.r_[quiet(1.5), tone(0.5, 0.004), quiet(0.1), tone(1.5, 0.1), quiet(0.2), tone(0.4, 0.004), quiet(3)]
    out = copy_of(room(x, 0.0003))
    assert len(out) / RATE == pytest.approx(2.7 + listening.BEFORE_S + listening.AFTER_S, abs=0.15)


@pytest.mark.parametrize("x", [room(quiet(3)), room(quiet(3), 0.05), room(tone(3)), room(np.r_[quiet(0.7), whisper(2), quiet(1)]), quiet(1), np.full(RATE, 0.5)])
def test_any_sound_can_be_prepared(x):
    out = copy_of(x)
    assert 0 < len(out) <= len(x) + RATE // 10 and np.isfinite(out).all()


def test_the_remains_of_the_apps_own_voice_are_not_sent():
    rest = tone(0.4, 0.02, 210) * np.linspace(1, 0, int(0.4 * RATE)) ** 2
    x = np.r_[quiet(1.0), tone(1.5, 0.08), quiet(1.5)]
    x[: len(rest)] += rest
    with_rest, told = copy_of(room(x)), copy_of(room(x), since_playback=0.1)
    assert len(with_rest) / RATE > 3 and len(told) / RATE < 2.7


def test_a_knock_does_not_decide_the_level():
    x = spoken(level=0.02)
    x[int(1.2 * RATE) : int(1.2 * RATE) + 60] = 0.95
    assert np.percentile(power_db(copy_of(x)), 90) > -24
