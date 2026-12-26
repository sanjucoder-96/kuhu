"""Practice conversation.  What was said lives in memory for the length of the visit only.

Where the waiting goes, and what is done about it:
  1. deciding that the person has finished: the phone waits as long as this person's own
     pauses need (``patience`` below), never a fixed second;
  2. while it waits it may send what it has so far ("ahead"), so that listening, thinking
     and the voice are usually ready when the turn really ends;
  3. the voice is requested the moment the line is known, not when the phone asks for it.

A recording is used twice, and the two uses do not touch: the original is measured, and a copy
prepared by ``listening`` is sent to be understood.  An answer that cannot be measured is still an
answer, so a conversation goes on whatever the measuring says.
"""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from dataclasses import dataclass, field
from statistics import quantiles
from time import monotonic
from typing import Any

import numpy as np
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from .. import acoustics, listening, partner, practice, words
from ..sarvam import SarvamError
from .context import Context, Ctx, Id, Overload, Person, Playback, Processing, for_developers, microphone, open_visit, outcome, sound, usual
from .visits import DeviceName, Take

api = APIRouter(prefix="/api")

MOST_SECONDS = 29.5  # the direct listening service takes 30 at most
AHEAD_PER_TURN = 2
#: conversation recordings in one visit, however often a scene is started again
TURNS_PER_VISIT = 14
#: the partner asks again when there was next to no sound, voiced or not (a whisper is an answer, and so is "yes")
SILENCE_S = 0.3
#: why the partner asks to hear something again, and the line that says so
ASK_AGAIN = {"silent": "not_heard", "soft": "say_stronger"}
#: reasons for a missing loudness that belong to this browser: they come back every time and are explained elsewhere
STANDING = {"processed", "processing_unknown", "unverified", "short"}


@dataclass
class Ahead:
    samples: np.ndarray
    task: asyncio.Task


@dataclass
class Talk:
    person: int
    said: list[dict[str, str]]
    turn: int = 0
    asked_again: bool = False
    repeats: int = 0
    noted: bool = False
    ahead: Ahead | None = None
    ahead_count: int = 0
    last: tuple[str, dict[str, Any]] | None = None
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def drop_ahead(self) -> None:
        if self.ahead:
            self.ahead.task.cancel()
            self.ahead = None


class Talks:
    """Running conversations and the lines that may be read aloud, in memory only."""

    def __init__(self) -> None:
        self._open: OrderedDict[tuple[int, str], Talk] = OrderedDict()
        self._lines: OrderedDict[tuple[int, str], None] = OrderedDict()
        self.tasks: set[asyncio.Task] = set()

    def begin(self, visit: int, scene: str, talk: Talk) -> None:
        self.end(visit)
        self._open[(visit, scene)] = talk
        while len(self._open) > 500:
            self._open.popitem(last=False)[1].drop_ahead()

    def get(self, visit: int, scene: str) -> Talk | None:
        return self._open.get((visit, scene))

    def end(self, visit: int) -> None:
        for key in [k for k in self._open if k[0] == visit]:
            self._open.pop(key).drop_ahead()

    def end_person(self, person: int) -> None:
        for key in [k for k, t in self._open.items() if t.person == person]:
            self._open.pop(key).drop_ahead()
        for key in [k for k in self._lines if k[0] == person]:
            del self._lines[key]

    def forget_words(self, person: int) -> None:
        """Permission was withdrawn: drop what was heard, and stop any answer being made."""
        for talk in self._open.values():
            if talk.person == person:
                talk.drop_ahead()
                talk.said.clear()

    def allow_line(self, person: int, text: str) -> None:
        self._lines[(person, text)] = None
        while len(self._lines) > 2000:
            self._lines.popitem(last=False)

    def may_speak(self, person: int, text: str) -> bool:
        return (person, text) in self._lines

    def background(self, work) -> asyncio.Task:
        task = asyncio.get_running_loop().create_task(work)
        self.tasks.add(task)
        task.add_done_callback(lambda t: (self.tasks.discard(t), t.cancelled() or t.exception()))
        return task


