"""The building blocks of every measurement: frames, levels, runs and pitch."""

from __future__ import annotations

import numpy as np

RATE = 16000
HOP = 0.01


def frames(x: np.ndarray, size: int) -> np.ndarray:
    hop = int(HOP * RATE)
    count = len(x) // hop
    padded = np.pad(x, (size // 2, size))
    return np.lib.stride_tricks.sliding_window_view(padded, size)[::hop][:count]


def power_db(x: np.ndarray) -> np.ndarray:
    return 10 * np.log10((frames(x, int(0.03 * RATE)) ** 2).mean(1) + 1e-12)


def runs(mask: np.ndarray) -> list[tuple[int, int]]:
    edges = np.diff(np.r_[0, mask.astype(int), 0])
    return list(zip(np.where(edges == 1)[0].tolist(), np.where(edges == -1)[0].tolist(), strict=True))


def tidy(mask: np.ndarray, bridge: int, drop: int) -> np.ndarray:
    """Join pieces separated by fewer than ``bridge`` frames, then drop pieces shorter than ``drop``."""
    mask = mask.copy()
    for start, end in runs(~mask):
        if start > 0 and end < len(mask) and end - start < bridge:
            mask[start:end] = True
    for start, end in runs(mask):
        if end - start < drop:
            mask[start:end] = False
    return mask


def quick_length(count: int) -> int:
    """The next length that a Fourier transform is quick at.  One with a large prime factor takes ten times as long."""
    return min(odd << (-(-count // odd) - 1).bit_length() for odd in (1, 3, 5, 9, 15))


def pitch_track(x: np.ndarray, lowest: float = 65, highest: float = 420) -> tuple[np.ndarray, np.ndarray]:
    """Pitch in Hz every 10 ms (NaN where unvoiced) and how periodic each frame is (0 to 1).

    Autocorrelation candidates joined by the cheapest path through time (Boersma 1993), so a
    single creaky or breathy frame cannot throw the track an octave away.
    """
    size = int(0.045 * RATE)
    window = np.hanning(size)
    pieces = frames(x, size)
    if not len(pieces):
        return np.zeros(0), np.zeros(0)
    pieces = (pieces - pieces.mean(1, keepdims=True)) * window
    fft = 1 << int(np.ceil(np.log2(2 * size)))
    corr = np.fft.irfft(np.abs(np.fft.rfft(pieces, fft)) ** 2)[:, :size]
    of_window = np.fft.irfft(np.abs(np.fft.rfft(window, fft)) ** 2)[:size]
    corr = corr / (corr[:, :1] + 1e-12) / (of_window / of_window[0] + 1e-9)
    first, last = int(RATE / highest), min(int(RATE / lowest), int(size * 0.8))
    lags = np.arange(first, last)
    middle = corr[:, first:last]
    peak = (middle > corr[:, first - 1 : last - 1]) & (middle >= corr[:, first + 1 : last + 1])
    score = np.where(peak, middle - 0.02 * np.log2(lags / first), -1.0)
    keep = 6
    best = np.argpartition(-score, keep, axis=1)[:, :keep]
    rows = np.arange(len(corr))[:, None]
    lag = best + first
    a, b, c = corr[rows, lag - 1], corr[rows, lag], corr[rows, lag + 1]
    shift = np.clip(0.5 * (a - c) / (a - 2 * b + c - 1e-12), -1, 1)
    freq = RATE / (lag + shift)
    strength = np.clip(score[rows, best], -1, 1)
    # a very quiet frame is never voiced, however periodic its hum
    peak_level = np.abs(pieces).max(1)
    loud = peak_level / (np.percentile(peak_level, 98) + 1e-12)
    silent = 0.45 + np.maximum(0, 2 - (loud / 0.03) / 1.45)

    # cheapest path: state 0 is unvoiced, 1..keep are the candidates
    octave = np.log2(freq)
    moves = 0.35 * np.abs(octave[1:, :, None] - octave[:-1, None, :])
    total = np.r_[silent[0], strength[0]]
    back = np.zeros((len(corr), keep + 1), dtype=np.int8)
    ways = np.empty((keep, keep + 1))  # to each candidate, from silence or from a candidate of the frame before
    for i in range(1, len(corr)):
        ways[:, 0] = total[0] - 0.14
        np.subtract(total[1:], moves[i - 1], out=ways[:, 1:])
        total[1:] -= 0.14  # and from there into silence
        stay = int(total.argmax())
        back[i, 0], back[i, 1:] = stay, ways.argmax(1)
        total[0] = total[stay] + silent[i]
        np.add(ways.max(1), strength[i], out=total[1:])
    path = np.zeros(len(corr), dtype=int)
    path[-1] = int(total.argmax())
    for i in range(len(corr) - 1, 0, -1):
        path[i - 1] = back[i, path[i]]
    at = np.arange(len(corr))
    on = path > 0
    pitch = np.where(on, freq[at, np.maximum(path - 1, 0)], np.nan)
    periodic = np.clip(b.max(1), 0, 1)
    return pitch, periodic
