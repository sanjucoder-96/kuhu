"""The sound that is sent to be understood: a copy, made apart from the measuring.

Every number comes from the recording exactly as the microphone gave it (app/acoustics.py).  Somebody who listens for
the words is helped by things that would falsify a number: no rumble, an even level, no silence and no remains of the
app's own voice before the answer.  So a conversation measures the original and sends this copy.  acoustics does not
know this file, and this file only reads what it is given; tests/test_listening.py sees to both.

There is no noise suppression.  It takes away soft and breathy sounds first, which is what unclear speech is made of,
and for a recogniser the damage can weigh more than the noise did (Iwamoto and others, Interspeech 2022).
"""

from __future__ import annotations

import io
import wave

import numpy as np

from . import voices
from .frames import HOP, RATE, power_db, quick_length, runs, tidy

#: the strong part of the voice is brought to this level, whoever speaks and however far away the phone lies
LEVEL_DB = -20.0
MOST_GAIN_DB = 30.0
#: what is kept around the speech, so that a soft beginning or end is never cut
BEFORE_S, AFTER_S = 0.4, 0.6


def _span(db: np.ndarray, lead: int, since_playback: float | None) -> tuple[int, int]:
    """The frames worth sending: from just before the first sound to just after the last."""
    echo = voices.ringing(db, min(lead, len(db)), since_playback)
    floor, top = np.percentile(db[echo:], [10, 97]) if len(db) > echo else (0.0, 0.0)
    sounds = runs(tidy(db > floor + min(6.0, 0.4 * (top - floor)), 3, 5))
    sounds = [(a, b) for a, b in sounds if b > echo]
    if not sounds:
        return 0, len(db)
    return max(echo, sounds[0][0] - round(BEFORE_S / HOP)), min(len(db), sounds[-1][1] + round(AFTER_S / HOP))


def prepared(samples: np.ndarray, *, lead_in: float = 0.7, since_playback: float | None = None) -> bytes:
    """A copy of a recording for the recogniser: trimmed, without rumble, at an even level.  WAV, 16 kHz, 16 bit."""
    size = quick_length(len(samples))
    x = np.fft.irfft(np.fft.rfft(samples, size) * np.clip((np.fft.rfftfreq(size, 1 / RATE) - 40) / 40, 0, 1), size)[: len(samples)]
    db = power_db(x)
    start, end = _span(db, round(lead_in / HOP), since_playback)
    gain = np.clip(LEVEL_DB - np.percentile(db[start:end], 95), -10, MOST_GAIN_DB) if end > start else 0.0
    x = x[round(start * HOP * RATE) : round(end * HOP * RATE) + RATE // 50] * 10 ** (gain / 20)
    over = np.abs(x) > 0.7  # a knock must not decide how loud the words are
    x[over] = np.sign(x[over]) * (0.7 + 0.3 * np.tanh((np.abs(x[over]) - 0.7) / 0.3))
    out = io.BytesIO()
    with wave.open(out, "wb") as target:
        target.setnchannels(1)
        target.setsampwidth(2)
        target.setframerate(RATE)
        target.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return out.getvalue()