def scene_for(ctx: Context, person: dict[str, Any], scene_id: str) -> dict[str, Any]:
    found = next((s for s in words.content(person["lang"])["scenes"] if s["id"] == scene_id), None)
    if not found or "conversation" not in ctx.limits_of(person)["pathways"]:
        raise HTTPException(404, "no_such_scene")
    return found


def may_send(ctx: Context, person_id: int) -> bool:
    """Read from the records every time: consent can be withdrawn at any moment."""
    account = ctx.store.account(person_id)
    return bool(account and account["send_audio"]) and ctx.sarvam.online


def patience(ctx: Context, person_id: int) -> float:
    """Seconds of silence that mean "I have finished", for this person.

    Taken from the longest pause inside their own reading aloud.  People with Parkinson's may
    pause for long within a sentence, and being cut off is worse than waiting.
    """
    return wait_for([r["measured"]["longest_pause_s"] for r in ctx.store.recordings(person_id)
                     if r["kind"] == "reading" and r["measured"].get("longest_pause_s") is not None][-10:])


def wait_for(longest_pauses: list[float]) -> float:
    if len(longest_pauses) < 2:
        return 2.5
    return round(min(4.0, max(1.8, quantiles(longest_pauses, n=10, method="inclusive")[-1] * 1.4 + 0.5)), 2)


async def _prepare(ctx: Context, lang: str, text: str) -> None:
    try:
        await ctx.sarvam.speak(text, lang)
    except SarvamError:
        pass  # the phone's own voice, or the text on the screen


async def _think(ctx: Context, person: dict[str, Any], scene: dict[str, Any], said: list[dict[str, str]], last: bool, samples: np.ndarray,
                 since_playback: float | None, answer: bool = True) -> dict[str, Any]:
    """Listen, look for a real emergency, and propose one line unless no ``answer`` is wanted."""
    timing: dict[str, float] = {}
    began = monotonic()
    wav = await run_in_threadpool(listening.prepared, samples, since_playback=since_playback)
    heard = (await ctx.sarvam.transcribe(wav, person["lang"], talk=True))[:600]
    timing["listen"] = monotonic() - began
    if not heard:
        return {"heard": "", "line": None, "alarm": None, "why": "nothing_heard", "timing": timing}
    alarm = partner.alarm(heard, person["lang"])
    if alarm:
        return {"heard": heard, "line": None, "alarm": alarm, "why": "alarm", "timing": timing}
    if not answer or not may_send(ctx, person["id"]):  # withdrawn while listening: go no further
        return {"heard": "", "line": None, "alarm": None, "why": "withdrawn" if answer else "asked_again", "timing": timing}
    began = monotonic()
    system = partner.instructions(scene["partner"], person["lang"], last)
    proposed = await ctx.sarvam.reply(system, [{"role": "user", "content": "(The chat starts.)"}, *said, {"role": "user", "content": heard}])
    timing["think"] = monotonic() - began
    line, why = partner.allowed(proposed, person["lang"], scene["id"], last)
    if line:
        await _prepare(ctx, person["lang"], line)
        timing["speak"] = monotonic() - began - timing["think"]
    return {"heard": heard, "line": line, "alarm": None, "why": why, "timing": timing}


def _only_silence_added(early: np.ndarray, whole: np.ndarray) -> bool:
    """Is ``whole`` just ``early`` followed by the person saying nothing more?"""
    same = len(early) - acoustics.RATE // 10  # the last moment is still settling in the resampler
    if same <= 0 or len(whole) < same or np.abs(early[:same] - whole[:same]).max() > 2 / 32768:
        return False
    tail, voice = whole[same:], acoustics._power_db(early)
    if len(tail) < acoustics.RATE // 5:
        return True
    level = acoustics._power_db(tail)
    return int((level > np.percentile(voice, 97) - 18).sum()) < 8


