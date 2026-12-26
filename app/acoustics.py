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

from . import voices
from .frames import HOP, RATE, pitch_track
from .frames import frames as _frames
from .frames import power_db as _power_db
from .frames import runs as _runs
from .frames import tidy as _tidy

MIN_PAUSE = 0.25

# Limits for trusting a number.
MIN_SPEECH_S = 0.4
#: less voice than this is no voice; more is an answer, though it may be too short to measure ("yes")
LEAST_VOICE_S = 0.1
#: sound this far above the quiet moment is more than the room
SOUND_DB = 6.0
SNR_ANY = 12.0
SNR_VOICE = 16.0  #: loudness and pitch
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
#: another voice this close to the person's own makes timing unsafe, and this close also pitch and loudness
OTHER_VOICE_TIMING_DB = 24.0
OTHER_VOICE_DB = 15.0
#: when another voice is further away, or it is not clear whose a quiet voice is, every number is worked out twice, with
#: and without those sounds (up to this much stronger).  A number that moves by more than its line here is not given.
DOUBT_DB = 3.0
DOUBT = {"loudness_db": 0.75, "balance_db": 1.0, "hold_s": 0.3, "ddk_rate": 0.3, "ddk_irregularity": 0.03, "pitch_hz": 5.0, "pitch_sd_st": 0.3,
         "pause_share": 0.025, "pauses": 0.5, "longest_pause_s": 0.15, "syllable_rate": 0.2}
#: sounds in the pauses that are further below the voice than this are breath, not a disturbance
BREATH_DB = 20.0

PROCESSING = ("off", "unverified", "unknown", "on")


class BadRecording(ValueError):
    """The upload is not a recording this app can read."""


@dataclass
class Result:
    #: measure name -> value, or None when the recording cannot support it
    values: dict[str, float | None] = field(default_factory=dict)
    #: codes from ``PROBLEMS`` that cost this recording at least one number
    problems: list[str] = field(default_factory=list)
    #: every code that was noticed, also those that cost nothing
    noticed: list[str] = field(default_factory=list)
    #: measure name -> why there is no number, first reason first: codes from ``PROBLEMS`` and ``NO_FAULT``
    reasons: dict[str, list[str]] = field(default_factory=dict)
    #: measure name -> the two values it could have had, when it depends on whose voice something was
    either: dict[str, tuple[float | None, float | None]] = field(default_factory=dict)
    #: facts about the recording itself, for the therapist's view and for tests
    quality: dict[str, float | bool | None] = field(default_factory=dict)
    seconds: float = 0.0
    #: what the decision rested on, for ``diagnostics``; never stored
    trace: dict = field(default_factory=dict, repr=False)

    def lose(self, code: str, *names: str) -> None:
        """Withhold these numbers, or all of them, for this reason."""
        for name in names or self.values:
            if name in self.values and code not in self.reasons.setdefault(name, []):
                self.reasons[name].append(code)

    def nothing(self, code: str) -> Result:
        """No number at all can be given, for this one reason."""
        self.noticed.append(code)
        self.reasons.clear()
        self.lose(code)
        self.problems = list(self.noticed)
        return self

    @property
    def speech_to_noise(self) -> float:
        return self.quality.get("speech_to_noise") or 0.0

    @property
    def voice_s(self) -> float:
        """Seconds of voice that were heard, whether or not anything could be measured."""
        return self.quality.get("voice_s") or 0.0

    @property
    def empty(self) -> bool:
        return all(value is None for value in self.values.values())

    @property
    def withheld(self) -> dict[str, str]:
        return {name: codes[0] for name, codes in self.reasons.items()}


