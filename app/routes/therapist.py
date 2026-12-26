"""What a therapist sees and may set, only for people who share with them right now."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import practice
from ..samples import add_samples
from .context import Context, Ctx, Id, Therapist

api = APIRouter(prefix="/api")


class Note(BaseModel):
    text: str = Field(min_length=1, max_length=600)


def patient(ctx: Context, person_id: int, therapist: dict[str, Any], what: str) -> dict[str, Any]:
    if not ctx.store.can_see(therapist["id"], person_id):
        raise HTTPException(404, "not_shared")  # the same answer as for someone who does not exist
    ctx.store.log_open(person_id, therapist["name"], what)
    return ctx.store.account(person_id)


@api.get("/people")
def people(therapist: Therapist, ctx: Ctx):
    rows = []
    for person in ctx.store.people_of(therapist["id"]):
        data = ctx.progress(person)
        done = [v for v in data["visits"] if v["finished"]]
        main = data["measures"]["loudness_db"]
        rows.append(ctx.public(person) | {
            "visits": len(done), "last": data["visits"][-1]["started"] if data["visits"] else None,
            "comfort": done[-1]["after"] if done else None, "loudness": {k: main[k] for k in ("status", "possible", "cautions", "stale")}})
        ctx.store.log_open(person["id"], therapist["name"], "summary")
    return rows


@api.post("/people/samples", status_code=201)
def samples(therapist: Therapist, ctx: Ctx):
    if not any(p["simulated"] for p in ctx.store.people_of(therapist["id"])):
        add_samples(ctx.store, therapist)
    return {"ok": True}


@api.get("/people/{person_id}")
def one_person(person_id: Id, therapist: Therapist, ctx: Ctx):
    person = patient(ctx, person_id, therapist, "details")
    return ctx.public(person) | {"progress": ctx.progress(person), "notes": ctx.store.notes(person_id), "bounds": practice.BOUNDS}


@api.put("/people/{person_id}/limits")
def set_limits(person_id: Id, body: dict[str, Any], therapist: Therapist, ctx: Ctx):
    patient(ctx, person_id, therapist, "limits")
    try:
        clean = practice.check_limits(body)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    ctx.store.set_limits(person_id, therapist["id"], clean)
    return clean


@api.post("/people/{person_id}/notes", status_code=201)
def add_note(person_id: Id, body: Note, therapist: Therapist, ctx: Ctx):
    patient(ctx, person_id, therapist, "note")
    if not body.text.strip():
        raise HTTPException(422, "text")
    ctx.store.add_note(person_id, therapist["name"], body.text.strip())
    return ctx.store.notes(person_id)
