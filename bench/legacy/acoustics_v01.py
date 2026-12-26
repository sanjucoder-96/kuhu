"""Speech measurements, calculated from the recording and from nothing else.

Every number the app shows about someone's speech is made in this file, with numpy.
No language model is involved, and a number that the recording cannot support comes
back as ``None`` with the reason.

Loudness is relative: decibels below the loudest value this microphone can record.  It
is only ever compared with the same person on the same microphone.  It is not sound
pressure level and must not be shown as such.
"""

from __future__ import annotations

import io
import wave
from dataclasses import dataclass, field

import numpy as np

RATE = 16000
HOP = 0.01
MIN_PAUSE = 0.25

# Limits for trusting a number.  ``validation/accuracy.py`` shows the errors behind them.
MIN_SPEECH_S = 0.4
SNR_ANY = 12.0
SNR_LOUDNESS = 15.0
SNR_PAUSES = 25.0
MAX_CLIPPED = 0.001


class BadRecording(ValueError):
    """The upload is not a recording this app can read."""


@dataclass
class Result:
    #: measure name -> value, or None when the recording cannot support it
    values: dict[str, float | None] = field(default_factory=dict)
    #: reason codes: processed, processing_unknown, noisy, very_noisy, clipped, no_speech
    problems: list[str] = field(default_factory=list)
    speech_to_noise: float = 0.0
    seconds: float = 0.0


