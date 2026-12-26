"""One practice visit: start, record, judge, finish."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from .. import acoustics, practice, words
from ..sarvam import SarvamError
from .context import Ctx, Id, Overload, Person, Playback, Processing, for_developers, microphone, open_visit, outcome, sound, usual

api = APIRouter(prefix="/api")

Comfort = Literal["fine", "tired", "pain"]
Take = Annotated[str, Query(pattern=r"^[A-Za-z0-9-]{8,40}$")]
DeviceName = Annotated[str, Query(max_length=400)]


class StartVisit(BaseModel):
    comfort: Comfort
    medicine: Literal["under2", "2to4", "over4", "none"] | None = None


class FinishVisit(BaseModel):
    comfort: Comfort


class Felt(BaseModel):
    felt: int = Field(ge=1, le=4)


def _shown(ctx, person, visit, plan, limits, *, first: bool, done: list[str]):
    material = words.content(person["lang"])
    scenes = [{k: s[k] for k in ("id", "title")} for s in material["scenes"]] if "conversation" in limits["pathways"] else []
    return {"id": visit, "steps": plan, "scenes": scenes, "limits": limits, "first": first, "done": done, "tries": practice.TRIES_PER_STEP}


@api.get("/visits/next")
def next_visit(person: Person, ctx: Ctx):
    """What the home page needs: may I practise now, and is there a visit to go on with?"""
    visits = ctx.store.visits(person["id"])
    going = practice.unfinished(visits)
    return {"wait": None if going else practice.may_start(visits, ctx.limits_of(person), person["utc_offset"]), "resume": going["id"] if going else None,
            "days": practice.days_practised(visits, person["utc_offset"])}


@api.post("/visits", status_code=201)
def start_visit(body: StartVisit, person: Person, ctx: Ctx):
    if body.comfort == "pain":
        raise HTTPException(409, "rest_today")
    ctx.limit("visit", person["id"], 20, 3600)
    limits, visits = ctx.limits_of(person), ctx.store.visits(person["id"])
    wait = practice.may_start(visits, limits, person["utc_offset"])
    if wait:
        raise HTTPException(409, wait)
    recordings = ctx.store.recordings(person["id"])
    level = practice.next_level(visits, recordings, limits["max_level"])
    if body.comfort == "tired":
        limits = limits | {"tries": max(2, limits["tries"] // 2)}
        level = max(1, level - 1)
    plan = practice.make_plan(words.content(person["lang"]), limits, level, len(visits))
    visit = ctx.store.start_visit(person["id"], level, body.comfort, body.medicine, plan)
    return _shown(ctx, person, visit, plan, limits, first=not recordings, done=[])


@api.post("/visits/{visit_id}/resume")
def resume(visit_id: Id, person: Person, ctx: Ctx):
    visit = open_visit(ctx, visit_id, person)
    going = practice.unfinished(ctx.store.visits(person["id"]))
    if not going or going["id"] != visit_id:
        raise HTTPException(409, "visit_finished")
    recordings = ctx.store.recordings(person["id"])
    done = sorted({r["step"] for r in recordings if r["visit"] == visit_id})
    first = all(r["visit"] == visit_id for r in recordings)
    return _shown(ctx, person, visit_id, visit["plan"], ctx.limits_of(person), first=first, done=done)


@api.post("/visits/{visit_id}/recordings", status_code=201)
async def record(visit_id: Id, step: str, take: Take, person: Person, request: Request, ctx: Ctx, processing: Processing = "unknown",
                 device: DeviceName = "", clipped: Overload = 0, interrupted: bool = False, since_playback: Playback = None):
    ctx.limit("recording", person["id"], 90, 600)
    visit = open_visit(ctx, visit_id, person)
    item = next((s for s in visit["plan"] if s["id"] == step), None)
    if not item:
        raise HTTPException(404, "no_such_step")
    known = ctx.store.answer_for(visit_id, take)
    if known:  # the answer was lost on its way to the phone: give it again, count nothing twice
        return known
    tried = ctx.store.tries(visit_id, step)
    if tried >= practice.TRIES_PER_STEP:
        raise HTTPException(409, "enough_tries")
    wav, samples = await sound(ctx, request)
    length = words.syllables(item["text"], person["lang"]) if item["kind"] == "reading" else 0
    result = await run_in_threadpool(acoustics.measure, samples, task=item["task"], processing=processing, syllables=length, clipped=clipped, interrupted=interrupted,
                                     since_playback=since_playback)
    mic = microphone(device, result.quality)
    base = usual(ctx, person, mic)
    met, feedback = (None, "done") if item.get("check") else practice.judge(item["kind"], result.values, base, ctx.limits_of(person), item)
    if result.empty and result.problems:
        met, feedback = None, "again"

    heard = None
    if feedback != "again" and item["kind"] in ("reading", "articulation") and ctx.sarvam.online and result.seconds <= 29.5:
        # asked again here: consent may have been withdrawn while the recording was being made
        if ctx.store.account(person["id"])["send_audio"]:
            try:
                heard = words.caught(item["text"], await ctx.sarvam.transcribe(wav, person["lang"]))
            except SarvamError:
                heard = None  # an extra, never a reason to lose the recording
    open_visit(ctx, visit_id, person)  # still open, still theirs, after the wait
    loud, usual_db = result.values.get("loudness_db"), base["loudness_db"]
    above = loud - usual_db if loud is not None and usual_db is not None else None

    def answer(recording: int) -> dict[str, Any]:
        return {
            "id": recording, "values": result.values, "met": met, "feedback": feedback, **outcome(result),
            "above_usual_db": above, "felt_truth": practice.felt_scale(above) if above is not None else None,
            "caught": {"words": heard[0], "of": heard[1]} if heard else None, "usual": usual(ctx, person, mic),
            "more_tries": practice.TRIES_PER_STEP - tried - 1,
        }

    ctx.store.add_recording(
        visit_id, take=take, step=step, kind=item["kind"], device=mic, measured=result.values, problems=result.problems, met=met,
        caught=heard[0] if heard else None, words=heard[1] if heard else None, answer=answer)
    # read back: the same take may have arrived twice at the same moment
    return ctx.store.answer_for(visit_id, take) | for_developers(ctx, result)


@api.put("/recordings/{recording_id}/felt", status_code=204)
def felt(recording_id: Id, body: Felt, person: Person, ctx: Ctx):
    if not ctx.store.set_felt(recording_id, person["id"], body.felt):
        raise HTTPException(404, "no_such_recording")


@api.post("/visits/{visit_id}/finish")
def finish(visit_id: Id, body: FinishVisit, person: Person, request: Request, ctx: Ctx):
    visit = ctx.store.visit(visit_id)
    if not visit or visit["person"] != person["id"]:
        raise HTTPException(404, "no_such_visit")
    ctx.store.finish_visit(visit_id, body.comfort)  # a second "finish" changes nothing and is answered the same
    request.app.state.talks.end(visit_id)
    after = ctx.store.visit(visit_id)["after"]
    mine = [r for r in ctx.store.recordings(person["id"]) if r["visit"] == visit_id]
    judged = [r["met"] for r in mine if r["met"] is not None]
    return {"recordings": len(mine), "met": sum(judged), "judged": len(judged), "after": after,
            "days": practice.days_practised(ctx.store.visits(person["id"]), person["utc_offset"])}


@api.get("/progress")
def my_progress(person: Person, ctx: Ctx):
    data = ctx.progress(person)
    for measure in data["measures"].values():
        measure.pop("possible"), measure.pop("evidence")  # weak hints are for a therapist to weigh
    return data