PROBLEMS = {
    "no_speech": "no voice was found",
    "too_short": "a voice was found, but too little of it to measure",
    "very_noisy": "the voice is less than 12 dB above the room",
    "noisy": "too much steady noise for some of the numbers",
    "other_voice": "another speaker (a person, a television) is close to the person's own voice",
    "unclear_voice": "a quiet voice that may be the person's own or somebody else's, and it matters for some of the numbers",
    "sudden_noise": "a sudden sound that was not speech, such as a door",
    "room_changed": "the room's own sound level moved during the recording",
    "clipped": "the microphone overloaded",
    "processed": "the browser says it alters the sound",
    "processing_unknown": "the browser cannot say whether it alters the sound",
    "interrupted": "the recording was cut short",
}
#: reasons for a missing number that are nobody's fault and need no warning
NO_FAULT = {
    "short": "too little speech for this number",
    "unverified": "the browser cannot vouch for itself, and there was no quiet moment to check it against",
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


def _speech(loud: np.ndarray, pitch: np.ndarray) -> np.ndarray:
    """Loud frames that belong to speech: near a voiced sound.

    Consonants without voice are short and sit next to a vowel.  A click, a door or a cough in
    the middle of a pause does not, and must not make the pause disappear.
    """
    near = np.isfinite(pitch) & loud
    reach = 22
    near = np.convolve(_tidy(near, 1, 3), np.ones(2 * reach + 1))[reach : reach + len(near)] > 0
    return _tidy(loud & near, 3, 5)


@dataclass
class _Room:
    """What the microphone hears when the person is not speaking."""

    level: float
    high: float
    shift: float | None
    before: tuple[int, int]
    after: tuple[int, int]
    #: what the quiet moment before the speech was like: clean, voice, playback, unsteady or missing
    calibration: str


def _room(db: np.ndarray, lead_in: float, start: int, end: int, heard: voices.Voices, playback_until: int) -> _Room:
    """Listen to the moments just before and just after the speech.

    Sounds of the person themselves, and what is left of the app's own voice, are not the room.  A voice that may be
    somebody else's stays in: as part of the room it makes the limits below stricter, never looser.
    """
    lead = int(lead_in / HOP)
    before = (min(15, start), max(min(start - 8, max(lead, 0)), 0))
    after = (min(end + 12, len(db)), len(db) - 3)
    parts = [_apart_from(heard, db, max(a, playback_until), b) for a, b in (before, after) if b - a >= 20]
    first = db[before[0] : before[1]] if before[1] - before[0] >= 20 else None
    if first is None:
        calibration = "missing"
    elif playback_until > before[0] or any(s.start < before[1] and s.end > before[0] for s in heard.of("own_playback")):
        calibration = "playback"
    elif any(s.start < before[1] and s.end > before[0] and s.voiced >= 8 for s in heard.stretches):
        calibration = "voice"
    else:
        calibration = "clean" if np.percentile(first, 90) - np.percentile(first, 10) < 6 else "unsteady"
    parts = [p for p in parts if len(p) >= 20]
    if not parts:
        low = float(np.percentile(db, 5))
        return _Room(low, low, None, before, after, calibration)
    quiet = np.concatenate(parts)
    # Gain control moves a steady room as a whole.  A room that is itself unsteady (a street,
    # a kitchen) says nothing about the microphone.
    levels = [float(np.median(p)) for p in parts]
    steady = all(np.percentile(p, 90) - np.percentile(p, 10) < 4 for p in parts)
    shift = abs(levels[0] - levels[1]) if len(levels) == 2 and steady else None
    return _Room(float(np.median(quiet)), float(np.percentile(quiet, 95)), shift, before, after, calibration)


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


def _syllable_train(x: np.ndarray, least: float = 0.0) -> tuple[float | None, float | None]:
    """Repetitions per second, and how uneven the gaps are (0 = perfectly even).

    ``least`` leaves out syllables weaker than this share of the strongest ones.
    """
    # Vowels live between 200 and 1500 Hz.  The puff of a P or K is mostly outside, and close
    # to the microphone it can be as strong as the vowel and pass for a syllable of its own.
    spectrum, hz = np.fft.rfft(x), np.fft.rfftfreq(len(x), 1 / RATE)
    x = np.fft.irfft(spectrum * np.clip((hz - 150) / 50, 0, 1) * np.clip((1700 - hz) / 200, 0, 1), len(x))
    smooth = np.hanning(7) / np.hanning(7).sum()
    env = np.convolve(np.sqrt((_frames(x, int(0.02 * RATE)) ** 2).mean(1)), smooth, "same")
    env = env / (np.percentile(env, 97) + 1e-12)
    peaks: list[int] = []
    for i in range(3, len(env) - 3):
        if env[i] < max(0.12, least) or env[i] < env[i - 3 : i + 4].max():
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


LOUDNESS = ("loudness_db", "balance_db")
PITCH = ("pitch_hz", "pitch_sd_st")
PAUSES = ("pause_share", "pauses", "longest_pause_s", "syllable_rate")


def _first_guess(db: np.ndarray, top: float, floor: float, lead: np.ndarray, echo: int) -> list[tuple[int, int]]:
    """Where there is sound clearly above the quiet moment ``lead``, to find the beginning and the end of the speech."""
    if len(lead) >= 20 and np.median(lead) < top - 6:
        floor = max(floor, float(np.median(lead)))
    over = (db > floor + min(8.0, 0.4 * (top - floor))) & (db > top - 32)
    over[:echo] = False
    return _runs(_tidy(over, 3, 5))


# --------------------------------------------------------------------- the measures
def measure(x: np.ndarray, *, task: str, processing: str = "unknown", lead_in: float = 0.7, syllables: int = 0,
            clipped: float = 0.0, interrupted: bool = False, since_playback: float | None = None) -> Result:
    """Measure one recording.

    ``task`` is "hold" (one long vowel), "train" (pa-ta-ka) or "speech".
    ``processing`` is what the browser reported about its own voice processing (``PROCESSING``).
    ``lead_in`` is how many seconds of room sound the recorder keeps before asking for speech.
    ``syllables`` is the length of the text that was read, when there was one.
    ``clipped`` is the share of samples that the recorder itself found stuck at the top, at the
    microphone's own rate, and ``interrupted`` says that it was cut short.
    ``since_playback`` is how many seconds before the recording the app's own voice ended, if it spoke.
    """
    result = Result(seconds=len(x) / RATE, values=dict.fromkeys(NAMES[task]))
    noticed, lose, trace = result.noticed, result.lose, result.trace
    db = _power_db(x)
    top = float(np.percentile(db, 97))
    pitch, periodic = pitch_track(x)
    count = min(len(db), len(pitch))
    db, pitch, periodic = db[:count], pitch[:count], periodic[:count]
    trace.update(db=db, top=top, task=task, processing=processing)

    # first guess, to find where the speech begins and ends
    floor = float(np.percentile(db, 5))
    before = min(int(lead_in / HOP), count)
    echo = voices.ringing(db, before, since_playback)
    lead = db[max(15, echo) : before - 5]
    quietest = min(floor, float(np.median(lead))) if len(lead) >= 20 else floor

    # sound of any kind: a whisper has no voice, but it is an answer
    result.quality = {"sound_s": float(_tidy(db[echo:] > quietest + SOUND_DB, 5, 5).sum() * HOP)}
    parts = _first_guess(db, top, floor, lead, echo)
    if not parts:
        return result.nothing("no_speech")
    heard = voices.listen(x, db, pitch, top, quietest, parts[0][0], parts[-1][1], lead=before, playback_until=echo)
    trace["voices"] = heard
    # a person who began early must not raise the line they are measured against
    parts = _first_guess(db, top, floor, _apart_from(heard, db, max(15, echo), before - 5), echo) or parts
    room = _room(db, lead_in, parts[0][0], parts[-1][1], heard, echo)
    snr = top - room.level
    result.quality |= {"speech_to_noise": snr, "room_db": room.level, "room_shift_db": room.shift, "other_voice_db": None if heard.db is None else top - heard.db}
    trace["room"] = room

    edge = max(room.level + min(6.5, 0.35 * snr), min(room.high + 2, top - 10), top - 34)
    over = db > edge
    over[:echo] = False
    mask = _speech(over, pitch)
    parts = _runs(mask)
    voiced = np.isfinite(pitch) & mask
    result.quality["voice_s"] = float(voiced.sum() * HOP)
    if interrupted:
        noticed.append("interrupted")
    if not parts or voiced.sum() * HOP < LEAST_VOICE_S or top < -65:
        return result.nothing("no_speech")
    if mask.sum() * HOP < MIN_SPEECH_S or voiced.sum() * HOP < 0.2:
        return result.nothing("too_short")
    if snr < SNR_ANY:
        return result.nothing("other_voice" if heard.verdict == "other_voice" else "very_noisy")

    start, end = trace["speech"] = parts[0][0], parts[-1][1]
    overload = max(float(clipped), _clipped(x))
    result.quality["overload"] = overload
    if overload > MAX_CLIPPED:
        noticed.append("clipped")
        lose("clipped", *LOUDNESS)
    elif overload > MAX_CLIPPED_BALANCE:
        lose("clipped", "balance_db")
    if processing in ("on", "unknown"):
        noticed.append("processed" if processing == "on" else "processing_unknown")
        lose(noticed[-1], *LOUDNESS)
    elif processing == "unverified" and room.shift is None:
        # a browser that cannot vouch for itself needs a room it can be checked against
        lose("unverified", *LOUDNESS)
    below = None if heard.db is None else top - heard.db
    if heard.verdict == "other_voice":
        noticed.append("other_voice")
        if below < OTHER_VOICE_TIMING_DB:
            lose("other_voice", *PAUSES, "ddk_rate", "ddk_irregularity")
        if below < OTHER_VOICE_DB:
            lose("other_voice", *PITCH, *LOUDNESS)
    # sounds that are loud but not speech: a door, a cough, a dropped spoon.  Breathing into a
    # phone is also heard in the pauses, but far below the voice, and it is no reason to refuse.
    stray = over & ~mask
    stray[:start] = stray[end:] = False
    strong = np.percentile(db[voiced], 90)
    bang = int((stray & (db > strong)).sum()) >= 3
    if bang or (stray & (db > strong - BREATH_DB)).sum() * HOP > 0.3:
        noticed.append("sudden_noise")
        lose("sudden_noise", *PAUSES)
        trace["stray"] = stray & (db > strong - BREATH_DB)
        if bang:
            lose("sudden_noise", *LOUDNESS)
    if snr < SNR_VOICE or (task == "speech" and snr < SNR_PAUSES):
        noticed.append("noisy")
        lose("noisy", *PAUSES, *(LOUDNESS + PITCH if snr < SNR_VOICE else ()))
    limit = ROOM_SHIFT_UNVERIFIED_DB if processing == "unverified" else ROOM_SHIFT_DB
    # when the room is far below the voice, a moving room says little and matters less
    if room.shift is not None and room.shift > limit and (processing == "unverified" or snr < 45):
        noticed.append("room_changed")
        lose("room_changed", *PAUSES, *LOUDNESS)
    if interrupted:
        lose("interrupted", *PAUSES, *LOUDNESS, "hold_s", "ddk_rate", "ddk_irregularity")

    weak = heard.weak(count)
    found = _numbers(task, x, db, pitch, periodic, mask, weak, room, syllables)
    # which microphone this is must be known even when the loudness is not
    result.quality["narrowband"] = found.pop("narrowband", None)
    if heard.verdict != "own_quiet":
        # The quiet voice may be the person's own or somebody else's, or it is somebody else's but far away.  So work
        # every number out for both stories, with it and without it; where they agree it does not matter.
        for everywhere in (False, True) if below < OTHER_VOICE_TIMING_DB else (False,):
            keep = heard.surely_own(db, DOUBT_DB, everywhere)
            theirs = np.where(keep, pitch, np.nan)
            without = _numbers(task, x, db, theirs, periodic, _speech(over & keep, theirs), heard.weak(count, heard.db + DOUBT_DB), room, syllables,
                               least=10 ** ((heard.db + DOUBT_DB - top) / 20))
            for name, line in DOUBT.items():
                a, b = found.get(name), without.get(name)
                if a is not None and (b is None or abs(a - b) > line):
                    result.either.setdefault(name, (a, b))
                    lose(heard.verdict, name)
        if heard.verdict not in noticed:
            noticed.append(heard.verdict)
    for name in result.values:
        if name in result.reasons:
            continue
        result.values[name] = found.get(name)
        if found.get(name) is None and (name != "syllable_rate" or syllables):
            lose("short", name)
    lost = {code for codes in result.reasons.values() for code in codes}
    result.problems = [code for code in noticed if code in lost]
    return result


def _apart_from(heard: voices.Voices, db: np.ndarray, start: int, end: int) -> np.ndarray:
    """The levels from ``start`` to ``end`` without the person's own quiet sounds, when there is a good deal of those."""
    usable = np.ones(max(0, end - start), bool)
    for s in heard.of("own_quiet"):
        usable[max(0, s.start - 5 - start) : max(0, s.end + 5 - start)] = False
    return db[start:end][usable] if len(usable) and usable.mean() < 0.85 else db[start:end]


def _numbers(task: str, x: np.ndarray, db: np.ndarray, pitch: np.ndarray, periodic: np.ndarray, mask: np.ndarray, weak: np.ndarray, room: _Room, syllables: int,
             least: float = 0.0) -> dict[str, float | bool | None]:
    """Every number, if exactly the frames in ``mask`` are the person's speech.

    ``weak`` are their syllables that are too soft for ``mask``.  They are no silence, so they count when the pauses
    are timed; they say nothing about how loud or lively the voice is.
    """
    found: dict[str, float | bool | None] = {}
    voiced = np.isfinite(pitch) & mask
    if task != "train" and voiced.sum() * HOP >= 0.3:
        found["loudness_db"] = _loudness(10 ** (db[voiced] / 10), room.level)
        found["balance_db"], found["narrowband"] = _spectral_balance(x, voiced, room)
    if task == "hold":
        # breathy and rough voices are only partly periodic, so sound carries the hold and
        # periodicity only has to be there most of the time
        sound = _tidy(mask & ((periodic > 0.35) | voiced), 16, 5)
        longest = max((b - a for a, b in _runs(sound) if voiced[a:b].mean() > 0.4), default=0)
        found["hold_s"] = longest * HOP or None
    elif task == "train":
        found["ddk_rate"], found["ddk_irregularity"] = _syllable_train(x, least)
    elif mask.any():
        hz = pitch[voiced]
        if voiced.sum() * HOP >= 1.0:
            semitones = 12 * np.log2(hz / np.median(hz))
            low, high = np.percentile(semitones, [10, 90])
            found["pitch_hz"], found["pitch_sd_st"] = float(np.median(hz)), float((high - low) / 2.563)
        spoken = mask | weak
        parts = _runs(spoken)
        start, end = parts[0][0], parts[-1][1]
        gaps = [(b - a) * HOP for a, b in _runs(~spoken[start:end]) if (b - a) * HOP >= MIN_PAUSE]
        span = (end - start) * HOP
        found |= {"pauses": float(len(gaps)), "pause_share": sum(gaps) / span, "longest_pause_s": max(gaps, default=0.0)}
        if syllables and span - sum(gaps) > 0.5:
            found["syllable_rate"] = syllables / (span - sum(gaps))
    return found
