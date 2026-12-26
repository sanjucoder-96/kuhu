"""Speech measurements, calculated from the recording and from nothing else.

Every number the app shows about someone's speech is made in this file, with numpy.
No language model is involved, and a number that the recording cannot support comes
back as ``None`` with the reason.

Loudness is relative: decibels below the loudest value this microphone can record.  It
is only ever compared with the same person on the same microphone.  It is not sound
pressure level and must not be shown as such.

The limits below were chosen on one part of the benchmark recordings and checked on
another; ``bench/`` holds the scripts and ``app/static/evidence`` the results.
"""

from __future__ import annotations

import io
import wave
from dataclasses import dataclass, field

import numpy as np

RATE = 16000
HOP = 0.01
MIN_PAUSE = 0.25

# Limits for trusting a number.
MIN_SPEECH_S = 0.4
SNR_ANY = 12.0
SNR_LOUDNESS = 15.0
SNR_PAUSES = 25.0
#: share of samples stuck at the top.  Loudness is read below the loudest moments, so a few cut peaks
#: hardly move it (bench/overload.py); the balance of the voice suffers sooner.
MAX_CLIPPED = 0.003
MAX_CLIPPED_BALANCE = 0.0005
#: the room may sound this much different after speaking before we suspect that
#: something (gain control, a new noise, a moved phone) changed during the recording
ROOM_SHIFT_DB = 4.0
#: stricter when the browser cannot say whether it alters the sound
ROOM_SHIFT_UNVERIFIED_DB = 2.5
#: another voice this close to the person's own makes timing and pitch unsafe
OTHER_VOICE_DB = 30.0
#: sounds in the pauses that are further below the voice than this are breath, not a disturbance
BREATH_DB = 20.0

PROCESSING = ("off", "unverified", "unknown", "on")


class BadRecording(ValueError):
    """The upload is not a recording this app can read."""


@dataclass
class Result:
    #: measure name -> value, or None when the recording cannot support it
    values: dict[str, float | None] = field(default_factory=dict)
    #: reason codes, see ``PROBLEMS``
    problems: list[str] = field(default_factory=list)
    #: facts about the recording itself, for the therapist's view and for tests
    quality: dict[str, float | bool | None] = field(default_factory=dict)
    seconds: float = 0.0

    @property
    def speech_to_noise(self) -> float:
        return self.quality.get("speech_to_noise") or 0.0


PROBLEMS = {
    "no_speech": "no voice was found",
    "very_noisy": "the voice is less than 12 dB above the room",
    "noisy": "too much steady noise for some of the numbers",
    "other_voice": "another voice (a person, a television) is close to the person's own",
    "sudden_noise": "a sudden sound that was not speech, such as a door",
    "room_changed": "the room's own sound level moved during the recording",
    "clipped": "the microphone overloaded",
    "processed": "the browser says it alters the sound",
    "processing_unknown": "the browser cannot say whether it alters the sound",
    "interrupted": "the recording was cut short",
}


def read_wav(data: bytes, *, max_seconds: float) -> np.ndarray:
    try:
        with wave.open(io.BytesIO(data)) as source:
            if source.getnchannels() != 1 or source.getsampwidth() != 2 or source.getframerate() != RATE:
                raise BadRecording("expected 16 kHz mono 16-bit WAV")
            if source.getnframes() > max_seconds * RATE:
                raise BadRecording("the recording is too long")
            raw = source.readframes(source.getnframes())
    except (wave.Error, EOFError, RuntimeError, ValueError) as exc:
        if isinstance(exc, BadRecording):
            raise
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


def _tidy(mask: np.ndarray, bridge: int, drop: int) -> np.ndarray:
    """Join pieces separated by fewer than ``bridge`` frames, then drop pieces shorter than ``drop``."""
    mask = mask.copy()
    for start, end in _runs(~mask):
        if start > 0 and end < len(mask) and end - start < bridge:
            mask[start:end] = True
    for start, end in _runs(mask):
        if end - start < drop:
            mask[start:end] = False
    return mask


def _speech(loud: np.ndarray, pitch: np.ndarray) -> np.ndarray:
    """Loud frames that belong to speech: near a voiced sound.

    Consonants without voice are short and sit next to a vowel.  A click, a door or a cough in
    the middle of a pause does not, and must not make the pause disappear.
    """
    near = np.isfinite(pitch) & loud
    reach = 22
    near = np.convolve(_tidy(near, 1, 3), np.ones(2 * reach + 1), "same") > 0
    return _tidy(loud & near, 3, 5)