@api.post("/visits/{visit_id}/talk/{scene_id}", status_code=201)
async def begin_talk(visit_id: Id, scene_id: str, person: Person, request: Request, ctx: Ctx):
    open_visit(ctx, visit_id, person)
    scene, talks = scene_for(ctx, person, scene_id), request.app.state.talks
    turns = sum(1 for r in ctx.store.recordings(person["id"]) if r["visit"] == visit_id and r["kind"] == "conversation")
    if turns > TURNS_PER_VISIT - len(scene["hints"]):
        raise HTTPException(409, "enough_today")
    talks.begin(visit_id, scene_id, Talk(person["id"], [{"role": "assistant", "content": scene["lines"][0]}]))
    live = may_send(ctx, person["id"])
    if ctx.sarvam.online:
        for line in (scene["lines"][0], *(words.content(person["lang"])[key] for key in ASK_AGAIN.values())):
            talks.background(_prepare(ctx, person["lang"], line))
    return {"say": scene["lines"][0], "hint": scene["hints"][0], "turn": 0, "live": live, "ahead": live and ctx.settings.ahead,
            "patience": patience(ctx, person["id"])}


@api.post("/visits/{visit_id}/talk/{scene_id}/ahead", status_code=202)
async def ahead(visit_id: Id, scene_id: str, turn: int, person: Person, request: Request, ctx: Ctx, since_playback: Playback = None):
    """The person paused.  Start on an answer; it is thrown away if they go on speaking."""
    ctx.limit("recording", person["id"], 90, 600)
    open_visit(ctx, visit_id, person)
    scene, talks = scene_for(ctx, person, scene_id), request.app.state.talks
    talk = talks.get(visit_id, scene_id)
    if not talk or talk.turn != turn or turn >= len(scene["hints"]):
        raise HTTPException(409, "talk_over")
    _, samples = await sound(ctx, request)
    if not (ctx.settings.ahead and may_send(ctx, person["id"])) or talk.ahead_count >= AHEAD_PER_TURN or len(samples) > MOST_SECONDS * acoustics.RATE:
        return {"started": False}
    talk.drop_ahead()
    talk.ahead_count += 1
    last = turn + 1 == len(scene["hints"])
    talk.ahead = Ahead(samples, talks.background(_think(ctx, person, scene, list(talk.said), last, samples, since_playback)))
    return {"started": True}


@api.post("/visits/{visit_id}/talk/{scene_id}/turn")
async def talk_turn(visit_id: Id, scene_id: str, turn: int, take: Take, person: Person, request: Request, ctx: Ctx, processing: Processing = "unknown",
                    device: DeviceName = "", clipped: Overload = 0, interrupted: bool = False, since_playback: Playback = None):
    ctx.limit("recording", person["id"], 90, 600)
    open_visit(ctx, visit_id, person)
    scene, talks = scene_for(ctx, person, scene_id), request.app.state.talks
    talk = talks.get(visit_id, scene_id)
    if not talk:
        raise HTTPException(409, "talk_over")
    _, samples = await sound(ctx, request)
    async with talk.lock:
        if talk.last and talk.last[0] == take:
            return talk.last[1]
        if talk.turn != turn or turn >= len(scene["hints"]):
            raise HTTPException(409, "talk_over")
        answer = await _answer(ctx, talks, talk, visit_id, scene, person, samples, take=take, processing=processing, device=device,
                               clipped=clipped, interrupted=interrupted, since_playback=since_playback)
        talk.last = (take, answer)
        return answer