def read_wav(data: bytes, *, max_seconds: float) -> np.ndarray:
    try:
        with wave.open(io.BytesIO(data)) as source:
            if source.getnchannels() != 1 or source.getsampwidth() != 2 or source.getframerate() != RATE:
                raise BadRecording("expected 16 kHz mono 16-bit WAV")
            if source.getnframes() > max_seconds * RATE:
                raise BadRecording("the recording is too long")
            raw = source.readframes(source.getnframes())
    except (wave.Error, EOFError) as exc:
        raise BadRecording("not a WAV file") from exc
    samples = np.frombuffer(raw[: len(raw) // 2 * 2], dtype="<i2").astype(np.float64) / 32768
    if len(samples) < RATE * 0.3:
        raise BadRecording("the recording is too short")
    return samples


# ---------------------------------------------------------------- building blocks
def _frames(x: np.ndarray, size: int) -> np.ndarray:
    hop = int(HOP * RATE)
    count = len(x) // hop
    padded = np.pad(x, (size // 2, size))
    return np.lib.stride_tricks.sliding_window_view(padded, size)[::hop][:count]


def _power_db(x: np.ndarray) -> np.ndarray:
    return 10 * np.log10((_frames(x, int(0.03 * RATE)) ** 2).mean(1) + 1e-12)


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    edges = np.diff(np.r_[0, mask.astype(int), 0])
    return list(zip(np.where(edges == 1)[0].tolist(), np.where(edges == -1)[0].tolist(), strict=True))


def _speech_mask(db: np.ndarray, floor: float, top: float) -> np.ndarray:
    mask = db > max(floor + min(8.0, 0.4 * (top - floor)), top - 32)
    for start, end in _runs(~mask):
        if start > 0 and end < len(mask) and end - start < 3:
            mask[start:end] = True
    for start, end in _runs(mask):
        if end - start < 5:
            mask[start:end] = False
    return mask


def pitch_track(x: np.ndarray, lowest: float = 65, highest: float = 420) -> np.ndarray:
    """Pitch in Hz every 10 ms; NaN where there is no clear voicing.  Autocorrelation."""
    size = int(0.045 * RATE)
    window = np.hanning(size)
    frames = _frames(x, size)
    frames = (frames - frames.mean(1, keepdims=True)) * window
    fft = 1 << int(np.ceil(np.log2(2 * size)))
    corr = np.fft.irfft(np.abs(np.fft.rfft(frames, fft)) ** 2)[:, :size]
    of_window = np.fft.irfft(np.abs(np.fft.rfft(window, fft)) ** 2)[:size]
    corr = corr / (corr[:, :1] + 1e-12) / (of_window / of_window[0] + 1e-9)
    first, last = int(RATE / highest), min(int(RATE / lowest), int(size * 0.8))
    lags = np.arange(first, last)
    best = (corr[:, first:last] - 0.02 * np.log2(lags / first)).argmax(1) + first
    rows = np.arange(len(corr))
    left, peak, right = corr[rows, best - 1], corr[rows, best], corr[rows, best + 1]
    shift = np.clip(0.5 * (left - right) / (left - 2 * peak + right - 1e-12), -1, 1)
    pitch = RATE / (best + shift)
    pitch[peak < 0.5] = np.nan
    if np.isfinite(pitch).any():
        middle = np.nanmedian(pitch)
        with np.errstate(invalid="ignore"):
            pitch[(pitch > middle * 1.9) | (pitch < middle / 1.9)] = np.nan  # octave slips
    return pitch


def _loudness(db: np.ndarray, start: int, end: int, floor: float) -> float:
    """Loudest quarter of the speech, minus the room's own steady noise.

    A plain average over speech frames reads a true 6 dB drop as 4.7 dB in a noisy room.
    """
    span = np.sort(10 ** (db[start:end] / 10))
    loud = span[-max(1, len(span) // 4):].mean()
    return float(10 * np.log10(max(loud - 10 ** (floor / 10), 1e-12)))


def _syllable_train(x: np.ndarray) -> tuple[float | None, float | None]:
    """Repetitions per second, and how uneven the gaps are (0 = perfectly even)."""
    smooth = np.hanning(7) / np.hanning(7).sum()
    env = np.convolve(np.sqrt((_frames(x, int(0.02 * RATE)) ** 2).mean(1)), smooth, "same")
    env = env / (np.percentile(env, 97) + 1e-12)
    peaks: list[int] = []
    for i in range(3, len(env) - 3):
        if env[i] < 0.25 or env[i] < env[i - 3 : i + 4].max():
            continue
        if peaks:
            dip = env[peaks[-1] : i + 1].min()
            if dip > 0.6 * min(env[i], env[peaks[-1]]) or i - peaks[-1] < 8:
                if env[i] > env[peaks[-1]]:
                    peaks[-1] = i
                continue
        peaks.append(i)
    # Time each syllable from its start, not its peak: the top of a syllable is flat, so
    # the exact peak wanders even in a perfectly regular train.
    starts = []
    for n, peak in enumerate(peaks):
        dip = (peaks[n - 1] if n else 0) + int(env[peaks[n - 1] if n else 0 : peak + 1].argmin())
        half = (env[dip] + env[peak]) / 2
        i = dip + int(np.argmax(env[dip : peak + 1] >= half))
        starts.append(i - (env[i] - half) / (env[i] - env[i - 1] + 1e-12) if i > 0 else i)
    gaps = np.diff(starts) * HOP
    gaps = gaps[gaps < 1.0]  # a breath in the middle is not a slow syllable
    if len(gaps) < 5:
        return None, None
    return float(1 / gaps.mean()), float(gaps.std() / gaps.mean())


# --------------------------------------------------------------------- the measures
def measure(x: np.ndarray, *, task: str, processing_off: bool | None, syllables: int = 0) -> Result:
    """Measure one recording.

    ``task`` is "hold" (one long vowel), "train" (pa-ta-ka) or "speech".
    ``processing_off`` is what the browser reported about its own voice processing.
    ``syllables`` is the length of the text that was read, when there was one.
    """
    result = Result(seconds=len(x) / RATE)
    db = _power_db(x)
    floor, top = float(np.percentile(db, 5)), float(np.percentile(db, 97))
    # A recording with no quiet moment in it says nothing about the room.
    result.speech_to_noise = snr = top - floor
    mask = _speech_mask(db, floor, top)
    parts = _runs(mask)
    pitch = pitch_track(x)[: len(mask)]
    voiced = np.isfinite(pitch) & mask[: len(pitch)]
    names = {
        "hold": ["loudness_db", "hold_s"],
        "train": ["ddk_rate", "ddk_irregularity"],
        "speech": ["loudness_db", "pitch_hz", "pitch_sd_st", "pause_share", "pauses", "syllable_rate"],
    }[task]
    result.values = dict.fromkeys(names)

    if not parts or mask.sum() * HOP < MIN_SPEECH_S or voiced.sum() * HOP < 0.2 or top < -65:
        result.problems.append("no_speech")
        return result
    if snr < SNR_ANY:
        result.problems.append("very_noisy")
        return result

    start, end = parts[0][0], parts[-1][1]
    values = result.values
    clipped = float(np.mean(np.abs(x) >= 0.985)) > MAX_CLIPPED
    if clipped:
        result.problems.append("clipped")
    if processing_off is False:
        result.problems.append("processed")
    elif processing_off is None:
        result.problems.append("processing_unknown")
    if snr < SNR_LOUDNESS or (task == "speech" and snr < SNR_PAUSES):
        result.problems.append("noisy")

    if "loudness_db" in values and processing_off and not clipped and snr >= SNR_LOUDNESS:
        values["loudness_db"] = _loudness(db, start, end, floor)
    if task == "hold":
        longest, run = 0, 0
        gap = 0
        for on in voiced:
            if on:
                run += 1 + (gap if run else 0)
                gap = 0
                longest = max(longest, run)
            else:
                gap += 1
                if gap > 15:
                    run = 0
        values["hold_s"] = longest * HOP
    elif task == "train":
        values["ddk_rate"], values["ddk_irregularity"] = _syllable_train(x)
    else:
        heard = pitch[voiced]
        if voiced.sum() * HOP >= 1.0:
            middle = float(np.median(heard))
            values["pitch_hz"] = middle
            values["pitch_sd_st"] = float(np.std(12 * np.log2(heard / middle)))
        if snr >= SNR_PAUSES:
            gaps = [(b - a) * HOP for a, b in _runs(~mask[start:end]) if (b - a) * HOP >= MIN_PAUSE]
            span = (end - start) * HOP
            values["pauses"] = float(len(gaps))
            values["pause_share"] = sum(gaps) / span
            if syllables and span - sum(gaps) > 0.5:
                values["syllable_rate"] = syllables / (span - sum(gaps))
    return result