def pitch_track(x: np.ndarray, lowest: float = 65, highest: float = 420) -> tuple[np.ndarray, np.ndarray]:
    """Pitch in Hz every 10 ms (NaN where unvoiced) and how periodic each frame is (0 to 1).

    Autocorrelation candidates joined by the cheapest path through time (Boersma 1993), so a
    single creaky or breathy frame cannot throw the track an octave away.
    """
    size = int(0.045 * RATE)
    window = np.hanning(size)
    frames = _frames(x, size)
    if not len(frames):
        return np.zeros(0), np.zeros(0)
    frames = (frames - frames.mean(1, keepdims=True)) * window
    fft = 1 << int(np.ceil(np.log2(2 * size)))
    corr = np.fft.irfft(np.abs(np.fft.rfft(frames, fft)) ** 2)[:, :size]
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
    peak_level = np.abs(frames).max(1)
    loud = peak_level / (np.percentile(peak_level, 98) + 1e-12)
    silent = 0.45 + np.maximum(0, 2 - (loud / 0.03) / 1.45)

    # cheapest path: state 0 is unvoiced, 1..keep are the candidates
    octave = np.log2(freq)
    total = np.r_[silent[0], strength[0]]
    back = np.zeros((len(corr), keep + 1), dtype=np.int8)
    for i in range(1, len(corr)):
        move = 0.35 * np.abs(octave[i][:, None] - octave[i - 1][None, :])
        voiced = np.concatenate([(total[0] - 0.14) * np.ones((keep, 1)), total[1:] - move], axis=1)
        choice = voiced.argmax(1)
        unvoiced = np.r_[total[0], total[1:] - 0.14]
        stay = int(unvoiced.argmax())
        back[i, 0], back[i, 1:] = stay, choice
        total = np.r_[unvoiced[stay] + silent[i], voiced[np.arange(keep), choice] + strength[i]]
    path = np.zeros(len(corr), dtype=int)
    path[-1] = int(total.argmax())
    for i in range(len(corr) - 1, 0, -1):
        path[i - 1] = back[i, path[i]]
    at = np.arange(len(corr))
    on = path > 0
    pitch = np.where(on, freq[at, np.maximum(path - 1, 0)], np.nan)
    periodic = np.clip(b.max(1), 0, 1)
    return pitch, periodic


@dataclass
class _Room:
    """What the microphone hears when the person is not speaking."""

    level: float
    high: float
    shift: float | None
    voice_db: float | None
    before: tuple[int, int]
    after: tuple[int, int]


def _room(db: np.ndarray, pitch: np.ndarray, top: float, lead_in: float, start: int, end: int) -> _Room:
    """Listen to the moments just before and just after the speech."""
    lead = int(lead_in / HOP)
    before = (min(15, start), max(min(start - 8, max(lead, 0)), 0))
    after = (min(end + 12, len(db)), len(db) - 3)
    parts = [db[a:b] for a, b in (before, after) if b - a >= 20]
    if not parts:
        low = float(np.percentile(db, 5))
        return _Room(low, low, None, None, before, after)
    quiet = np.concatenate(parts)
    # Gain control moves a steady room as a whole.  A room that is itself unsteady (a street,
    # a kitchen) says nothing about the microphone.
    levels = [float(np.median(p)) for p in parts]
    steady = all(np.percentile(p, 90) - np.percentile(p, 10) < 4 for p in parts)
    shift = abs(levels[0] - levels[1]) if len(levels) == 2 and steady else None
    # Another voice: periodic sound whose pitch moves, heard before, after or in the pauses.
    # (A fan or mains hum is periodic too, but does not move.)
    gaps = [(a + 12, b - 12) for a, b in _runs(db[start:end] < top - 18) if b - a >= 44]
    places = [before, after, *((start + a, start + b) for a, b in gaps)]
    loud = []
    for a, b in places:
        p = pitch[a:b]
        voiced = np.isfinite(p)
        if voiced.sum() >= 10 and voiced.mean() > 0.15 and np.std(12 * np.log2(p[voiced] / np.median(p[voiced]))) > 0.2:
            loud.append(float(np.percentile(db[a:b][voiced], 80)))
    return _Room(float(np.median(quiet)), float(np.percentile(quiet, 95)), shift, max(loud, default=None), before, after)


def _loudness(power: np.ndarray, room: float) -> float:
    """The strong part of the voiced speech (70th to 95th percentile), minus the room's own noise.

    A plain average over speech frames reads a true 6 dB drop as 4.7 dB in a noisy room.  Using
    voiced frames only, without the very loudest, keeps a slammed door or a cough out of it.
    """
    span = np.sort(power)
    loud = span[int(0.7 * len(span)) : max(int(0.95 * len(span)), int(0.7 * len(span)) + 1)].mean()
    return float(10 * np.log10(max(loud - 10 ** (room / 10), 1e-12)))


