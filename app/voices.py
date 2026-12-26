"""Whose voice is it?  The quiet, voice-like sounds around a person's own strong speech.

Up to v0.3 every quiet sound with a moving pitch counted as somebody else.  But a weak syllable, a
vowel that dies away and a hesitant "mm" are exactly that, so a person whose strength comes and goes
was told that another voice had been heard.

Nothing here knows who anybody is.  A quiet voice counts as the person's own unless something speaks
against it, and only two things have turned out to be worth listening to:

  higher   it is higher than the person's strong voice.  A voice that gets softer also gets lower, so somebody's
           own soft voice is hardly ever the higher one
  early    it was there before the person had been asked to speak

  own_quiet      neither
  unclear_voice  one of them.  ``acoustics`` then works out whether the doubt changes any number
  other_voice    both of them, or a voice so much higher, for so long, that it has to be another person's

The colour of the voice is no use here: it changes as much between the soft and the strong speech of one
person as it does between two people (docs/plans/2026-12-26-voice-warnings-second.md has the numbers).
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from .frames import HOP, RATE, frames, pitch_track, quick_length, runs, tidy

#: this far below the person's strongest speech a sound is quiet enough to belong to somebody else,
#: and so is a whole phrase, with silence around it, whose strongest part is this far below
QUIET_DB, SOFT_PHRASE_DB = 15.0, 8.0
#: a stretch this close to strong speech, at the person's own pitch, belongs to it
NEAR_S = 0.35
#: a voice that runs on does not jump by more than this many semitones
STEP_ST = 2.5
#: the register heard in the strong speech, widened by this much on both sides, is the person's own;
#: and at least this much around their usual pitch, however monotonous the strong speech was
REACH_ST, REGISTER_ST = 2.0, 5.0
#: voices are periodic; rustling, breath and hiss are not.  A voice from across the room is less so, but its pitch
#: still glides instead of jumping, and it goes on for a while
PERIODIC, PERIODIC_FAR = 0.75, 0.6
GLIDES_S, GLIDES_ST = 0.2, 0.35
#: a fan, the mains and a beep are periodic too, but their pitch does not move (standard deviation in semitones);
#: and a thump or a puff of breath has next to nothing above 600 Hz (decibels against what is below)
STILL_ST, DULL_DB = 0.2, -26.0
#: less voiced sound than this, all told, is a blip and not a voice
LEAST_S = 0.12
#: a softer voice is also lower (Gramming and others, Journal of Voice 1988).  So a quiet voice that is higher than the
#: strong one by the first of these (semitones) is probably somebody else's, and by the second almost certainly.  It takes
#: this much voiced sound to say so
HIGHER_ST, FAR_HIGHER_ST, KEPT_UP_S = 2.0, 5.0, 0.3
#: the edge of a strong syllable: this close to it, and no longer than this.  A jump in pitch there is how phrases end
ATTACHED_S, EDGE_S = 0.1, 0.45
#: sounds without voice this many frames before and after a stretch belong to it
BESIDE = 15
#: the app's own voice may still be in the room, or on its way to wireless earphones, for this long after it ended
ECHO_S = 1.2


@dataclass(frozen=True)
class Stretch:
    """A run of quiet, voiced sound.  ``start`` and ``end`` are frames of 10 ms."""

    start: int
    end: int
    voiced: int
    db: float
    pitch: float
    off_st: float  #: from the person's usual pitch in this recording
    outside: float  #: share of its voiced frames that lie outside the person's register
    apart: float  #: seconds to the nearest strong speech
    joined: bool  #: runs on from strong speech, or into it, without a jump in pitch
    where: str  #: "before", "within" or "after" the person's strong speech
    kind: str = "own_quiet"
    why: str = ""


@dataclass(frozen=True)
class Voices:
    stretches: tuple[Stretch, ...] = ()
    verdict: str = "own_quiet"
    #: level of the loudest stretch that is not the person's for certain
    db: float | None = None
    usual_hz: float | None = None

    def of(self, *kinds: str) -> list[Stretch]:
        return [s for s in self.stretches if s.kind in kinds]

    def weak(self, count: int, least: float = -np.inf) -> np.ndarray:
        """Which of ``count`` frames hold the person's own weak syllables, those at least ``least`` strong.

        When somebody else may be speaking too, only those that run on from the strong voice.
        """
        out = np.zeros(count, bool)
        for s in self.of("own_quiet"):
            # a mistake well before or after the strong speech would add a whole pause
            sure = self.verdict == "own_quiet" and (s.where == "within" or s.apart < NEAR_S)
            if s.db >= least and (s.joined or sure):
                out[s.start : s.end] = True
        return out

    def surely_own(self, db: np.ndarray, margin: float, everywhere: bool) -> np.ndarray:
        """Frames that would still be the person's if every doubtful sound came from somebody else.

        Then a quiet stretch next to strong speech, at the person's pitch, may be that other voice too, unless it is
        clearly stronger or runs on from the strong voice.  Consonants without voice go with the stretch they are next to.
        ``everywhere``: a voice heard before or after the speech may have gone on during it, unnoticed under the
        person's own, so nothing as soft as that voice counts as theirs.
        """
        keep = np.ones(len(db), bool)
        if self.db is None:
            return keep
        soft = db < self.db + margin
        doubted = self.of("unclear_voice", "other_voice")
        if everywhere and any(s.where != "within" for s in doubted):
            keep &= ~soft
        for s in self.stretches:
            if s in doubted or (not s.joined and s.db < self.db + margin):
                left, right = np.flatnonzero(~soft[: s.start]), np.flatnonzero(~soft[s.end :])
                first = max(left[-1] + 1 if len(left) else 0, s.start - BESIDE)
                last = min(s.end + (right[0] if len(right) else len(db)), s.end + BESIDE)
                keep[first:last] = False
        return keep


def _lifted(x: np.ndarray, db: np.ndarray, top: float, floor: float) -> np.ndarray:
    """A copy for listening only, in which quiet sounds are as strong as the main voice.

    The pitch tracker calls nothing voiced that is more than about 24 dB below the strongest
    speech.  That is right for measuring and wrong for noticing.  Only the rumble below every voice goes: without its
    lowest tone, a man's quiet voice was heard an octave too high in one frame out of forty.
    """
    reach = 4
    near = np.lib.stride_tricks.sliding_window_view(np.pad(db, reach, mode="edge"), 2 * reach + 1).max(1)
    lift = np.where(near > floor + 6, np.clip(top - near, 0, 45), 0.0)
    lift = np.convolve(np.pad(lift, 3, mode="edge"), np.ones(7) / 7, "valid")
    size = quick_length(len(x))
    x = np.fft.irfft(np.fft.rfft(x, size) * np.clip((np.fft.rfftfreq(size, 1 / RATE) - 40) / 30, 0, 1), size)[: len(x)]
    return x * 10 ** (np.interp(np.arange(len(x)) / (HOP * RATE), np.arange(len(db)), lift) / 20)


def _candidates(db: np.ndarray, voiced: np.ndarray, top: float, floor: float, start: int, end: int) -> np.ndarray:
    """Frames whose voice, if there is one, may be somebody else's."""
    quiet = db < top - QUIET_DB
    outside = np.ones(len(db), bool)
    outside[start:end] = False
    # a voice before or after the speech may be as strong in the middle of it
    around = db[voiced & outside]
    if len(around) >= 10:
        quiet |= db < min(float(np.percentile(around, 90)) + 3, top - 6)
    soft = np.zeros(len(db), bool)
    for a, b in runs(tidy(db > max(floor + 8, top - 30), 15, 8)):
        loud = db[a:b][voiced[a:b]]
        soft[a:b] = len(loud) >= 8 and np.percentile(loud, 90) < top - SOFT_PHRASE_DB
    # where most of the speech is that soft, it is the person's own way of speaking and the strong part the exception
    if (soft & voiced).sum() < 0.4 * voiced.sum():
        quiet |= soft
    return quiet | outside