async def _answer(ctx: Context, talks: Talks, talk: Talk, visit_id: int, scene: dict[str, Any], person: dict[str, Any], samples: np.ndarray, *,
                  take: str, processing: str, device: str, clipped: float, interrupted: bool, since_playback: float | None) -> dict[str, Any]:
    began, lang = monotonic(), person["lang"]
    result = await run_in_threadpool(acoustics.measure, samples, task="speech", processing=processing, clipped=clipped, interrupted=interrupted,
                                     since_playback=since_playback)
    mic = microphone(device, result.quality)
    own = usual(ctx, person, mic)
    met, feedback = practice.judge("conversation", result.values, own, ctx.limits_of(person), {})
    ctx.store.add_recording(visit_id, take=take, step=f"talk-{scene['id']}", kind="conversation", device=mic, measured=result.values, problems=result.problems, met=met)
    timing: dict[str, Any] = {"measure": monotonic() - began}
    number, last = talk.turn, talk.turn + 1 == len(scene["hints"])
    shown = {"live": may_send(ctx, person["id"]), "feedback": feedback, "alarm": None} | outcome(result) | for_developers(ctx, result)

    # The partner asks again only for what somebody across the table would ask: nothing was heard, or the voice was
    # clearly softer than this person's usual.  Once per turn and twice per conversation at most: practice, not nagging.
    # That a number could not be measured is no reason; what cannot be measured can still be understood.
    may_ask = not talk.asked_again and talk.repeats < 2
    voiceless = "no_speech" in result.problems
    silent = voiceless and result.quality["sound_s"] < SILENCE_S
    again = None if not may_ask else "silent" if silent else "soft" if practice.clearly_softer(result.values, own) else None
    thought: dict[str, Any] = {"heard": "", "line": None, "alarm": None, "why": "written", "timing": {}}
    if shown["live"] and not silent and result.seconds <= MOST_SECONDS:
        early, talk.ahead = talk.ahead, None
        try:
            if early and await run_in_threadpool(_only_silence_added, early.samples, samples):
                thought = await asyncio.shield(early.task)
                timing["ahead"] = True
            else:
                if early:
                    early.task.cancel()
                # also a soft voice is listened to first: it may be telling of an emergency
                thought = await _think(ctx, person, scene, talk.said, last, samples, since_playback, answer=not again)
        except SarvamError as exc:
            thought["why"] = exc.code  # carry on with the written scene
        except asyncio.CancelledError:
            if not (early and early.task.cancelled()):
                raise
        if thought["alarm"]:
            again = None
        elif may_ask and voiceless and thought["why"] == "nothing_heard":  # there was sound, but neither a voice nor words
            again = "silent"
    else:
        talk.drop_ahead()

    timing |= thought["timing"] | {"all": monotonic() - began}
    if again:
        talk.asked_again, talk.repeats = True, talk.repeats + 1
        return shown | {"say": words.content(lang)[ASK_AGAIN[again]], "hint": scene["hints"][number], "turn": number, "finished": False, "again": again,
                        "not_heard": True, "note": None, "patience": patience(ctx, person["id"]), "timing": _rounded(timing)}
    if thought["line"] and not may_send(ctx, person["id"]):  # withdrawn while thinking
        thought = {"heard": "", "line": None, "alarm": None, "why": "withdrawn", "timing": {}}
    # said softly, beside the conversation, and once: that a number is missing never changes what the partner says
    unmeasured = result.withheld.get("loudness_db", "short") not in STANDING
    note, talk.noted = "talk_unmeasured" if unmeasured and not talk.noted else None, talk.noted or unmeasured
    if thought["heard"]:
        talk.said.append({"role": "user", "content": thought["heard"]})
    line = thought["line"] or scene["lines"][number + 1]
    talk.said.append({"role": "assistant", "content": line})
    talk.turn, talk.asked_again, talk.ahead_count = number + 1, False, 0
    finished = talk.turn >= len(scene["hints"])
    talks.allow_line(person["id"], line)
    if not thought["line"] and ctx.sarvam.online:
        talks.background(_prepare(ctx, lang, line))
    return shown | {"say": line, "hint": None if finished or thought["line"] else scene["hints"][talk.turn], "turn": talk.turn, "finished": finished,
                    "again": None, "not_heard": False, "note": note, "live": bool(thought["line"]), "alarm": thought["alarm"], "patience": patience(ctx, person["id"]),
                    "why": thought["why"], "timing": _rounded(timing)}


def _rounded(timing: dict[str, Any]) -> dict[str, Any]:
    return {k: round(v, 3) if v is not True else True for k, v in timing.items()}


class Say(BaseModel):
    text: str = Field(min_length=1, max_length=400)


@api.post("/voice")
async def voice(body: Say, person: Person, request: Request, ctx: Ctx):
    """Sarvam's voice, only for text this app wrote or the partner said to this person."""
    ctx.limit("voice", person["id"], 120, 600)
    if not request.app.state.talks.may_speak(person["id"], body.text) and body.text not in words.written(person["lang"]):
        raise HTTPException(404, "unknown_text")
    try:
        return Response(await ctx.sarvam.speak(body.text, person["lang"]), media_type="audio/wav")
    except SarvamError as exc:
        raise HTTPException(503, exc.code) from exc