def _spectral_balance(x: np.ndarray, voiced: np.ndarray, room: _Room) -> tuple[float | None, bool]:
    """Energy from 1 to 5 kHz against energy below 1 kHz, in dB, over voiced speech.

    People who speak up do not only get louder: the balance of the voice tilts towards the
    higher frequencies (Sundberg & Nordenberg 2006).  Moving the phone closer raises the level
    but hardly touches this number, which is why the two are compared before a change in
    loudness is believed.  Also says whether the sound came through a telephone-band headset.
    """
    size = 512
    spectrum = np.abs(np.fft.rfft(_frames(x, size) * np.hanning(size))) ** 2
    speech = spectrum[: len(voiced)][voiced].mean(0)
    quiet = [spectrum[a:b] for a, b in (room.before, room.after) if b - a >= 20]
    if quiet:
        speech = np.maximum(speech - np.concatenate(quiet).mean(0), 1e-15)
    hz = np.fft.rfftfreq(size, 1 / RATE)
    low, high = speech[(hz >= 80) & (hz < 1000)].sum(), speech[(hz >= 1000) & (hz < 5000)].sum()
    raw = spectrum[: len(voiced)][voiced].mean(0)
    narrow = raw[(hz > 5000) & (hz < 7500)].mean() < 1e-4 * raw[(hz > 2000) & (hz < 3300)].mean()
    if low <= 1e-14 or high <= 1e-14:
        return None, bool(narrow)
    return float(10 * np.log10(high / low)), bool(narrow)


def _syllable_train(x: np.ndarray) -> tuple[float | None, float | None]:
    """Repetitions per second, and how uneven the gaps are (0 = perfectly even)."""
    # Vowels live between 200 and 1500 Hz.  The puff of a P or K is mostly outside, and close
    # to the microphone it can be as strong as the vowel and pass for a syllable of its own.
    spectrum, hz = np.fft.rfft(x), np.fft.rfftfreq(len(x), 1 / RATE)
    x = np.fft.irfft(spectrum * np.clip((hz - 150) / 50, 0, 1) * np.clip((1700 - hz) / 200, 0, 1), len(x))
    smooth = np.hanning(7) / np.hanning(7).sum()
    env = np.convolve(np.sqrt((_frames(x, int(0.02 * RATE)) ** 2).mean(1)), smooth, "same")
    env = env / (np.percentile(env, 97) + 1e-12)
    peaks: list[int] = []
    for i in range(3, len(env) - 3):
        if env[i] < 0.12 or env[i] < env[i - 3 : i + 4].max():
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


def _clipped(x: np.ndarray) -> float:
    """Share of samples stuck at the top.  Resampling rounds flat tops off, so look for
    both full-scale values and an unnatural crowd just below the recording's own peak."""
    size = np.abs(x)
    top = size.max()
    if top < 0.5:
        return 0.0
    crowd = float(np.mean(size > 0.97 * top)) if top > 0.7 else 0.0
    return max(float(np.mean(size >= 0.985)), crowd if crowd > 0.002 else 0.0)


NAMES = {
    "hold": ["loudness_db", "balance_db", "hold_s"],
    "train": ["ddk_rate", "ddk_irregularity"],
    "speech": ["loudness_db", "balance_db", "pitch_hz", "pitch_sd_st", "pause_share", "pauses", "longest_pause_s", "syllable_rate"],
}