def _semitones(hz: np.ndarray) -> np.ndarray:
    return 12 * np.log2(hz)


def _brightness(spectrum: np.ndarray, room: np.ndarray) -> float:
    """What is between 600 and 3000 Hz against what is below, in decibels, without the noise of the room."""
    own = np.maximum(spectrum - room, 1e-14)
    return float(10 * np.log10(own[19:96].sum() / own[3:19].sum()))


def ringing(db: np.ndarray, lead: int, since_playback: float | None) -> int:
    """Frames at the beginning in which the app's own voice is still dying away, or 0.

    ``since_playback`` is how long before the recording it ended.  Only sound that sinks to the level of
    the rest of the quiet moment (the first ``lead`` frames) counts.
    """
    if since_playback is None or not 0 <= since_playback < ECHO_S or lead < 45:
        return 0
    window = min(int((ECHO_S - since_playback) / HOP), lead - 20)
    settled = float(np.median(db[lead - 20 : lead]))
    loud = np.flatnonzero(db[:window] > settled + 5)
    return int(loud[-1]) + 6 if len(loud) >= 8 else 0


def listen(x: np.ndarray, db: np.ndarray, pitch: np.ndarray, top: float, floor: float, start: int, end: int, *, lead: int, playback_until: int = 0) -> Voices:
    """Find the quiet voiced stretches of a recording and say whose they are.

    ``floor`` is the level of the room, and ``start`` and ``end`` a first guess of where the person's speech lies.
    Until frame ``lead`` the person had not been asked to speak, and until ``playback_until`` the app's own voice may
    still be heard.
    """
    count = len(db)
    track, clear = pitch_track(_lifted(x, db, top, floor))
    track, clear = track[:count], clear[:count]
    heard = np.isfinite(track) & (db > floor + 6)
    candidate = _candidates(db, heard & (clear > PERIODIC), top, floor, start, end)
    candidate[:playback_until] = True
    where = np.flatnonzero(tidy(np.isfinite(pitch) & ~candidate, 1, 3))
    quiet = heard & candidate
    if not len(where) or not quiet.any():
        return Voices()
    own = _semitones(pitch[where])
    usual = float(np.median(own))
    low = min(np.percentile(own, 3) - REACH_ST, usual - REGISTER_ST)
    high = max(np.percentile(own, 97) + REACH_ST, usual + REGISTER_ST)

    def middle(at: np.ndarray) -> float | None:
        p = track[at][np.isfinite(track[at])]
        return float(np.median(_semitones(p))) if len(p) else None

    spectrum = np.abs(np.fft.rfft(frames(x, 512)[:count] * np.hanning(512))) ** 2
    room = np.percentile(spectrum[::3], 10, axis=0)
    found: list[Stretch] = []
    for a, b in runs(tidy(quiet, 6, 5)):
        at = np.arange(a, b)[quiet[a:b]]
        p = _semitones(track[at])
        glides = len(at) * HOP >= GLIDES_S and np.abs(np.diff(p)).mean() < GLIDES_ST
        if clear[at].mean() < (PERIODIC_FAR if glides else PERIODIC):
            continue
        if p.std() < STILL_ST or _brightness(spectrum[at].mean(0), room) < DULL_DB:
            continue
        before, after = where[where < a], where[where >= b]
        gaps = [a - 1 - before[-1] if len(before) else count, after[0] - b if len(after) else count]
        joined = False
        for gap, here, there in ((gaps[0], at[:5], np.arange(max(0, a - 1 - gaps[0] - 4), max(0, a - gaps[0]))),
                                 (gaps[1], at[-5:], np.arange(b + gaps[1], min(count, b + gaps[1] + 5)))):
            this, that = middle(here), middle(there) if gap <= 5 else None
            joined |= this is not None and that is not None and abs(this - that) < STEP_ST
        # half of the usual pitch is what a creaky voice, or a slip of the tracker, looks like
        creak = np.abs(p - usual + 12) < 1.5
        found.append(Stretch(
            a, b, len(at), float(np.percentile(db[at], 80)), float(2 ** (np.median(p) / 12)), float(np.median(p) - usual),
            float((((p < low) | (p > high)) & ~creak).mean()), min(gaps) * HOP, joined,
            "before" if not len(before) else "after" if not len(after) else "within"))
    offset = np.full(count, np.nan)
    offset[quiet] = _semitones(track[quiet]) - usual
    return _judge(found, offset, float(2 ** (usual / 12)), lead, playback_until)


def _judge(found: list[Stretch], offset: np.ndarray, usual_hz: float, lead: int, playback_until: int) -> Voices:
    """``offset`` is the pitch of every quiet, voiced frame, in semitones above the person's usual one."""
    # what was there before the person was asked to speak, and before their strong voice, may well run on into it
    asked = [s for s in found if playback_until <= s.start < lead - 5 and s.where == "before"]
    early = sum(s.voiced for s in asked) * HOP >= LEAST_S
    sure, loose = [], asked if early else []
    last: Stretch | None = None
    for s in found:
        if s.start < playback_until:
            sure.append(replace(s, kind="own_playback", why="the app's own voice was still in the room"))
            continue
        if s in loose:
            continue
        # a fading voice may break up: what follows closely, no louder and at the same pitch, is still the same breath
        runs_on = last is not None and s.start - last.end <= 15 and s.db <= last.db + 1 and abs(s.off_st - last.off_st) < STEP_ST
        if s.joined or runs_on:
            sure.append(replace(s, why="runs on from the strong voice"))
            last = sure[-1]
        elif s.apart < NEAR_S and s.outside < 0.3:
            sure.append(replace(s, why="next to strong speech, at the same pitch"))
        elif s.apart < ATTACHED_S and s.voiced * HOP <= EDGE_S:
            sure.append(replace(s, why="the edge of a strong syllable"))
        else:
            loose.append(s)
    amount = sum(s.voiced for s in loose) * HOP
    if amount < LEAST_S:
        return Voices(tuple(sure), usual_hz=usual_hz)

    off = float(np.nanmedian(np.concatenate([offset[s.start : s.end] for s in loose])))
    higher = off > HIGHER_ST and amount >= KEPT_UP_S
    if higher and early:
        verdict, why = "other_voice", "higher than the person's strong voice, and there before they were asked to speak"
    elif higher and off > FAR_HIGHER_ST:
        verdict, why = "other_voice", "far higher than the person's strong voice, and kept up"
    elif higher:
        verdict, why = "unclear_voice", "higher than the person's strong voice, and a softer voice is seldom higher"
    elif early:
        verdict, why = "unclear_voice", "there was a voice before the person had been asked to speak"
    else:
        verdict, why = "own_quiet", "softer than the person's strong voice, and not higher"
    named = [replace(s, kind=verdict, why=why) for s in loose]
    return Voices(tuple(sorted(sure + named, key=lambda s: s.start)), verdict, max(s.db for s in loose) if verdict != "own_quiet" else None, usual_hz)