# --------------------------------------------------------------------- the measures
def measure(x: np.ndarray, *, task: str, processing: str = "unknown", lead_in: float = 0.7, syllables: int = 0,
            clipped: float = 0.0, interrupted: bool = False) -> Result:
    """Measure one recording.

    ``task`` is "hold" (one long vowel), "train" (pa-ta-ka) or "speech".
    ``processing`` is what the browser reported about its own voice processing (``PROCESSING``).
    ``lead_in`` is how many seconds of room sound the recorder keeps before asking for speech.
    ``syllables`` is the length of the text that was read, when there was one.
    ``clipped`` is the share of samples that the recorder itself found stuck at the top, at the
    microphone's own rate, and ``interrupted`` says that it was cut short.
    """
    result = Result(seconds=len(x) / RATE, values=dict.fromkeys(NAMES[task]))
    values, problems = result.values, result.problems
    db = _power_db(x)
    top = float(np.percentile(db, 97))
    pitch, periodic = pitch_track(x)
    count = min(len(db), len(pitch))
    db, pitch, periodic = db[:count], pitch[:count], periodic[:count]

    # first guess, to find where the speech begins and ends
    floor = float(np.percentile(db, 5))
    lead = db[15 : int(lead_in / HOP) - 5]
    if len(lead) >= 20 and np.median(lead) < top - 6:
        floor = max(floor, float(np.median(lead)))
    rough = _tidy(db > max(floor + min(8.0, 0.4 * (top - floor)), top - 32), 3, 5)
    parts = _runs(rough)
    if not parts:
        problems.append("no_speech")
        return result
    room = _room(db, pitch, top, lead_in, parts[0][0], parts[-1][1])
    snr = top - room.level
    result.quality = {"speech_to_noise": snr, "room_db": room.level, "room_shift_db": room.shift,
                      "other_voice_db": None if room.voice_db is None else top - room.voice_db}

    edge = max(room.level + min(6.5, 0.35 * snr), min(room.high + 2, top - 10), top - 34)
    over = db > edge
    mask = _speech(over, pitch)
    parts = _runs(mask)
    voiced = np.isfinite(pitch) & mask
    if interrupted:
        problems.append("interrupted")
    if not parts or mask.sum() * HOP < MIN_SPEECH_S or voiced.sum() * HOP < 0.2 or top < -65:
        problems.append("no_speech")
        return result
    if snr < SNR_ANY:
        problems.append("very_noisy")
        return result

    start, end = parts[0][0], parts[-1][1]
    overload = max(float(clipped), _clipped(x))
    result.quality["overload"] = overload
    if overload > MAX_CLIPPED:
        problems.append("clipped")
    if processing == "on":
        problems.append("processed")
    elif processing == "unknown":
        problems.append("processing_unknown")
    crowd = room.voice_db is not None and top - room.voice_db < OTHER_VOICE_DB
    if crowd:
        problems.append("other_voice")
    # sounds that are loud but not speech: a door, a cough, a dropped spoon.  Breathing into a
    # phone is also heard in the pauses, but far below the voice, and it is no reason to refuse.
    stray = over & ~mask
    stray[:start] = stray[end:] = False
    strong = np.percentile(db[voiced], 90)
    bang = int((stray & (db > strong)).sum()) >= 3
    if bang or (stray & (db > strong - BREATH_DB)).sum() * HOP > 0.3:
        problems.append("sudden_noise")
    if snr < SNR_LOUDNESS or (task == "speech" and snr < SNR_PAUSES):
        problems.append("noisy")
    limit = ROOM_SHIFT_UNVERIFIED_DB if processing == "unverified" else ROOM_SHIFT_DB
    # when the room is far below the voice, a moving room says little and matters less
    moved = room.shift is not None and room.shift > limit and (processing == "unverified" or snr < 45)
    if moved:
        problems.append("room_changed")
    # a browser that cannot vouch for itself needs a room it can be checked against
    vouched = processing == "off" or (processing == "unverified" and room.shift is not None)

    if "loudness_db" in values and voiced.sum() * HOP >= 0.3:
        clean = overload <= MAX_CLIPPED and not bang and snr >= SNR_LOUDNESS and not (crowd and top - room.voice_db < 15)
        if clean and vouched and not moved and not interrupted:
            values["loudness_db"] = _loudness(10 ** (db[voiced] / 10), room.level)
        # which microphone this is must be known even when the loudness is not
        balance, result.quality["narrowband"] = _spectral_balance(x, voiced, room)
        if clean and overload <= MAX_CLIPPED_BALANCE and processing in ("off", "unverified"):
            values["balance_db"] = balance
    if task == "hold":
        # breathy and rough voices are only partly periodic, so sound carries the hold and
        # periodicity only has to be there most of the time
        sound = _tidy(mask & ((periodic > 0.35) | voiced), 16, 5)
        longest = max((b - a for a, b in _runs(sound) if voiced[a:b].mean() > 0.4), default=0)
        values["hold_s"] = longest * HOP if longest and not interrupted else None
    elif task == "train":
        if not crowd and not interrupted:
            values["ddk_rate"], values["ddk_irregularity"] = _syllable_train(x)
    elif not crowd:
        heard = pitch[voiced]
        if voiced.sum() * HOP >= 1.0:
            semitones = 12 * np.log2(heard / np.median(heard))
            values["pitch_hz"] = float(np.median(heard))
            low, high = np.percentile(semitones, [10, 90])
            values["pitch_sd_st"] = float((high - low) / 2.563)
        if snr >= SNR_PAUSES and "sudden_noise" not in problems and not moved and not interrupted:
            gaps = [(b - a) * HOP for a, b in _runs(~mask[start:end]) if (b - a) * HOP >= MIN_PAUSE]
            span = (end - start) * HOP
            values["pauses"] = float(len(gaps))
            values["pause_share"] = sum(gaps) / span
            values["longest_pause_s"] = max(gaps, default=0.0)
            if syllables and span - sum(gaps) > 0.5:
                values["syllable_rate"] = syllables / (span - sum(gaps))
    return result
